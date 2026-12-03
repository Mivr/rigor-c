#!/usr/bin/env python3
"""Cases written by hand, recorded from the Python gate into tests/scan/data/written-TOOL.json.xz, which `case_form.py scans` makes into
tests/cases/scan/written-TOOL.cases.

    python3 -I tests/scan/written.py record --gate CHECKOUT [TOOL ...]

They are what the unit tests and the captured actions do not reach: two wrong things at once, and names that are charged in
an unusual way. tests/replay runs them like the others.
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import sandbox  # noqa: E402
import store  # noqa: E402

OUT = "buck-out/v2/gen/root/0123456789abcdef/p/__facts__/"
CELLS = ["--gate-cell", "gate", "--product-cell", "root"]

SYMBOLS = [{"argv": ["./nm"] + options + ["a.o"], "code": 0, "stdout": b"", "stderr": b"", "writes": {}, "overlay": None}
           for options in (["--defined-only", "--format=sysv"], ["-g", "--defined-only", "--format=sysv"],
                           ["-g", "--format=posix"])]
WORDS = {   # what argparse takes as a value: anything for an option of two values, no option-like word for one
    "unit-like-an-option": ["--unit", "-a.c.o", "-a.i"],
    "unit-named-as-an-option": ["--unit", "--label", "a.i"],
    "unit-named-help": ["--unit", "-h", "a.i"],
    "unit-before-separator": ["--unit", "a.c.o", "--", "a.i"],
    "unit-cut-short": ["--unit", "a.c.o"],
    "unit-attached": ["--unit=a.c.o", "a.i"],
    "marker-like-an-option": ["--vendor-marker", "-a"],
    "marker-of-two-words": ["--vendor-marker", "-a b"],
    "marker-negative-number": ["--vendor-marker", "-1.5", "--vendor-marker", "-.5", "--vendor-marker", "-12"],
    "marker-arabic-number": ["--vendor-marker", "-\u0663", "--vendor-marker", "-1.\u0663"],
    "separator-last": ["--"],
    "separator-and-words": ["--", "--unit", "--", "a"],
    "marker-no-number": ["--vendor-marker", "-1."],
    "marker-help-of-two-words": ["--system-root", "-h b", "--unit", "a.c.o"],
    "marker-attached": ["--vendor-marker=--unit", "--unit", "a.c.o", "a.i"],
    "marker-empty": ["--vendor-marker", "", "--unit", "a.c.o", "a.i"],
}


def case(tool, name, argv, files, programs=()):
    return {"tool": tool, "name": name, "argv": argv, "files": files, "executables": [], "programs": list(programs),
            "directories": [OUT.rstrip("/")]}


def facts_modes():
    """The order of two errors: the text of a unit is read before the product root is looked at."""
    text = b'# 1 "p/a.c"\nint f(void) { return g(); }\n'
    units = {"read": ["--unit", "a.c.o", "a.i"], "missing": ["--unit", "a.c.o", "gone.i"],
             "second-missing": ["--unit", "b.c.o", "gone.i", "--unit", "a.c.o", "a.i"], "none": []}
    for unit, named in units.items():
        for root in (".", "elsewhere"):
            argv = ["scan", "--label", "//p:p", "--cscan", "{CSCAN}"] + CELLS + ["--product-root", root, "--out", OUT + "calls.json"]
            yield case("facts_modes", "unit-%s-root-%s" % (unit, root), argv + named, {"a.i": text})
    argv = ["scan", "--label", "//p:p", "--cscan", "{CSCAN}"] + CELLS + ["--product-root", ".", "--out", OUT + "calls.json"]
    for name, more in WORDS.items():
        yield case("facts_modes", "words-" + name, argv + more, {"a.i": text, "-a.i": text})


SYSTEM = '# 1 "sys/a.h" 1 3\n%s\n# 2 "p/a.c" 2\n'
GATE = '# 1 "buck-out/v2/gen/gate/0123456789abcdef/rt/__rt__/buck-headers/rt.h" 1\n%s\n# 3 "p/a.c" 2\n'
SELF = ("static int __builtin_a(void) { return helper(); }\nstatic int helper(void) { return __builtin_a(); }\n"
        "static int __builtin_b(void) { return __builtin_b(); }\nstatic int __builtin_c(void) { return 1; }\n")


def chain(count, step):
    """`count` functions of which each calls the next; `step` -1 writes them last first."""
    bodies = ["static int link%d(void) { return %s(); }" % (i, "link%d" % (i + 1) if i + 1 < count else "__builtin_end")
              for i in range(count)]
    return "\n".join(bodies[::step])


def cscan():
    """What the product is charged with for toolchain code that it or the gate's text reaches."""
    texts = {
        "self-from-gate": SYSTEM % SELF + GATE % "int g(void) { return __builtin_a() + __builtin_b() + __builtin_c(); }",
        "self-from-product": SYSTEM % SELF + "int g(void) { return __builtin_a() + __builtin_b() + __builtin_c() + helper(); }",
        "ring": SYSTEM % "static int r0(void) { return r1(); }\nstatic int r1(void) { return r2() + __builtin_one(); }\n"
                         "static int r2(void) { return r0() + __builtin_two(); }" + "int g(void) { return r0() + r2(); }",
        "table": SYSTEM % "static int f(void) { return __builtin_f(); }\nstatic int (*const t[])(void) = {f};"
                 + "int g(void) { return t[0](); }",
        "chain": SYSTEM % chain(200, 1) + "int g(void) { return link0() + link150(); }",
        "chain-last-first": SYSTEM % chain(200, -1) + "int g(void) { return link0() + link150(); }",
    }
    for name, text in sorted(texts.items()):
        argv = ["--label", "//p:p", "--kind", "c_library", "--nm", "./nm"] + CELLS + [
            "--product-root", ".", "--system-root", "sys", "--out", OUT + "facts.json", "--unit", "a.c.o", "a.i", "a.o"]
        yield case("cscan", name, argv, {"a.i": ('# 1 "p/a.c"\n' + text + "\n").encode(), "a.o": b""}, SYMBOLS)


def facts_inert():
    """The file the second run names first, also when it is called like the `None` of a run that names none."""
    for unit in ("None", "p/a.c"):
        first = '# 1 "%s"\n#define sinf mine\n# 1 "sys/a.h" 1 3\nint mine(int);\n# 3 "%s" 2\n' % (unit, unit)
        for name, second in {"same": '# 1 "%s"\n' % unit, "none": "int x;\n", "empty": "", "other": '\n# 1 "p/b.c"\n',
                             "called-none": '# 1 "None"\n', "no-name": '# 1 ""\n'}.items():
            answer = {"argv": ["./cc", "-c", unit, "-E", "-ivfsoverlay", sandbox.SCRATCH_MARK, "-o", OUT + "a.i"], "code": 0,
                      "stdout": b"", "stderr": b"", "writes": {OUT + "a.i": second.encode()}, "overlay": sandbox.ANY_OVERLAY}
            argv = ["--cscan", "{CSCAN}", "--product-cell", "root", "--product-root", ".", "--system-root", "sys",
                    "--preprocessed", "a.i", "--out", OUT + "a.i", "--", "./cc", "-c", unit]
            yield case("facts_inert", "%s-then-%s" % (unit.replace("/", "-"), name), argv,
                       {"a.i": first.encode(), "sys/a.h": b"int sinf(int);\n"}, [answer])


def nested_tree(depth):
    """The syntax tree of one function whose body is `depth` blocks inside each other."""
    extent = {"begin": {"offset": 0, "line": 1, "col": 1, "tokLen": 1}, "end": {"offset": 28, "line": 4, "col": 1, "tokLen": 1}}
    place = {"file": "p/a.c", "line": 1, "offset": 4, "col": 5, "tokLen": 1}
    block = '{"kind":"CompoundStmt","range":%s,"inner":[' % json.dumps(extent)
    return ('{"kind":"TranslationUnitDecl","inner":[{"id":"0x1","kind":"FunctionDecl","name":"f","loc":%s,"range":%s,'
            '"type":{"qualType":"int (void)"},"inner":[%s]}]}' % (json.dumps(place), json.dumps(extent),
                                                                 block * depth + "]}" * depth)).encode()


def structure_scan():
    """The word that names the mode, and trees as deep as the JSON reader of CPython takes them and one block deeper."""
    cells = ["--product-cell", "root", "--product-root", ".", "--cscan", "{CSCAN}", "--label", "//p:p", "--out", OUT + "u.json"]
    for name, words in {"none": [], "unknown": ["module"], "quoted": ["it's"], "number": ["-1"], "late": ["--x", "units"],
                        "spaced": ["-a b"], "option-only": ["--x"]}.items():
        yield case("structure_scan", "mode-" + name, words, {})
    for depth in (3, 4996, 4997):
        yield case("structure_scan", "blocks-%d" % depth, ["unit", "--src", "p/a.c", "--ast", "ast.json", "--include-list", "list"] + cells,
                   {"p/a.c": b"int f(void)\n{\n    return 1;\n}\n", "ast.json": nested_tree(depth), "list": b""})


WRITTEN = {"cscan": cscan, "facts_inert": facts_inert, "facts_modes": facts_modes, "structure_scan": structure_scan}


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("record",))
    parser.add_argument("--gate", required=True)
    parser.add_argument("tools", nargs="*")
    options = parser.parse_args(argv)
    for tool in options.tools or sorted(WRITTEN):
        cases = [sandbox.record(item, options.gate) for item in WRITTEN[tool]()]
        store.write(os.path.join(HERE, "data", "written-%s.json.xz" % tool), cases)
        print("%s: %d cases, exits %s" % (tool, len(cases), sorted({item["exit"] for item in cases})))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
