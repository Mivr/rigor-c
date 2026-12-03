#!/usr/bin/env python3
"""What the driver asks Buck2 to judge in its second and third command, and over which witness, in a small product with a stand-in for Buck2.

  python3 -I tests/grade_choices.py run --rigor BIN

A case is what differs from a product with one module that passes every gate, and the plans that the driver must write. They follow graph_engine.py,
graph_later.py and grade_witness.py of c-rigor-gate at 64b6e93. The canaries that take the same choices are in docs/driver.md."""
import argparse
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from grade_faults import PRODUCT, WITNESS, World   # noqa: E402

CORE, LIB = "//core:core", "//lib:lib"
MODULE = '\n[module."//%s:%s"]\nimpl = ["%s/*.c"]\nallow = []\nexports = []\n'
SIM = '\n[sim]\nrequired = %s\ntarget = "//simw:sim"\nprofiles = %s\n[sim.soak_days]\nmerge = 0\nnightly = %d\n'
COST = '\n[module."//core:core".perf.add]\nclass = "O(n)"\nsizes = [200, 800]\nseed = 1\n[module."//core:core".perf.add.srcs]\n"add.c" = "int x;"\n'
FUZZ, SIMULATION, ORACLE, PERF, MUTANTS, TESTS, MUTANTS_AGAIN = GATES = ["fuzz", "sim", "oracle", "perf", "mutants", "witness-tests", "mutants-witness"]
BUILT, WITNESSES = GATES[:5], GATES[5:]
HEAD, OTHER_FILE, LIB_FILE = "int core = 1;\n", "int core = 2;\n", "int lib;\n"


def scope(judged=(), same=(), equals_head=False, head=True, layout=False):
    return {"equals_head": equals_head, "head": head, "judged": list(judged), "layout": layout, "same": list(same)}


NOTHING, EQUAL = scope(), scope([CORE], [CORE], True)
CASES = {
    "no witness": ({}, {"later": (GATES, NOTHING)}),
    "a program did not build": ({"twist": "fails:build"}, {"later": ([PERF] + WITNESSES, scope(head=False))}),
    "a test fails in one mode": ({"twist": "fails:tests-san"}, {"later": ([PERF] + WITNESSES, scope(head=False))}),
    "an odd build file": ({"twist": "fails:buckfiles"}, {"later": ([PERF], scope(head=False))}),
    "a link in the product": ({"link": "core/link"}, {}),
    "a target that does not load": ({"twist": "broken-target fails:build"}, {"later": ([PERF], scope(head=False))}),
    "no table of the pure modules": ({"twist": "not-judged:applicability"}, {"later": ([SIMULATION, ORACLE, PERF, MUTANTS] + WITNESSES, NOTHING)}),
    "no table, and the simulation needs it": ({"twist": "not-judged:applicability", "policy": SIM % ("true", '["x"]', 0)},
                                              {"later": ([ORACLE, PERF, MUTANTS] + WITNESSES, NOTHING)}),
    "a soak of the simulation": ({"policy": SIM % ("true", "[]", 1)}, {"later": (GATES, {**NOTHING, "soak": "//simw:sim"})}),
    "a soak that this tier does not want": ({"policy": SIM % ("true", "[]", 1), "words": ["--tier", "merge"]}, {"later": (GATES, NOTHING)}),
    "a cost to measure": ({"policy": COST}, {"later": (GATES, NOTHING)}),
    "a cost to measure, and a test fails": ({"policy": COST, "twist": "fails:tests-release"}, {"later": (WITNESSES, scope(head=False))}),
    "only one gate": ({"words": ["--only", "sim"]}, {"later": ([SIMULATION], NOTHING)}),
    "only the mutants of the witness": ({"words": ["--only", "mutants-witness"]}, {"later": ([MUTANTS], NOTHING)}),
    "the witness is the head": ({"twist": "mutants-summary", "witness": HEAD}, {"later": (GATES, EQUAL)}),
    "the witness is the head, and its mutants say nothing of the module": (
        {"witness": HEAD}, {"later": (GATES, EQUAL), "witness": ([MUTANTS_AGAIN], scope([CORE], [CORE], True, layout=True))}),
    "the witness is the head, and its mutants were not judged": (
        {"twist": "not-judged:mutants", "witness": HEAD}, {"later": (GATES, EQUAL), "witness": ([MUTANTS_AGAIN], scope([CORE], [CORE], True, False, True))}),
    "the witness is the head, and only one mode built clean": (
        {"twist": "mutants-summary one-mode-built", "witness": HEAD},
        {"later": (BUILT, scope([CORE], [CORE])), "witness": (WITNESSES, scope([CORE], [CORE], layout=True))}),
    "the witness is another": ({"twist": "mutants-summary", "witness": OTHER_FILE},
                               {"later": (BUILT, scope([CORE])), "witness": (WITNESSES, scope([CORE], layout=True))}),
    "the witness is another, and a test of the head fails": (
        {"twist": "fails:tests-san", "witness": OTHER_FILE},
        {"later": ([PERF], scope([CORE], head=False)), "witness": (WITNESSES, scope([CORE], head=False, layout=True))}),
    "the witness is the head for one of two modules": (
        {"twist": "mutants-summary two-modules", "witness": OTHER_FILE, "lib": True},
        {"later": (BUILT, scope([CORE, LIB], [LIB])), "witness": (WITNESSES, scope([CORE, LIB], [LIB], layout=True))}),
}

# what the verdict says did not run, of the gates that Buck2 was asked to judge first
FIRST = ["semantic-suppressions", "symbols", "layering", "decoupling", "build", "structure", "mode-divergence", "applicability"]
KINDS = {"decoupling.toml": ""}
NOT_RUN = {
    "nothing fails": ({"files": KINDS}, []),
    "an odd build file": ({"twist": "fails:buckfiles", "files": KINDS}, ["decoupling"]),
    "an odd build file, and no kinds of modules": ({"twist": "fails:buckfiles"}, []),
    "a program did not build": ({"twist": "fails:build", "files": KINDS}, ["structure", "mode-divergence", "applicability"]),
}


def graded(root, rigor, given):
    world = World(root, rigor, "with-module " + given.get("twist", ""))
    names = ["core", "lib"] if given.get("lib") else ["core"]
    words = list(given.get("words", []))
    world.write("given/policy.toml", PRODUCT["policy.toml"] + "".join(MODULE % (name, name, name) for name in names) + given.get("policy", ""))
    world.write_tree("given", given.get("files", {}))
    if "lib" in names:
        world.write("given/product.toml", PRODUCT["product.toml"].replace('"core/**"', '"core/**", "lib/**"'))
        world.write("repo/lib/lib.c", LIB_FILE)
    if "link" in given:
        os.symlink("core.c", world.at("repo/" + given["link"]))
    if "lib" in names or "link" in given:
        world.head = world.commit("repo")
    if "witness" in given:
        world.write("given/TASK.toml", PRODUCT["TASK.toml"].replace('"core/**"', '"core/**", "lib/**"') + 'role = "audit"\n')
        world.write_tree("given/witness", {**WITNESS, "files/core/core.c": given["witness"]})
        words += ["--witness", world.at("given/witness")]
    if "witness" in given and "lib" in names:
        world.write("given/witness/witness.toml", WITNESS["witness.toml"] + '\n[module."//lib:lib"]\norigin = "t"\nwritten_against = "%s"\n' % ("0" * 40))
        world.write("given/witness/files/lib/lib.c", LIB_FILE)
    return world, world.grade(*words)


def plans(world):
    found = {}
    for stage, tree in (("later", "tree"), ("witness", "tree-witness")):
        path = world.at("work/%s/plan-%s.json" % (tree, stage))
        if os.path.exists(path):
            with open(path, encoding="utf-8") as file:
                plan = json.load(file)
            soak = {} if plan["soak"] is None else {"soak": plan["soak"]}
            found[stage] = plan["gates"], {**plan["witness"], "layout": plan["witness"]["layout"] is not None, **soak}
    return found


def not_run(world):
    with open(world.at("verdict.json"), encoding="utf-8") as file:
        gates = json.load(file)["core"]["gates"]
    return [gate["id"] for gate in gates if gate["id"] in FIRST and gate["status"] == "NOT_RUN"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["run"])
    parser.add_argument("--rigor", required=True)
    args = parser.parse_args()
    failed = 0
    for name, (given, wanted) in CASES.items():
        with tempfile.TemporaryDirectory(prefix="choices-") as root:
            world, (code, output) = graded(root, os.path.abspath(args.rigor), given)
            got = plans(world)
        if got != wanted:
            failed += 1
            print("%s: exit %d\n  want %s\n  got  %s\n%s" % (name, code, wanted, got, output[-1500:]))
    for name, (given, wanted) in NOT_RUN.items():
        with tempfile.TemporaryDirectory(prefix="choices-") as root:
            world, (code, output) = graded(root, os.path.abspath(args.rigor), given)
            got = not_run(world)
        if got != wanted:
            failed += 1
            print("%s: exit %d\n  not run: want %s, got %s\n%s" % (name, code, wanted, got, output[-1500:]))
    print("grade choices: %d cases, %d failed" % (len(CASES) + len(NOT_RUN), failed))
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
