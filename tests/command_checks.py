"""Cases of the standalone checks (`facts`, `buckfiles`, `structure`, `policy-check`, `fuzz`, `guards`, `sim`,
`oracle`, `suppressions`): the inputs of the judges' own cases (`differential_*.py`) given to the commands, and what only the
commands do."""

import hashlib

import command_approvals as approvals
import command_baselines as baselines
import command_gitfacts as gitfacts
import command_judged
import differential_applicability
import differential_buckfiles
import differential_facts as facts
import differential_fuzz
import differential_modes
import differential_oracle
import differential_sim
import differential_structure
import differential_structure_data as data
import differential_suppressions as lines


def placed(world, case):
    """The files, directories and links of a judge's case; what is written afterwards is compared, not these."""
    for name in case.get("dirs") or []:
        world.mkdir(name)
    for name, target in (case.get("links") or {}).items():
        world.link(name, target)
    for name, content in case["files"].items():
        world.write(name, content)
    names = list(case.get("dirs") or []) + list(case.get("links") or {}) + list(case["files"])
    world.hidden += sorted({name.split("/")[0] for name in names})


def option(world, case, name, role=None):
    path = case["inputs"].get(role or name)
    return [] if path is None else ["--" + name.replace("_", "-"), world.at(path)]


def out(world, name="out.json"):
    return ["--out", world.at(name)]


def facts_gate(world, case):
    libc = option(world, case, "libc") if case["gate"] == "symbols" else []
    return [["facts", "--gate", case["gate"]] + [word for name in ("facts", "policy", "third_party") for word in option(world, case, name)] + libc + out(world)]


def modes(world, case):
    return [["facts", "--modes", world.at(case["inputs"]["release"] or "none"), world.at(case["inputs"]["san"] or "none")] + out(world)]


def structure(world, case):
    return [["structure", "--facts", world.at(case["inputs"]["structure"] or "none")] + option(world, case, "policy") + out(world)]


def buckfiles(world, case):
    third = case["inputs"]["third_party"]
    return [["buckfiles", "--root", world.at(case["inputs"]["view"]), "--allowed-labels", world.at(third + "/ALLOWED_LABELS"),
             "--allowed-test-labels", world.at(third + "/ALLOWED_TEST_LABELS")] + out(world)]


def fuzz(world, case):
    given = ["fuzz"] + [word for name in ("results", "policy", "facts", "applicability", "regressions") for word in option(world, case, name)]
    return [given + out(world), given + ["--product-root", "./product"] + out(world, "cell.json")]


def sim(world, case):
    given = ["sim"] + [word for name in ("results", "policy", "facts", "applicability", "spec", "salt", "regressions") for word in option(world, case, name)]
    return [given + out(world), given + ["--tier", "merge"] + out(world, "merge.json")]


def oracle(world, case):
    given = ["oracle"] + [word for name in ("results", "policy", "bundle", "normalise", "excluded") for word in option(world, case, name)]
    return [given + out(world)]


def tables(world, case):
    """`policy-check` and `guards` read the third-party lists of the gate they belong to."""
    world.installed = True
    given = [word for name in ("facts", "structure", "policy") for word in option(world, case, name)]
    return [["policy-check"] + given + out(world), ["policy-check", "--require-profiles", "--emit-profiles"] + given + out(world, "strict.json"),
            ["guards"] + given + out(world, "guards.json")]


def judged(command, case):
    def made(world):
        placed(world, case)
        return command(world, case)
    made.stand_in_only, made.case = True, case
    return made


# The README's differences: the recursion limit is the judges', and the warnings of Python's own parser are not printed.
DIFFERENT = {"appl-policy-arrays-495", "policy-nested-495", "policy-ram-budget-empty-tables-493", "policy-ram-budget-nested-494", "policy-ram-budget-strings-493",
             "policy-ram-budget-tables-329", "symbols-ram-budget-strings-493", "buckfiles-parse-number-keyword", "sim-spec-depth-as-494",
             "oracle-excluded-depth-as-494", "oracle-manifest-depth-as-494", "oracle-policy-depth-as-494", "oracle-table-depth-as-494", "oracle-walk-nested-989",
             "oracle-walk-nested-dropped", "oracle-walk-nested-kept"}
COMMANDS = {"semantic-suppressions": facts_gate, "symbols": facts_gate, "mode-divergence": modes, "structure": structure, "fuzz": fuzz, "sim": sim, "oracle": oracle, "buckfiles": buckfiles, "applicability": tables}


def of_the_judges():
    """{name: case} of every judge's case whose inputs a command can take."""
    found = {}
    for module in (facts, differential_modes, differential_structure, differential_buckfiles, differential_applicability, differential_fuzz, differential_sim, differential_oracle):
        for name, case in module.CASES.items():
            usable = case.get("manifest") is None and case.get("inputs_path") is None and case.get("root", "@CASE@") == "@CASE@"
            needed = [role for role in ("facts", "policy", "third_party", "view", "results") if role in (case.get("inputs") or {})]
            if name not in DIFFERENT and usable and case["gate"] in COMMANDS and all(case["inputs"][role] is not None for role in needed):
                found["judged-" + name] = judged(COMMANDS[case["gate"]], case)
    return found


# ------------------------------------------------------------------------------------------------- what the commands add

def alone(case):
    case.stand_in_only = True
    return case


def symbols_world(world, **changes):
    case = facts.symbols(**changes)
    placed(world, case)
    return case, {name: world.at(name) for name in ("facts", "policy/policy.toml", "libc.symbols", "third_party")}


@alone
def facts_options(world):
    case, paths = symbols_world(world)
    base = ["facts", "--facts", paths["facts"], "--policy", paths["policy/policy.toml"]]
    third = ["--third-party", paths["third_party"]]
    libc = ["--libc", paths["libc.symbols"]]
    world.installed = True
    for name in ("stale-1", "stale-2", "stale-3"):
        world.write(name, "old")
    return [base + ["--gate", "symbols"] + libc, base + ["--gate", "symbols"] + third, base + ["--gate", "symbols", "--libc", ""] + third, base + third,
            base + third + out(world, "stale-1"), ["facts", "--gate", "symbols"] + out(world, "stale-2"), base + ["--gate", "", "--gate", "symbols"],
            base + ["--gate", "symbols", "--gate", "semantic-suppressions"] + third, base + ["--gate", "symbols", "--third-party", ""] + libc,
            base + ["--modes", paths["facts"], paths["facts"]] + out(world, "stale-3"), ["facts", "--modes", "", ""], ["facts", "--modes", "a"],
            ["facts", "--modes", "a", "b", "--modes", "none", "none"], ["facts", "--modes=a", "b"], ["facts", "--facts", "", "--policy", "", "--modes", "x", "y"],
            base + ["--gate", "symbols"] + libc + third + ["--out", world.at("no/such/place")], base + ["--gate", "symbols"] + libc + third + ["--out", ""]]


def broken_order(broken):
    """Which broken input of `facts` is reported: the last of BROKEN that exists stays good."""
    @alone
    def case(world):
        _, paths = symbols_world(world)
        for name in broken:
            world.write({"policy": "policy/policy.toml", "libc": "libc.symbols", "third": "third_party/ALLOWED_LABELS", "facts": "facts/000.json"}[name], "?")
        return [["facts", "--gate", gate, "--facts", paths["facts"], "--policy", paths["policy/policy.toml"], "--third-party", paths["third_party"], "--libc", paths["libc.symbols"]]
                for gate in ("symbols", "semantic-suppressions")]
    return case


@alone
def outside_policy(world):
    """The policy is held to the third-party lists before the libc list is read."""
    _, paths = symbols_world(world, policy=facts.module_policy(("//core:core", 'third_party = ["gate//third_party/no:no"]\n')), libc=b"?")
    return [["facts", "--gate", gate, "--facts", paths["facts"], "--policy", paths["policy/policy.toml"], "--third-party", paths["third_party"], "--libc", paths["libc.symbols"]]
            for gate in ("symbols", "semantic-suppressions")]


@alone
def buckfiles_options(world):
    placed(world, differential_buckfiles.lib('name = "core", srcs = ["src/a.c"], headers = ["core.h"], deps = ["gate//third_party/zlib:zlib", "gate//third_party/cmocka:cmocka"]'))
    world.installed = True
    root = ["buckfiles", "--root", world.at("view")]
    labels = ["--allowed-labels", world.at("third_party/ALLOWED_LABELS")]
    tests = ["--allowed-test-labels", world.at("third_party/ALLOWED_TEST_LABELS")]
    world.link("link", "view")
    world.hidden.append("link")
    world.write("bad", "x")
    return [root, root + labels, root + tests, root + labels + ["--allowed-test-labels", world.at("third_party/ALLOWED_LABELS")], root + ["--allowed-labels", world.at("bad")],
            root + ["--allowed-labels", world.at("none"), "--allowed-test-labels", world.at("bad")], root + ["--allowed-labels", ""], ["buckfiles", "--root", world.at("link")],
            ["buckfiles", "--root", world.at("none")] + out(world), ["buckfiles", "--root", world.at("bad"), "--allowed-labels", world.at("none")], ["buckfiles", "--root", ""],
            ["buckfiles", "--root", "view/"], ["buckfiles", "--root", "./view/../view"]]


@alone
def fuzz_options(world):
    case = differential_fuzz.fuzz_case(results=differential_fuzz.frame("  #0 0x1 in f product/p/x.c:3 shop/y.c:4"))
    placed(world, case)
    given = fuzz(world, case)[0][:7]
    roots = ("", ".", "./", "./.", "product", "./product", "product/", "././product", "/product", "shop", "./shop", "./../x", "./product/")
    runs = [given + ["--product-root", root] for root in roots] + [given + ["--product-root", "./shop", "--product-cell", "shop"]]
    runs += [given + ["--product-cell", cell, "--product-root", root] for cell, root in (("", "."), ("", ""), (".", "./."), ("a/b", "a/b"), ("a/b", "."), ("é", "x"), ("gate", "gate"), ("'", '"'))]
    return runs + [given + ["--applicability", ""], given + ["--regressions", ""], given + ["--regressions", world.at("none")], given + ["--applicability", world.at("none")] + out(world),
                   given + ["--product-root", "x", "--applicability", world.at("none")], given[:5] + ["--facts", world.at("none"), "--product-root", "x"],
                   ["fuzz", "--results", world.at("none")] + given[3:] + ["--product-root", "x"], ["fuzz", "--results", world.at("none")] + given[3:] + ["--regressions", world.at("none")]]


@alone
def sim_options(world):
    case = differential_sim.sim_case(inputs={"salt": "salt"}, files={"salt": b"00ff\n"})
    placed(world, case)
    given = sim(world, case)[0][:7]
    salt = ["--salt", world.at("salt")]
    idents = (hashlib.sha256(bytes.fromhex("00ff")).hexdigest(), differential_sim.EMPTY, "", "x", "é'", "\udcff")
    runs = [given + more + ["--salt-id", ident] for ident in idents for more in ([], salt)]
    runs += [given + [name, value] for name in ("--applicability", "--spec", "--salt", "--regressions") for value in ("", world.at("none"), world.at("facts"))]
    broken = ["--policy", world.at("none"), "--applicability", world.at("none"), "--spec", world.at("none"), "--salt", world.at("none"), "--salt-id", "x", "--facts", world.at("none"), "--results", world.at("none"),
              "--regressions", world.at("none")]
    return runs + [given + broken[2 * first:] for first in range(8)] + [given + ["--tier", "bad"], given + ["--tier", ""], given + ["--tier", "bad", "--tier", "merge"]]


@alone
def oracle_options(world):
    case = differential_oracle.oracle_case(normalise=differential_oracle.row(field='"n"'), excluded="")
    placed(world, case)
    world.hidden += ["link", "linked"]
    world.link("linked", "bundle")
    world.link("link", "results")
    given = oracle(world, case)[0][:-2]
    results, policy = ["oracle", "--results", world.at("results")], ["--policy", world.at("policy.toml")]
    broken = [word for name in ("policy", "bundle", "normalise", "excluded", "results") for word in ("--" + name, world.at("none"))]
    return [results, results + policy, given, given + ["--results", world.at("none")], given + ["--results", world.at("link")], given + ["--results", world.at("policy.toml")],
            given + ["--bundle", world.at("linked")], results + ["--bundle", world.at("bundle")], ["oracle", "--results", world.at("none")], ["oracle", "--results", ""], ["oracle"],
            *(given + ["--" + name, ""] for name in ("policy", "bundle", "normalise", "excluded", "results", "out")), *(given + broken[2 * first:] for first in range(5)), given + ["x"],
            *(results + policy + ["--" + name, world.at(name + ".toml")] for name in ("normalise", "excluded"))]


@alone
def no_gate_lists(world):
    placed(world, differential_applicability.case())
    world.installed = True
    given = ["--facts", world.at("facts"), "--structure", world.at("structure"), "--policy", world.at("policy/policy.toml")]
    world.write("third_party/ALLOWED_LABELS", "?")
    return [["policy-check"] + given, ["guards"] + given, ["buckfiles", "--root", world.at("facts")]]


def structure_policy(*texts, structures=None, **more):
    @alone
    def case(world):
        placed(world, differential_structure.case(structures, **more))
        policies = [world.write("policies/%d.toml" % i, text) for i, text in enumerate(texts)]
        return [["structure", "--facts", world.at("structure"), "--policy", policy] + out(world, "%d.json" % i) for i, policy in enumerate(policies)]
    return case


CORE = '[module."//core:core"]\n'
POINTER = [data.structure(units=[data.unit(pointer_casts=[data.POINTER], functions=[data.function(pointer_casts=[data.POINTER])])])]
DEEP = [differential_structure.module("//core:core", deps=("//lib:lib", "gate//ctest:ctest", "//other:other"))]


def with_global(text, module=CORE):
    return "[global]\n" + text + "\n" + module


def nested(depth):
    return CORE + "x = " + "[" * depth + "]" * depth + "\n"


def guarded(label, sites, kind="c_library"):
    return facts.fact(label, kind, units=[facts.unit("a.c.o", guards=[{"file": file, "line": line, "function": "f"} for file, line in sites])])


def lined(label, sources, kind="c_library"):
    return data.structure(label, kind, units=[data.unit(name, files=[data.file_fact(name, lines=count)], functions=[]) for name, count in sorted(sources.items())], srcs=sorted(sources))


def guards(documents, structures, policy):
    @alone
    def case(world):
        placed(world, differential_applicability.case(documents, structures, policy=policy))
        return tables(world, {"inputs": differential_applicability.INPUTS})[-1:]
    return case


def budget(declared, sites, count):
    policy = '[module."//p:lib"]\n' + ("guards = %s\n" % declared if declared is not None else "")
    return guards([guarded("//p:lib", [("p/a.c", i + 1) for i in range(sites)])], [lined("//p:lib", {"p/a.c": count})], policy)


def profiles(policy, documents=None, structures=None):
    @alone
    def case(world):
        placed(world, differential_applicability.case(documents, structures, policy=policy))
        return tables(world, {"inputs": differential_applicability.INPUTS})[:2]
    return case


def suppressions(world, *extra, base=None, head=None, repo="repo"):
    return ["suppressions", "--repo", world.at(repo), "--base", base or world.first, "--head", head or world.head] + list(extra)


def signed(world):
    return ["--approvals", world.at("approvals"), "--allowed-signers", world.at("allowed_signers"), "--human-signers", world.at("human_signers")]


def changed(before, after, *runs):
    """A change from the files BEFORE to the files AFTER, and `suppressions` with each list of options in RUNS."""
    def case(world):
        approvals.start(world)
        world.git("checkout", "-q", "main")
        for files in (before, after):
            for name, content in files.items():
                world.write("repo/" + name, content)
            world.first, world.head = world.head, world.commit("change")
        world.hidden.append("repo")
        return [suppressions(world, *(run(world) if callable(run) else run)) for run in runs or ([],)]
    return alone(case)


def approved(*scopes, **options):
    def made(world):
        for scope in scopes:
            approvals.put(world, approvals.canonical(approvals.approval(world, scope=scope, **options)))
        return signed(world)
    return made


def forged(world):
    approvals.put(world, approvals.canonical(approvals.approval(world, scope="a.c:1-nolint")), sign_with="stranger")
    return signed(world) + out(world)


def every_line(wanted):
    return b"".join(line + b"\n" for line in wanted)


@alone
def suppressions_errors(world):
    approvals.start(world)
    world.hidden.append("repo")
    world.write("stale.json", "old")
    runs = [suppressions(world, *out(world, "stale.json"), base="nope"), suppressions(world, head="nope"), suppressions(world, repo="none"), suppressions(world, head=world.side),
            suppressions(world, "--approvals", world.at("none")), suppressions(world, "--approvals", world.at("approvals"), "--allowed-signers", world.at("none"))]
    return runs + baselines.usage(["suppressions"], ["suppressions", "--repo", "r", "--base", "b", "--head", "h", "x"])(world)


@alone
def became_a_link(world):
    approvals.start(world)
    gitfacts.remove(world, "a.txt")
    world.link("repo/a.txt", "// NOLINT")
    head = world.commit("link")
    world.hidden.append("repo")
    return [suppressions(world, *out(world), head=head)]


SUPPRESSIONS = {
    "suppressions-errors": suppressions_errors,
    "suppressions-link": became_a_link,
    "suppressions-red": changed({"a.c": "x\n"}, {"a.c": every_line(lines.RED), "doc.md": every_line(lines.RED), "one_fuzz.c": every_line(lines.RED)}, [], lambda world: out(world)),
    "suppressions-green": changed({"a.c": "x\n"}, {"a.c": every_line(lines.GREEN)}),
    "suppressions-latin": changed({}, {"a.c": every_line(lines.LATIN)}),
    "suppressions-tokens": changed({}, {"a.c": every_line(lines.TOKEN_LINES)}),
    "suppressions-marked": changed({}, {"a.c": lines.HEAD, "b.c": lines.HEAD.replace(lines.MARKED, b"OTHER")}),
    "suppressions-marker-before": changed({"a.c": lines.HEAD[:33]}, {"a.c": lines.HEAD}),
    "suppressions-only-old-lines": changed({"a.c": "// NOLINT\nx\n"}, {"a.c": "// NOLINT\ny\n"}),
    "suppressions-artifacts": changed({"old.so": b"\x7fELF"}, {"lib.a": b"!<arch>", "x.o": b"", "old.so": b"\x7fELF2", "lib.abc": b"", "\udcff.so": b""}),
    "suppressions-odd-names": changed({}, {"caf\udce9 \n.c": "// NOLINT\n", "é/\t.c": "// NOLINT\n"}),
    "suppressions-approved": changed({}, {"a.c": "// NOLINT\nint w; // NOLINT\n"}, approved("a.c:1-nolint"), approved("a.c:2-nolint"), approved("b.c:2-nolint")),
    "suppressions-approved-other": changed({}, {"a.c": "// NOLINT\n"}, approved("a.c:1-nolint", kind="ratchet"), approved("a.c:1-nolint", repo_sha="a" * 40)),
    "suppressions-forged": changed({}, {"a.c": "x\n"}, forged),
    "suppressions-lookalike": changed({}, {"approvals/" + "0" * 64 + ".json": approvals.canonical({"kind": "suppression", "reason": "r", "repo_sha": "a" * 40, "scope": "s"}),
                                           "x.json.sig": "-----BEGIN SSH SIGNATURE-----\n"}),
}

CASES = {
    "check-usage": baselines.usage(["facts", "--gate", "tests"], ["facts", "x"], ["buckfiles"], ["structure", "--facts", "f"], ["guards"],
                                   ["policy-check", "--facts", "f"], ["policy-check", "--emit-profiles=1"], ["facts"], ["facts", "--out", "kept"], ["fuzz"], ["fuzz", "--results", "r", "x"], ["sim"], ["sim", "--results", "r", "--tier", "x"]),
    "check-facts-options": facts_options,
    "check-facts-order-1": broken_order(("policy", "libc", "third", "facts")),
    "check-facts-order-2": broken_order(("policy", "libc", "third")),
    "check-facts-order-3": broken_order(("libc", "third")),
    "check-facts-order-4": broken_order(("libc",)),
    "check-facts-outside-policy": outside_policy,
    "check-buckfiles-options": buckfiles_options,
    "check-no-gate-lists": no_gate_lists,
    "check-fuzz-options": fuzz_options,
    "check-sim-options": sim_options,
    "check-oracle-options": oracle_options,
    "check-structure-cast-module": structure_policy(CORE, with_global('cast_module = "//core:core"'), with_global('cast_module = "//no:no"'), with_global('cast_module = ""'),
                                                    with_global("cast_module = 1"), with_global("cast_module = []"), with_global("cast_module = {a = 1}"), structures=POINTER),
    "check-structure-trusted": structure_policy(CORE, with_global('trusted = ["//lib:lib"]'), with_global('trusted = ["//lib:lib", "//other:other", "//lib:lib"]'),
                                                with_global('trusted = ["//gone:gone"]', CORE + '[module."//gone:gone"]\n[module."//more:more"]\n'), with_global("trusted = 1"),
                                                with_global("trusted = [1]"), with_global('trusted = "//lib:lib"'), structures=DEEP),
    "check-structure-unions": structure_policy(with_global('allow_unions = ["//core:core"]'), with_global('allow_unions = ["//no:no"]'), with_global("allow_unions = [1]"), with_global("allow_unions = 1")),
    "check-structure-policy": structure_policy("", "module = 1\n", "module = [1]\n", "[module]\nx = 1\n", '[module."//core:core"]\n[module.bad]\n', "global = 1\n" + CORE, 'global = "x"\n', "[global",
                                               b"\xff", "[[global]]\n" + CORE, '[module]\n"//core:core" = 1\n', with_global("trusted = 1\ncast_module = 1\nallow_unions = 1")),
    "check-structure-policy-depth": structure_policy(*(nested(depth) for depth in (100, 300, 400, 1000))),
    "check-guards-none": budget(None, 2, 10),
    "check-guards-within": budget(2, 3, 120),
    "check-guards-over-sites": budget(3, 2, 400),
    "check-guards-over-cap": budget(4, 6, 159),
    "check-guards-at-cap": budget(4, 6, 160),
    "check-guards-over-both": budget(5, 1, 40),
    "check-guards-huge": budget(10 ** 30, 1, 40),
    "check-guards-negative": budget(-1, 1, 40),
    "check-guards-text": budget('"1"', 1, 40),
    "check-guards-true": budget("true", 1, 40),
    "check-guards-float": budget("1.0", 1, 40),
    "check-guards-header": guards([guarded("//p:lib", [("p/a.h", 3)])], [lined("//p:lib", {"p/a.c": 400})], '[module."//p:lib"]\nguards = 1\n'),
    "check-guards-gone": guards([guarded("//p:other", [])], [lined("//p:other", {"p/o.c": 40})], '[module."//p:gone"]\nguards = 1\n[module."//p:bare"]\n'),
    "check-guards-no-structure": guards([guarded("//p:lib", [("p/a.c", 1)])], [lined("//p:x", {"p/x.c": 40})], '[module."//p:lib"]\n'),
    "check-guards-kinds": guards([guarded("//p:bin", [("p/b.c", 1)], "c_binary"), guarded("//p:t", [("p/t.c", 1)], "c_test"), guarded("//p:s", [("p/s.c", 1)], "c_sim")],
                                 [lined("//p:bin", {"p/b.c": 80}, "c_binary"), lined("//p:t", {"p/t.c": 80}, "c_test")], '[module."//p:bin"]\nguards = 1\n'),
    "check-guards-test-in-policy": guards([guarded("//p:t", [], "c_test"), guarded("//p:a", [], "c_fuzz")], [lined("//p:x", {"p/x.c": 1})], '[module."//p:t"]\n[module."//p:a"]\n'),
    "check-guards-two-units": guards([facts.fact("//p:lib", units=[facts.unit(name, guards=[{"file": "p/a.c", "line": line, "function": function} for line, function in ((1, "f"), (last, "g"))])
                                                                   for name, last in (("a.c.o", 2), ("b.c.o", 3))])],
                                     [data.structure("//p:lib", units=[data.unit(name, files=[data.file_fact("p/a.c", lines=count), data.file_fact("p/b.c", lines=7)], functions=[])
                                                                       for name, count in (("p/a.c", 80), ("p/b.c", 90))], srcs=["p/a.c", "p/b.c"])], '[module."//p:lib"]\nguards = 3\n'),
    "check-guards-third-party": guards([facts.LVGL, facts.fact("gate//third_party/x:x", "c_third_party"), facts.fact("gate//rt:require")], [lined("//p:x", {"p/x.c": 1})],
                                       '[module."gate//third_party/lvgl:lvgl"]\nguards = 1\n[module."gate//rt:require"]\n'),
    "check-guards-order": guards([guarded("//p:a", [])], [lined("//p:a", {"p/a.c": 1})], '[module."//p:z"]\nguards = -1\n[module."//p:b"]\nguards = -2\n[module.bad]\n'),
    "check-profiles": profiles('[module."//core:core"]\nprofile = "pure"\n[module."//gone:gone"]\nlevel = "L2"\n[module."//core:core_test"]\nprofile = 5\n'),
    "check-profiles-unknown": profiles('[module."//core:core"]\nprofile = ["nope", "pure", "adapter"]\n'),
    "check-profiles-empty": profiles('[module."//core:core"]\nprofile = []\n'),
    "check-profiles-odd": profiles('[module."//core:core"]\nprofile = [1]\n'),
    "check-profiles-twice": profiles('[module."//core:core"]\nprofile = ["pure", "pure"]\n'),
    "check-profiles-labels": profiles('[module."z"]\n[module."//core:core"]\n[module."a"]\n'),
    "check-profiles-floors": profiles('[module."//core:core"]\nprofile = ["pure"]\n[module."//app:app"]\n',
                                      [facts.fact(units=[facts.unit(undefined=["read", "pthread_create", "lv_x"])]), facts.fact("//app:app", "c_binary", units=[])]),
    **SUPPRESSIONS,
    **command_judged.kept("checks", of_the_judges()),
}
