#!/usr/bin/env python3
"""Cases written by hand, recorded from the Python gate into tests/scan/data/written-TOOL.json.xz.

    python3 -I tests/scan/written.py record --gate CHECKOUT [TOOL ...]

They are what the unit tests and the captured actions do not reach: two wrong things at once, and names that are charged in
an unusual way. tests/scan/replay.py runs them like the others.
"""

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import sandbox  # noqa: E402
import store  # noqa: E402

OUT = "buck-out/v2/gen/root/0123456789abcdef/p/__facts__/"
CELLS = ["--gate-cell", "gate", "--product-cell", "root"]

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


WRITTEN = {"facts_modes": facts_modes}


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
