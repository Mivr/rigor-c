"""Cases of `rigor verdict`, of the snapshot of a grade's inputs and of the verdict a grade writes: the situations of the
gate's test_verdict, test_verdict_inputs and test_grade_verdict, and malformed input."""

import hashlib
import json
import os

import command_approvals as approvals
import command_baselines as baselines
from command_world import DEFAULT_PATH

ORDER = "clone\nassemble\nbuild\n"
BUCK = 'fetched_tree(\n    name = "llvm",\n    urls = ["x"],\n    sha256 = "%s",\n)\nfetched_tree(name = "sysroot", sha256 = "%s")\n' % ("1" * 64, "2" * 64)
VERSION = "3" * 64 + "\n"
SHA = "a" * 64
COMMIT = "b" * 40
HASHES = ("task_sha256", "product_toml_sha256", "policy_sha256", "expected_tests_sha256", "expected_tests_previous_sha256", "ram_budget_sha256",
          "approvals_sha256", "allowed_signers_sha256", "order_sha256", "witness_sha256", "perf_sha256", "fuzz_regressions_sha256", "sim_spec_sha256",
          "sim_regressions_sha256", "sim_salt_id", "oracle_sha256", "oracle_policy_sha256", "oracle_normalise_sha256", "oracle_excluded_sha256",
          "baselines_sha256")


def digest(text):
    return hashlib.sha256(text.encode() if isinstance(text, str) else text).hexdigest()


def result(gate, *findings, status=None, **metadata):
    given = baselines.result(*findings, gate=gate, **metadata)
    return {**given, "status": status} if status else given


def error(**fields):
    return {"rule": "r", "severity": "error", **fields}


def info(**fields):
    return {"rule": "i", "severity": "info", **fields}


def put(world, *results, **raw):
    world.mkdir("results")
    for given in results:
        world.write("results/%s.json" % given["gate"], json.dumps(given))
    for name, data in raw.items():
        world.write("results/%s.json" % name, data)


def verdict(world, order="order.txt", results="results", out="verdict.json"):
    return ["verdict", "--order", world.at(order), "--results", world.at(results), "--out", world.at(out)]


def command(*results, order=ORDER, also=None, **raw):
    def case(world):
        if order is not None:
            world.write("order.txt", order)
        put(world, *results, **raw)
        if also is not None:
            also(world)
        return [verdict(world)]
    return case


def one(document):
    """A single gate `a` whose result file holds DOCUMENT."""
    return command(order="a\n", a=document if isinstance(document, (str, bytes)) else json.dumps(document))


PASSING = [result("clone"), result("assemble"), result("build")]


def stale_verdict(world):
    world.write("order.txt", "a\n")
    world.write("verdict.json", "old")
    put(world, a="{")
    return [verdict(world), verdict(world, out="no/such/verdict.json"), verdict(world, results="order.txt"), verdict(world, results="none"),
            verdict(world, order="none"), verdict(world, order="results")]


def odd_entries(world):
    world.mkdir("results/build.json")
    world.write("elsewhere.json", json.dumps(result("assemble")))
    world.link("results/assemble.json", "../elsewhere.json")


def unlisted(world):
    for name in ("z.json", "b.json", "c.txt", "deep", "x\udcff.json", "é.json", ".json"):
        world.write("results/" + name, "x")


# ------------------------------------------------------------------------------------------------ the verdict of a grade

def assembled(buck=BUCK, version=VERSION, **more):
    manifest = [[".buckconfig", SHA], ["gate/toolchains/BUCK", digest(buck)], ["gate/tools/buck2.version", digest(version)]]
    return {"manifest": manifest, "worker_image": "sha256:" + "4" * 64, **more}


def cloned(**changes):
    return {"head": COMMIT, "base": "c" * 40, "merge_base": "d" * 40, **changes}


def grade(world, **changes):
    request = {"order": ORDER, "order_file": world.at("inputs/order.txt"), "results": world.at("results"), "out": world.at("verdict.json"), "tree": world.at("tree"),
               "approvals": None, "resolved": world.at("resolved.json"), "head": COMMIT, "gate_sha": "e" * 40, "gate_clean": True, "uncached": False,
               "product": "demo", "tier": "nightly", "inputs": {key: None if key.startswith(("sim", "oracle", "fuzz")) else SHA for key in HASHES}}
    request.update(changes)
    return world.probe("verdict-grade", request)


def graded(*results, buck=BUCK, version=VERSION, clone=None, assemble=None, also=None, **changes):
    def case(world):
        put(world, result("clone", **(cloned() if clone is None else clone)),
            result("assemble", **(assembled() if assemble is None else assemble)), *results)
        for name, data in (("toolchains/BUCK", buck), ("tools/buck2.version", version)):
            if data is not None:
                world.write("tree/gate/" + name, data)
        if also is not None:
            also(world)
        return [grade(world, **{key: value(world) if callable(value) else value for key, value in changes.items()})]
    return case


def manifest(*pairs, **options):
    return graded(result("build"), assemble=assembled(manifest=pairs[0] if len(pairs) == 1 else list(pairs)), **options)


def pinned(buck):
    return graded(result("build"), buck=buck, assemble=assembled(buck=buck))


def version(text):
    return graded(result("build"), version=text, assemble=assembled(version=text))


def unused(*listed, resolved=None, order=ORDER, **options):
    """A grade with approvals; the gates list LISTED as used."""
    valid = [{"kind": "suppression", "scope": "s%d" % i, "reason": "r", "repo_sha": COMMIT, "stem": stem}
             for i, stem in enumerate(("f" * 64, "a" * 64, "c" * 64))] if resolved is None else resolved
    document = valid if isinstance(valid, (dict, str)) else {"error": None, "problems": [], "valid": valid}
    results = [result("build", approvals_used=used) for used in listed[:1]]
    return graded(*results, order=order, approvals=lambda world: world.at("approvals"),
                  also=lambda world: world.write("resolved.json", document if isinstance(document, str) else json.dumps(document)), **options)


def stems(*given):
    return [{"kind": "k", "scope": i, "reason": "r", "repo_sha": COMMIT, "stem": stem} for i, stem in enumerate(given)]


def input_change(**changes):
    return graded(result("build"), inputs={**{key: SHA for key in HASHES}, **changes})


# ------------------------------------------------------------------------------------------------ the snapshot of the inputs

PRODUCT_FILES = ("policy.toml", "expected-tests.json", "expected-tests.previous.json", "ram-budget.toml", "architecture.toml", "fuzz-regressions.json",
                 "decoupling.toml", "decoupling-baseline.toml", "sim.toml", "sim-regressions.json", "sim-salt.public", "oracle-policy.toml",
                 "oracle-normalise.toml", "oracle-excluded.toml")


def inputs(world, **changes):
    request = {name: world.at(name) for name in ("task", "approvals", "allowed_signers", "human_signers", "order_file", "work")}
    request.update({"product": world.at("products/demo/product.toml"), "sim_salt": None, **changes})
    return world.probe("verdict-inputs", request)


def sources(world, names=PRODUCT_FILES):
    for name in ("task", "allowed_signers", "human_signers", "order_file"):
        world.write(name, "the %s\n" % name)
    world.write("products/demo/product.toml", baselines.PRODUCT)
    for name in names:
        world.write("products/demo/" + name, "00ff\n" if name == "sim-salt.public" else "of " + name)
    world.write("approvals/b.json", "x")
    world.write("approvals/a.txt", b"\xff")


def snapshot(also=None, names=PRODUCT_FILES, **changes):
    def case(world):
        sources(world, names)
        if also is not None:
            also(world)
        return [inputs(world, **{key: value(world) if callable(value) else value for key, value in changes.items()})]
    return case


def odd_bundle(world):
    world.link("approvals/link", "b.json")
    world.link("approvals/broken\udcff", "no\udcfe")
    world.mkdir("approvals/directory/below")
    world.write("approvals/é", "")


def salt(text, hidden=False):
    def also(world):
        world.write("salt" if hidden else "products/demo/sim-salt.public", text)
    return snapshot(also, **({"sim_salt": lambda world: world.at("salt")} if hidden else {}))


def unreadable_approvals(world):
    """The errors about the approvals bundle show its names as bytes."""
    sources(world, ())
    world.mkdir("closed")
    for name in ("approvals/b.json", "closed"):
        os.chmod(world.at(name), 0)
    return [inputs(world), inputs(world, work=world.at("second"), approvals=world.at("closed"))]


unreadable_approvals.never_as_root = True


def missing_sources(world):
    sources(world)
    world.link("link", "task")
    return [inputs(world, work=world.at("w%d" % i), **{name: world.at(value)})
            for i, (name, value) in enumerate((name, value) for name in ("task", "allowed_signers", "human_signers", "order_file", "approvals", "product")
                                              for value in ("none", "link", "approvals"))]


def snapshot_twice(world):
    sources(world, ())
    return [inputs(world, approvals=None), inputs(world)]


def snapshot_baselines(world):
    sources(world)
    baselines.put_baseline(world, baselines.SEED, (baselines.SEED,))
    world.write("products/bad/product.toml", "x")
    world.write("products/bad/baselines/x", "x")
    return [inputs(world), inputs(world, work=world.at("second"), product=world.at("products/bad/product.toml"))]


def signing(world):
    """The signature of a verdict, with the caller's environment."""
    world.write("verdict.json", "{}\n")
    world.write("plain", "x")
    world.environment = {"OTHER": "kept"}
    return [world.probe("verdict-sign", {"path": world.at("verdict.json"), "key": world.key("gate")})]


def scripted_signing(script):
    def case(world):
        world.write("verdict.json", "{}\n")
        world.program("ssh-keygen", "#!/bin/sh\n" + script)
        return [world.probe("verdict-sign", {"path": world.at("verdict.json"), "key": "k"})]
    case.stand_in_only = True
    return case


def signing_path(world):
    """The signer gets the PATH it was found with."""
    world.write("verdict.json", "{}\n")
    world.path = DEFAULT_PATH
    world.program("ssh-keygen", "#!/bin/sh\necho \"$PATH\" >&2\nexit 3\n")
    safe = world.at("bin") + ":" + world.path
    return world.planted(world.probe("verdict-sign", {"path": world.at("verdict.json"), "key": "k"}), (".:" + safe, ":near:%s:" % safe))


signing_path.stand_in_only = True


def no_tool(world):
    world.write("verdict.json", "{}\n")
    world.environment = {"PATH": world.at("nobin")}
    return [world.probe("verdict-sign", {"path": world.at("verdict.json"), "key": "k"})]


CASES = {
    "verdict-usage": baselines.usage(["verdict"], ["verdict", "--order", "o", "--results", "r"], ["verdict", "--order", "o", "--results", "r", "--out", "v", "x"]),
    "verdict-all-pass": command(*PASSING),
    "verdict-info": command(result("clone", info(), info(a=1)), *PASSING[1:]),
    "verdict-fail": command(result("clone", error(), info()), *PASSING[1:]),
    "verdict-not-run": command(*PASSING[1:]),
    "verdict-none-run": command(),
    "verdict-baselined": command(result("clone", {"rule": "baselined", "severity": "info"}), *PASSING[1:]),
    "verdict-baselined-fail": command(result("clone", {"rule": "baselined", "severity": "error"}), *PASSING[1:]),
    "verdict-sorted-findings": command(result("a", error(b=2), error(b=1), error(a="é"), error(a="z"), error(b=1)), order="a"),
    "verdict-metadata": command(result("clone", seconds=1.5, é={"b": [1e100, -0.0, 10 ** 30], "a": None}), *PASSING[1:]),
    "verdict-long-names": command(result("a-very-long-gate.name_9"), order="a-very-long-gate.name_9\n"),
    "verdict-unlisted": command(*PASSING, also=unlisted),
    "verdict-odd-entries": command(result("clone"), also=odd_entries),
    "verdict-linked-result": command(result("clone"), also=lambda world: world.link("results/assemble.json", "clone.json")),
    "verdict-broken-link": command(result("clone"), also=lambda world: world.link("results/assemble.json", "gone")),
    "verdict-stale": stale_verdict,
    "order-empty": command(order=""),
    "order-no-newline": command(*PASSING, order=ORDER[:-1]),
    "order-blank-line": command(order="a\n\nb\n"),
    "order-two-newlines": command(order="a\n\n"),
    "order-repeated": command(order="a\nb\na\n"),
    "order-upper": command(order="a\nB\n"),
    "order-space": command(order="a \n"),
    "order-carriage-return": command(order="a\r\nb\r\n"),
    "order-dash-first": command(order="-a\n"),
    "order-dots": command(order="a..-_b\n"),
    "order-not-utf8": command(order=b"a\n\xff\n"),
    "order-unicode": command(order="é\n"),
    "result-not-json": one("{"),
    "result-empty": one(""),
    "result-not-utf8": one(b"\xff"),
    "result-repeated-key": one('{"gate":"a","gate":"a"}'),
    "result-nan": one('{"gate":"a","status":"PASS","findings":[],"metadata":{"x":NaN}}'),
    "result-infinite": one('{"gate":"a","status":"PASS","findings":[],"metadata":{"x":1e999}}'),
    "result-infinite-finding": one('{"gate":"a","status":"PASS","findings":[{"rule":"r","severity":"info","x":1e999}],"metadata":{}}'),
    "result-list": one([]),
    "result-more-keys": one({**result("a"), "more": 1}),
    "result-fewer-keys": one({"gate": "a", "status": "PASS", "findings": []}),
    "result-other-gate": one(result("b")),
    "result-odd-gate": one({**result("a"), "gate": ["a", 1.5, None]}),
    "result-status": one(result("a", status="BASELINED")),
    "result-status-list": one({**result("a"), "status": ["PASS"]}),
    "result-findings-object": one({**result("a"), "findings": {}}),
    "result-metadata-list": one({**result("a"), "metadata": []}),
    "result-finding-text": one(result("a", "x")),
    "result-finding-no-rule": one(result("a", {"severity": "info"})),
    "result-finding-rule-number": one(result("a", {"rule": 1, "severity": "info"})),
    "result-finding-no-severity": one(result("a", {"rule": "r"})),
    "result-finding-severity": one(result("a", {"rule": "r", "severity": ["error"]})),
    "result-pass-with-error": one(result("a", error(), status="PASS")),
    "result-fail-without-error": one(result("a", info(), status="FAIL")),
    "result-deep": one("[" * 200000),
    "grade-pass": graded(result("build")),
    "grade-uncached-merge": graded(result("build"), uncached=True, tier="merge"),
    "grade-no-tier": graded(result("build"), tier=None),
    "grade-fail": graded(result("build", error())),
    "grade-empty-order": graded(order=""),
    "grade-bad-order": graded(order="A\n"),
    "grade-no-results": lambda world: [world.mkdir("results") and grade(world), grade(world, results=world.at("none"))],
    "grade-clone-odd": graded(result("build"), clone=cloned(head="B" * 40, base=None, merge_base=3)),
    "grade-clone-odd-fail": graded(result("build", error()), clone=cloned(head="B" * 40, base=None, merge_base="b" * 41)),
    "grade-dirty": graded(result("build"), gate_clean=False),
    "grade-gate-sha": graded(result("build"), gate_sha="short"),
    "grade-no-product": graded(result("build"), product=""),
    "grade-image-missing": graded(result("build"), assemble={"manifest": assembled()["manifest"]}),
    "grade-image-odd": graded(result("build", error()), assemble=assembled(worker_image="md5:1")),
    "grade-image-number": graded(result("build", error()), assemble=assembled(worker_image=5)),
    "grade-image-empty": graded(result("build", error()), assemble=assembled(worker_image="sha256:")),
    "grade-seed-digest": graded(result("build"), result("sim", seed_digest="5" * 64), order=ORDER + "sim\n"),
    "grade-seed-digest-odd": graded(result("build", error()), result("sim", seed_digest=["x"]), order=ORDER + "sim\n"),
    "grade-seed-digest-odd-pass": graded(result("build"), result("sim", seed_digest=["x"]), order=ORDER + "sim\n"),
    "grade-sim-unlisted": graded(result("build"), result("sim", seed_digest="5" * 64)),
    "grade-manifest-empty": manifest([]),
    "grade-manifest-empty-fail": graded(result("build", error()), assemble={}),
    "grade-manifest-object": manifest(dict(assembled()["manifest"])),
    "grade-manifest-last-wins": manifest(*assembled()["manifest"], [".buckconfig", "9" * 64]),
    "grade-manifest-null": manifest(None),
    "grade-manifest-number": manifest(3),
    "grade-manifest-text": manifest("ab"),
    "grade-manifest-numbers": manifest([1, 2]),
    "grade-manifest-null-pair": manifest([["a", 1], None]),
    "grade-manifest-short-pair": manifest([["a", 1], ["b"]]),
    "grade-manifest-long-pair": manifest([[1, 2, 3]]),
    "grade-manifest-text-pairs": manifest(["ab", {"x": 1, "y": 2}]),
    "grade-manifest-unhashable": manifest([[[], 1]]),
    "grade-manifest-no-buck": manifest([[".buckconfig", SHA]]),
    "grade-manifest-buck-null": manifest([["gate/toolchains/BUCK", None]]),
    "grade-manifest-no-version": manifest([["gate/toolchains/BUCK", digest(BUCK)]]),
    "grade-manifest-no-buckconfig": manifest(assembled()["manifest"][1:]),
    "grade-manifest-buckconfig-odd": manifest([[".buckconfig", 5]] + assembled()["manifest"][1:]),
    "grade-buck-changed": graded(result("build"), buck=BUCK + "#"),
    "grade-buck-gone": graded(result("build"), buck=None),
    "grade-version-changed": graded(result("build"), version="x"),
    "grade-version-spaces": version("\n\t \x1c" + "3" * 64 + " \r\n"),
    "grade-version-upper": version("A" * 64),
    "grade-version-empty": version(""),
    "grade-version-not-ascii": version("3" * 63 + "é"),
    "grade-buck-not-utf8": pinned(b"\xff"),
    "pin-none": pinned(""),
    "pin-no-sysroot": pinned(BUCK.replace('"sysroot"', '"sysroots"')),
    "pin-spaces": pinned(BUCK.replace('name = "llvm",', 'name\n=　"llvm"\t,').replace("sha256 =", "sha256 =\n")),
    "pin-no-spaces": pinned(BUCK.replace(" = ", "=")),
    "pin-after-the-call": pinned('x(name = "llvm", y())\n' + 'sha256 = "%s"\n' % ("5" * 64) + 'x(name = "sysroot", sha256 = "%s")' % ("6" * 64)),
    "pin-second-call": pinned('x(name = "llvm", y())\n' + BUCK),
    "pin-two-in-a-call": pinned('x(name = "llvm", name = "sysroot", sha256 = "%s", sha256 = "%s")' % ("5" * 64, "6" * 64)),
    "pin-bad-then-good": pinned('x(name = "llvm", sha256 = "%s", sha256 = "%s0", sha256 = "%s", name = "sysroot", sha256 = "%s")'
                                % ("A" * 64, "5" * 64, "6" * 64, "7" * 64)),
    "pin-before-the-name": pinned('x(sha256 = "%s", name = "llvm")\nx(name = "sysroot", sha256 = "%s")' % ("5" * 64, "6" * 64)),
    "pin-in-a-comment": pinned('# rename = "llvm", sha256 = "%s"\n' % ("8" * 64) + BUCK),
    "pin-single-quotes": pinned(BUCK.replace('"', "'")),
    "pin-cut": pinned('x(name = "llvm", sha256 = "%s' % ("5" * 64)),
    "inputs-missing-key": graded(result("build"), inputs={"task_sha256": SHA}),
    "inputs-unknown-key": input_change(zz=1, é=2),
    "inputs-replaced-key": input_change(head="x", tier=5, gate_sha=None),
    "inputs-null": input_change(task_sha256=None, order_sha256=None),
    "inputs-odd": input_change(task_sha256=SHA.upper(), policy_sha256=5, witness_sha256="", approvals_sha256=["x"], perf_sha256=False),
    "unused-some": unused(["a" * 64]),
    "unused-none": unused(["a" * 64, "c" * 64, "f" * 64]),
    "unused-no-list": unused("a" * 64),
    "unused-no-gate-lists": unused(None),
    "unused-gate-not-run": unused(["a" * 64], order=ORDER + "later\n"),
    "unused-no-head": unused([], head=""),
    "unused-no-approvals": graded(result("build"), approvals=None, resolved="nowhere"),
    "unused-no-file": graded(result("build"), approvals="x"),
    "unused-error": unused([], resolved={"error": "broken", "problems": [], "valid": []}),
    "unused-not-a-document": unused([], resolved="[]"),
    "unused-unhashable": unused([["a"]]),
    "unused-numbers": unused([2, True], resolved=stems(3, 1.0, 2, 0)),
    "unused-mixed-stems": unused([], resolved=stems("a", 1)),
    "unused-one-null": unused([None], resolved=stems(None)),
    "unused-two-nulls": unused([], resolved=stems(None, None)),
    "unused-list-stem": unused([], resolved=stems([1])),
    "unused-same-stems": unused([], resolved=stems("b", "a", "b")),
    "snapshot": snapshot(),
    "snapshot-nothing-optional": snapshot(names=("policy.toml",), approvals=None),
    "snapshot-no-product-files": snapshot(names=()),
    "snapshot-odd-approvals": snapshot(odd_bundle),
    "snapshot-linked-files": snapshot(lambda world: world.link("products/demo/extra", "x") and world.link("products/demo/policy.toml", "product.toml"), names=()),
    "snapshot-approvals-empty": snapshot(lambda world: world.mkdir("none-there"), approvals=lambda world: world.at("none-there")),
    "snapshot-unreadable-approvals": unreadable_approvals,
    "snapshot-missing-sources": missing_sources,
    "snapshot-twice": snapshot_twice,
    "snapshot-baselines": snapshot_baselines,
    "salt-public-empty": salt(""),
    "salt-public-newline": salt("\n"),
    "salt-public-two-newlines": salt("00\n\n"),
    "salt-public-upper": salt("AA"),
    "salt-public-odd": salt("abc"),
    "salt-public-long": salt("ab" * 65),
    "salt-public-longest": salt("ab" * 64 + "\n"),
    "salt-public-not-ascii": salt("00é"),
    "salt-hidden": salt("00ff10", hidden=True),
    "salt-hidden-bad": salt("zz", hidden=True),
    "salt-hidden-not-ascii": salt(b"\x80", hidden=True),
    "salt-hidden-missing": snapshot(sim_salt=lambda world: world.at("none")),
    "salt-hidden-link": snapshot(lambda world: world.link("salt", "task"), sim_salt=lambda world: world.at("salt")),
    "salt-hidden-directory": snapshot(sim_salt=lambda world: world.at("approvals")),
    "sign-verdict": signing,
    "sign-no-tool": no_tool,
    "sign-path": signing_path,
    "sign-tool-fails": scripted_signing('printf " bad \\377 key\\n\\n" >&2\nexit 3\n'),
    "sign-tool-writes-nothing": scripted_signing("exit 0\n"),
    "sign-tool-fails-after-writing": scripted_signing('echo x > "$7.sig"\nexit 1\n'),
    "sign-tool-dies": scripted_signing('echo x > "$7.sig"\nkill -9 $$\n'),
}
