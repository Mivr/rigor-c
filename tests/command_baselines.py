"""Cases of `rigor baseline seed|digest`, of the snapshot a grade takes and of the baseline step over a gate result: the
situations of the gate's test_baselines and malformed input."""

import hashlib
import json
import os

import command_approvals as approvals

PRODUCT = 'name = "demo"\n[layout]\ninclude = ["util/**"]\n'
LONG = ("function-length", "//util:util", "util_long")
STATEMENTS = ("statement-count", "//util:util", "util_long")
OTHER = ("function-length", "//util:util", "util_other")
FILE = ("file-length", "//core:core", "core/core.c")
SEED = {LONG: 90, STATEMENTS: 90}


def digest(data):
    return hashlib.sha256(data.encode("utf-8") if isinstance(data, str) else data).hexdigest()


def rendered(entries):
    """A baseline file of ENTRIES, in this test's own layout."""
    return "".join('[%s.%s]\n%s = %s\n' % (rule, json.dumps(path), json.dumps(symbol), measure)
                   for (rule, path, symbol), measure in entries.items()) if len({key[:2] for key in entries}) == len(entries) else \
        "".join("[%s.%s]\n%s" % (rule, json.dumps(path), "".join("%s = %s\n" % (json.dumps(key[2]), value) for key, value in entries.items()
                                                                  if key[:2] == (rule, path))) for rule, path in sorted({key[:2] for key in entries}))


def violation(key, value=90, line=3, **more):
    rule, module, name = key
    field = "file" if rule in ("file-length", "line-length") else "function"
    return {"rule": rule, "severity": "error", "value": value, "limit": 80, "module": module, "file": "util/util.c", "line": line, field: name, **more}


def result(*findings, gate="structure", **metadata):
    failed = any(isinstance(item, dict) and item.get("severity") == "error" for item in findings)
    return {"gate": gate, "status": "FAIL" if failed else "PASS", "findings": list(findings), "metadata": metadata}


def start(world, product=PRODUCT):
    approvals.start(world)
    world.write("products/demo/product.toml", product)


def seed(world, *extra, check="structure", result_name="result.json", product="products/demo/product.toml"):
    return ["baseline", "seed", "--product", world.at(product) if product[0] != "." else product[1:], "--check", check,
            "--result", world.at(result_name)] + list(extra)


def digest_of(world):
    return ["baseline", "digest", "--product", world.at("products/demo/product.toml")]


def put_baseline(world, listed=None, versions=(), raw=None, directory="products/demo/baselines"):
    """The baseline file and its versions (each a text, named by its hash); the hashes of the versions."""
    if listed is not None or raw is not None:
        world.write(directory + "/structure.toml", raw if raw is not None else rendered(listed))
    texts = [rendered(version) if isinstance(version, dict) else version for version in versions]
    for text in texts:
        world.write("%s/structure.versions/%s.toml" % (directory, digest(text)), text)
    return [digest(text) for text in texts]


def scope_of(sha, product="demo", check="structure"):
    return "%s:baselines/%s.toml:sha256:%s" % (product, check, sha)


def sign_version(world, sha, kind="ratchet", human="human", **names):
    return approvals.put(world, approvals.canonical(approvals.approval(world, scope=scope_of(sha, **names), kind=kind)), human=human)


def apply(world, given, approvals_directory="approvals", resolved="resolved.json", product="demo", head=None):
    return world.probe("baselines-apply", {"baselines": world.at("copy"), "approvals": approvals_directory and world.at(approvals_directory),
                                           "resolved": world.at(resolved), "product": product,
                                           "head": world.head if head is None else head, "result": given})


def graded(findings, listed=None, versions=(SEED,), signers=(sign_version,), raw=None, metadata=None, **options):
    """Snapshot a product's baselines, resolve its approvals, then judge FINDINGS against them."""
    def case(world):
        start(world)
        shas = put_baseline(world, SEED if listed is None and raw is None else listed, versions, raw)
        for sign, sha in zip(signers, shas):
            sign(world, sha)
        options.get("also", lambda _: None)(world)
        snapshot = world.probe("baselines-snapshot", {"product": world.at("products/demo"), "destination": world.at("copy")})
        given = result(*findings, **(metadata or {}))
        given["gate"] = options.get("gate", "structure")
        return [snapshot, approvals.resolve(world), apply(world, given, **options.get("apply", {}))]
    return case


def files(*entries, raw_product=PRODUCT):
    """A baselines directory of (name, bytes) entries: digest and snapshot."""
    def case(world):
        start(world, raw_product)
        world.mkdir("products/demo/baselines")
        for name, data in entries:
            if data is None:
                world.mkdir("products/demo/baselines/" + name)
            elif isinstance(data, tuple):
                world.link("products/demo/baselines/" + name, data[0])
            else:
                world.write("products/demo/baselines/" + name, data)
        return [digest_of(world), world.probe("baselines-snapshot", {"product": world.at("products/demo"), "destination": world.at("copy")})]
    return case


def current(text):
    return files(("structure.toml", text))


def version(text, name=None):
    return files(("structure.toml", rendered(SEED)), ("structure.versions/%s" % (name or digest(text) + ".toml"), text))


def no_directory(world):
    start(world)
    snapshot = world.probe("baselines-snapshot", {"product": world.at("products/demo"), "destination": world.at("copy")})
    return [digest_of(world), snapshot, apply(world, result(violation(LONG)))]


def directory_is_odd(world):
    start(world)
    world.write("products/demo/baselines", "x")
    world.write("products/other/product.toml", PRODUCT)
    world.link("products/other/baselines", "../real")
    world.mkdir("products/real")
    world.write("products/third/product.toml", PRODUCT)
    world.link("products/third/baselines", "nowhere")
    return [["baseline", "digest", "--product", world.at("products/%s/product.toml" % name)] for name in ("demo", "other", "third", "none")]


def destination_exists(world):
    start(world)
    put_baseline(world, SEED)
    world.mkdir("copy")
    return [world.probe("baselines-snapshot", {"product": world.at("products/demo"), "destination": world.at(where)}) for where in ("copy", "new/er/copy")]


def relative_paths(world):
    start(world)
    put_baseline(world, SEED, (SEED,))
    world.write("result.json", json.dumps(result(violation(LONG))))
    return [["baseline", "digest", "--product", "products/../products/demo//product.toml"],
            ["baseline", "digest", "--product", "./products/demo/product.toml"],
            ["baseline", "seed", "--product", "products/demo/product.toml", "--check", "structure", "--result", "result.json"],
            ["baseline", "seed", "--product", "products//demo/../demo/product.toml", "--check", "structure", "--result", "result.json"]]


def seeds(given, *extra, product=PRODUCT, check="structure"):
    def case(world):
        start(world, product)
        world.write("result.json", given if isinstance(given, (bytes, str)) else json.dumps(given))
        words = [word(world) if callable(word) else word for word in extra]
        return [seed(world, *words, check=check), digest_of(world)]
    return case


def seed_signed(world):
    """The documented steps: seed with a key, countersign, seed again after a fix, with the previous approval named."""
    start(world)
    world.write("result.json", json.dumps(result(violation(LONG), violation(STATEMENTS))))
    world.write("smaller.json", json.dumps(result(violation(LONG))))
    signing = ["--repo-sha", world.first, "--key", world.key("agent"), "--approvals", world.at("approvals")]
    return [seed(world, *signing), seed(world, *signing, "--reason", "second"), seed(world, *signing, result_name="smaller.json"),
            seed(world, "--approvals", world.at("approvals"), "--repo-sha", world.head, result_name="smaller.json"),
            seed(world, "--approvals", world.at("nowhere"), "--repo-sha", "", result_name="smaller.json")]


def seed_bad_key(world):
    start(world)
    world.write("result.json", json.dumps(result(violation(LONG))))
    return [seed(world, "--key", world.at("no-key"), "--repo-sha", world.first, "--approvals", world.at("approvals")),
            seed(world, "--key", world.key("agent"), "--repo-sha", "HEAD", "--approvals", world.at("approvals")),
            seed(world, "--key", world.key("agent"), "--repo-sha", world.first, "--approvals", world.at("approvals"), "--reason", ""),
            seed(world, "--key", world.key("agent"), "--approvals", world.at("approvals")),
            seed(world, "--key", "", "--repo-sha", world.first)]


def seed_unwritable(world):
    start(world)
    world.write("result.json", json.dumps(result(violation(LONG))))
    world.write("products/demo/baselines", "a file")
    return [seed(world), seed(world, result_name="no-result.json"), seed(world, product="products/none/product.toml")]


def name_versions(world, *scopes):
    for number, scope in enumerate(scopes):
        approvals.put(world, approvals.canonical(approvals.approval(world, scope=scope, reason=str(number))), human=None, sign_with=None)


def named(*scopes, **options):
    """Approvals that only name versions, with no signature."""
    def also(world):
        name_versions(world, *scopes)
        for name, data in options.get("files", ()):
            world.write("approvals/" + name, data)
    return also


def odd_approvals(world):
    """What is beside the approvals that name a version: a link, a directory, broken JSON, other scopes."""
    name_versions(world, scope_of("a" * 64), "demo:baselines/structure.toml:sha256:" + "A" * 64, "demo:baselines/structure.toml:sha256:",
                  scope_of("b" * 64, product="other"), scope_of("c" * 64) + "d")
    for stem, data in (("1", b"[1]"), ("2", b"{"), ("3", b'{"scope":1}'), ("4", b'"x"'), ("5", b"\xff"), ("6", b'{"scope":"a","scope":"b"}'), ("7", b"")):
        world.write("approvals/%s.json" % (stem * 64), data)
    world.link("approvals/%s.json" % ("8" * 64), "%s.json" % ("1" * 64))
    world.mkdir("approvals/%s.json" % ("9" * 64))
    world.write("approvals/%s.JSON" % ("d" * 64), json.dumps({"scope": scope_of("e" * 64)}))


def deep_approval(world):
    start(world)
    world.write("approvals/%s.json" % ("1" * 64), "[" * 100000)
    world.write("result.json", json.dumps(result(violation(LONG))))
    return [seed(world, "--approvals", world.at("approvals"))]


def apply_documents(*resolved, **options):
    """The step over written `approvals.resolved.json` documents."""
    def case(world):
        start(world)
        shas = put_baseline(world, SEED, (SEED, {LONG: 91}), directory="copy")
        commands = []
        for number, document in enumerate(resolved):
            text = document if isinstance(document, str) else json.dumps(document)
            name = "resolved-%d.json" % number
            world.write(name, text.replace("{scope}", scope_of(shas[0])).replace("{second}", scope_of(shas[1])))
            commands.append(apply(world, result(violation(LONG), violation(STATEMENTS), **options), resolved=name))
        return commands
    return case


def valid(*approvals_given, error=None):
    return {"error": error, "problems": [], "valid": list(approvals_given)}


def good(**changes):
    return {"kind": "ratchet", "scope": "{scope}", "reason": "r", "repo_sha": "a" * 40, "stem": "s" * 64, **changes}


def copy_is_odd(world):
    start(world)
    put_baseline(world, SEED, directory="copy")
    world.write("copy/structure.versions/%s.toml" % ("a" * 64), "x = 1")
    world.write("resolved.json", json.dumps(valid()))
    first = apply(world, result(violation(LONG)))
    world.write("links/structure.toml", rendered(SEED))
    request = {"baselines": world.at("linked"), "approvals": None, "resolved": world.at("none"), "product": "demo", "head": "", "result": result()}
    world.link("linked/structure.toml", "../links/structure.toml")
    bad = dict(request, baselines=world.at("bad"))
    world.write("bad/structure.toml", b"\xff")
    worse = dict(request, baselines=world.at("worse"))
    world.write("worse/structure.toml", "[function-length.\"a\"]\n")
    return [first, world.probe("baselines-apply", request), world.probe("baselines-apply", bad), world.probe("baselines-apply", worse),
            world.probe("baselines-apply", dict(request, baselines=world.at("empty"))), world.probe("baselines-apply", dict(request, baselines=None))]


MANY = {("function-length", "//a:a", "f"): 1, **{("function-length", "//util:util", "g%02d" % number): number for number in range(12)}, **SEED}


def seed_unlisted_approvals(world):
    """The approvals directory cannot be listed: the seed fails, as the snapshot of a grade does."""
    start(world)
    world.write("result.json", json.dumps(result(violation(LONG))))
    world.mkdir("approvals")
    put_baseline(world, SEED, directory="copy")
    world.write("resolved.json", json.dumps(valid()))
    os.chmod(world.at("approvals"), 0)
    return [seed(world, "--approvals", world.at("approvals")), apply(world, result(violation(LONG)))]


def usage(*commands):
    return lambda world: [list(command) for command in commands]


LARGE = 10 ** 30
CASES = {
    "baseline-usage": usage(["baseline"], ["baseline", "bad"], ["baseline", "seed"], ["baseline", "digest"], ["baseline", "digest", "--product"],
                            ["baseline", "seed", "--product", "p", "--check", "structure"], ["baseline", "digest", "--product", "none", "more"],
                            ["baseline", "digest", "--prod", "none"]),
    "baseline-none": no_directory,
    "baseline-directory-is-odd": directory_is_odd,
    "baseline-destination-exists": destination_exists,
    "baseline-relative-paths": relative_paths,
    "baseline-digest": files(("structure.toml", rendered(SEED)), ("structure.versions/%s.toml" % digest(rendered(SEED)), rendered(SEED)),
                             ("structure.versions/%s.toml" % digest(rendered({LONG: 80})), rendered({LONG: 80}))),
    "baseline-digest-empty": files(),
    "baseline-digest-no-versions": files(("structure.toml", rendered(SEED)), ("structure.versions", None)),
    "baseline-digest-only-versions": files(("structure.versions/%s.toml" % digest(rendered(SEED)), rendered(SEED))),
    "baseline-stray-file": files(("structure.toml", rendered(SEED)), ("notes.txt", "x")),
    "baseline-stray-directory": files(("more", None)),
    "baseline-link": files(("structure.toml", ("../product.toml",))),
    "baseline-link-broken": files(("structure.toml", ("gone",))),
    "baseline-is-a-directory": files(("structure.toml", None)),
    "baseline-other-check": files(("decoupling.toml", "")),
    "baseline-other-versions": files(("decoupling.versions", None)),
    "baseline-no-check": files((".toml", "")),
    "baseline-no-check-versions": files((".versions", None)),
    "baseline-check-not-utf8": files(("a\udcff.toml", "")),
    "baseline-versions-is-a-file": files(("structure.versions", "x")),
    "baseline-versions-is-a-link": files(("structure.versions", ("..",))),
    "baseline-version-link": files(("structure.versions/%s.toml" % ("a" * 64), ("../../product.toml",))),
    "baseline-version-directory": files(("structure.versions/%s.toml" % ("a" * 64), None)),
    "baseline-version-misnamed": version(rendered(SEED), "a" * 64 + ".toml"),
    "baseline-version-name": version(rendered(SEED), "readme"),
    "baseline-version-name-upper": version(rendered(SEED), "A" * 64 + ".toml"),
    "baseline-version-not-toml": version("x = = 1\n"),
    "baseline-version-other-rule": version("[recursion.\"a\"]\nf = 1\n"),
    "baseline-version-not-utf8": version(b"# \xff\n"),
    "baseline-not-utf8": current(b"[function-length]\n\xff"),
    "baseline-bom": current(b"\xef\xbb\xbf" + rendered(SEED).encode()),
    "baseline-empty": current(""),
    "baseline-comments": current("# nothing\r\n"),
    "baseline-not-toml": current("this is = = not toml"),
    "baseline-other-rule": current('[recursion."//a:a"]\nf = 1\n'),
    "baseline-rule-not-a-table": current("function-length = 1\n"),
    "baseline-rule-list": current("[[function-length]]\na = 1\n"),
    "baseline-old-list": current('[function-length]\n"//a:a" = ["f"]\n'),
    "baseline-empty-table": current('[function-length."//a:a"]\n'),
    "baseline-empty-rule": current("[function-length]\n"),
    "baseline-path-space": current('[function-length."//a a"]\nf = 1\n'),
    "baseline-path-empty": current('[function-length.""]\nf = 1\n'),
    "baseline-path-wide-space": current('[function-length."a\\u3000b"]\nf = 1\n'),
    "baseline-path-control": current('[function-length."a\\u007f"]\nf = 1\n'),
    "baseline-path-next-line": current('[function-length."a\\u0085"]\nf = 1\n'),
    "baseline-path-unicode": current('[function-length."é\\U0001F600"]\n"ü" = 1\n'),
    "baseline-symbol-space": current('[function-length."//a:a"]\n"f g" = 1\n'),
    "baseline-symbol-quote": current("[function-length.\"//a:a\"]\n\"f'\\\"\" = -1\n"),
    "baseline-symbol-empty": current('[function-length."//a:a"]\n"" = 1\n'),
    "baseline-measure-negative": current('[function-length."//a:a"]\nf = -1\n'),
    "baseline-measure-minus-zero": current('[function-length."//a:a"]\nf = -0\n'),
    "baseline-measure-float": current('[function-length."//a:a"]\nf = 1.5\n'),
    "baseline-measure-true": current('[function-length."//a:a"]\nf = true\n'),
    "baseline-measure-text": current('[function-length."//a:a"]\nf = "1"\n'),
    "baseline-measure-table": current('[function-length."//a:a"]\nf.g = 1\n'),
    "baseline-measure-huge": current('[function-length."//a:a"]\nf = %d\n' % LARGE),
    "baseline-second-defect": current('[function-length."//a:a"]\nf = 1\n[recursion]\n'),
    "baseline-product-bad": files(raw_product='name = "Demo"\n[layout]\ninclude = ["x"]\n'),
    "baseline-product-not-toml": files(raw_product="x"),
    "seed": seeds(result(violation(LONG), violation(STATEMENTS), violation(OTHER, 81), violation(FILE, 600))),
    "seed-nothing": seeds(result()),
    "seed-unlisted-approvals": seed_unlisted_approvals,
    "seed-info-only": seeds(result({"rule": "function-length", "severity": "info"}, {"rule": "x"}, {})),
    "seed-baselined": seeds(result({**violation(LONG, 60), "rule": "baselined", "severity": "info", "violation": "function-length", "entry": "x"},
                                   violation(STATEMENTS), violation(LONG, 50))),
    "seed-baselined-no-violation": seeds(result({**violation(LONG), "rule": "baselined"})),
    "seed-baselined-odd-violation": seeds(result({**violation(LONG), "rule": "baselined", "violation": ["function-length"]})),
    "seed-twice": seeds(result(violation(LONG, 90), violation(LONG, 95), violation(LONG, 91))),
    "seed-huge": seeds(result(violation(LONG, LARGE), violation(LONG, LARGE + 1), violation(LONG, 5))),
    "seed-zero": seeds(result(violation(LONG, 0))),
    "seed-sorted": seeds(result(*(violation((rule, module, name)) for rule in ("statement-count", "function-length") for module in ("//b:b", "//a:a", "//é")
                                  for name in ("z", "A", "_", "a-b", "a.b", "é", "￿", "\U0001f600")))),
    "seed-odd-names": seeds(result(violation(("function-length", "a\"b\\c", "x'y")), violation(("function-length", "a b", "x")),
                                   violation(("function-length", "a", "x\ty")), violation(("function-length", "", "x")))),
    "seed-surrogate": seeds(json.dumps(result(violation(("function-length", "a\ud800", "b\udc80"))))),
    "seed-no-measure": seeds(result(violation(LONG, None))),
    "seed-text-measure": seeds(result(violation(LONG, "90"))),
    "seed-float-measure": seeds(result(violation(LONG, 90.0))),
    "seed-true-measure": seeds(result(violation(LONG, True))),
    "seed-negative-measure": seeds(result(violation(LONG, -1))),
    "seed-unhashable-rule": seeds(result({"rule": {}, "severity": "error"})),
    "seed-unhashable-module": seeds(result({"rule": "function-length", "severity": "error", "module": []})),
    "seed-finding-text": seeds(result("x")),
    "seed-findings-object": seeds({**result(), "findings": {}}),
    "seed-no-findings": seeds({"gate": "structure"}),
    "seed-result-list": seeds([]),
    "seed-result-broken": seeds("{"),
    "seed-result-not-utf8": seeds(b"\xff"),
    "seed-result-nan": seeds('{"gate":"structure","findings":[{"rule":NaN}]}'),
    "seed-other-gate": seeds(result(gate="symbols")),
    "seed-unknown-check": seeds(result(gate="symbols"), check="symbols"),
    "seed-empty-check": seeds(result(gate=""), check=""),
    "seed-unicode-check": seeds(result(gate="é"), check="é"),
    "seed-product-bad": seeds(result(), product="name = 1\n"),
    "seed-signed": seed_signed,
    "seed-bad-key": seed_bad_key,
    "seed-unwritable": seed_unwritable,
    "seed-deep-approval": deep_approval,
    "apply-covered": graded([violation(LONG), violation(STATEMENTS)]),
    "apply-many-symbols": graded([violation(LONG), violation(STATEMENTS), violation(("function-length", "//util:util", "g11"), 12)], listed=MANY,
                                 versions=(MANY,)),
    "apply-moved": graded([violation(LONG, 60, 300), violation(STATEMENTS, line=300)]),
    "apply-twin": graded([violation(LONG), violation(STATEMENTS), violation(LONG, line=9)]),
    "apply-grown": graded([violation(LONG, 91, baseline_measure=3), violation(STATEMENTS)]),
    "apply-no-measure": graded([violation(LONG, None), violation(STATEMENTS)]),
    "apply-new": graded([violation(LONG), violation(STATEMENTS), violation(OTHER)]),
    "apply-others": graded([violation(LONG), violation(STATEMENTS), {"rule": "recursion", "severity": "error", "function": "f"},
                            {"rule": "function-length", "severity": "info"}, {"rule": "baselined", "severity": "info"}]),
    "apply-odd-fields": graded([violation(LONG, violation="v", entry="e", more=[1, {"a": None}]), violation(STATEMENTS)]),
    "apply-stale": graded([violation(LONG)]),
    "apply-all-stale": graded([]),
    "apply-unsigned-entry": graded([violation(LONG), violation(STATEMENTS), violation(OTHER)], listed={**SEED, OTHER: 90}),
    "apply-raised-measure": graded([violation(LONG, 95), violation(STATEMENTS)], listed={**SEED, LONG: 95}),
    "apply-shrunk": graded([violation(LONG, 85)], listed={LONG: 85}),
    "apply-no-version": graded([violation(LONG), violation(STATEMENTS)], versions=(), signers=()),
    "apply-unsigned-version": graded([violation(LONG), violation(STATEMENTS)], signers=()),
    "apply-agent-only": graded([violation(LONG), violation(STATEMENTS)], signers=(lambda world, sha: sign_version(world, sha, human=None),)),
    "apply-agent-as-human": graded([violation(LONG)], signers=(lambda world, sha: sign_version(world, sha, human=("agent", "c-rigor-gate-human")),)),
    "apply-other-kind": graded([violation(LONG)], signers=(lambda world, sha: sign_version(world, sha, kind="suppression"),)),
    "apply-other-product": graded([violation(LONG)], signers=(lambda world, sha: sign_version(world, sha, product="other"),)),
    "apply-other-check": graded([violation(LONG)], signers=(lambda world, sha: sign_version(world, sha, check="symbols"),)),
    "apply-conflict": graded([violation(LONG), violation(STATEMENTS)], versions=(SEED, {LONG: 80}), signers=(sign_version, sign_version)),
    "apply-conflict-unsigned": graded([violation(LONG)], also=named(scope_of("a" * 64), scope_of("b" * 64), scope_of("a" * 64))),
    "apply-conflict-no-file": graded([violation(LONG)], listed={}, raw="", versions=(), signers=(), also=named(scope_of("a" * 64), scope_of("b" * 64))),
    "apply-named-twice": graded([violation(LONG), violation(STATEMENTS)], also=named(scope_of(digest(rendered(SEED))))),
    "apply-odd-approvals": graded([violation(LONG)], also=odd_approvals),
    "apply-other-gate": graded([violation(LONG)], gate="symbols"),
    "apply-no-approvals": graded([violation(LONG)], apply={"approvals_directory": None}),
    "apply-missing-approvals": graded([violation(LONG)], apply={"approvals_directory": "nowhere"}),
    "apply-no-head": graded([violation(LONG)], apply={"head": ""}),
    "apply-not-resolved": graded([violation(LONG)], apply={"resolved": "nowhere.json"}),
    "apply-metadata": graded([violation(LONG), violation(STATEMENTS)], metadata={"approvals_used": ["z", "a", "a"], "baseline": 1, "modules": 3}),
    "apply-metadata-text": graded([violation(LONG)], metadata={"approvals_used": "ab"}),
    "apply-metadata-kept": graded([], metadata={"approvals_used": ["z", "a"]}),
    "apply-metadata-unhashable": graded([violation(LONG)], metadata={"approvals_used": [[]]}),
    "apply-metadata-number": graded([violation(LONG)], metadata={"approvals_used": 3}),
    "apply-finding-text": graded(["x"]),
    "apply-finding-null": graded([violation(LONG), None]),
    "apply-finding-no-rule": graded([{"severity": "error"}]),
    "apply-finding-no-severity": graded([{"rule": "x"}]),
    "apply-finding-unhashable": graded([{"rule": [], "severity": "error"}]),
    "apply-huge": graded([violation(LONG, LARGE), violation(STATEMENTS, LARGE + 1)], listed={LONG: LARGE, STATEMENTS: LARGE},
                         versions=({LONG: LARGE, STATEMENTS: LARGE + 5},)),
    "apply-files": graded([violation(FILE), violation(("line-length", "//core:core", "core/core.c"), 200)],
                          listed={FILE: 600, ("line-length", "//core:core", "core/core.c"): 200},
                          versions=({FILE: 600, ("line-length", "//core:core", "core/core.c"): 200},)),
    "apply-copy-is-odd": copy_is_odd,
    "apply-documents": apply_documents(valid(good()), valid(), valid(good(kind="suppression")), valid(good(stem=3)), valid(good(stem=None)),
                                       valid(good(stem=[])), valid(good(scope=1), good()), valid(good(), good(stem="t" * 64)),
                                       valid(good(), good(scope="{second}", stem="u" * 64)), valid(good(), error="broken"), [], "{", valid({"kind": "ratchet"}),
                                       {"valid": [], "problems": []}, valid(1)),
    "apply-documents-used": apply_documents(valid(good()), valid(good(stem="a")), approvals_used=["b", "a"]),
}
