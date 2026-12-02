#!/usr/bin/env python3
"""Write src/entropy_floors.c: the entropy floors of `patterns.entropy_floor` for the short tokens, read off the gate.

    python3 -I tools/entropy_floors.py GATE_DIR src

The floor of a token shorter than `FIXED_FLOOR_FROM` is computed exactly from the distribution of character counts
(`patterns.exact_entropy_floor`, with CPython's own `math.lgamma`); rigor-c keeps the values, as exact hexadecimal
doubles, for every length from `RANDOM_MIN_LENGTH` up, and uses the fixed floor from `FIXED_FLOOR_FROM` on.
"""

import os
import sys


def table(name, patterns, symbols):
    lengths = range(patterns.RANDOM_MIN_LENGTH, patterns.FIXED_FLOOR_FROM[symbols])
    values = [patterns.entropy_floor(length, symbols).hex() for length in lengths]
    rows = ["    %s," % value for value in values]
    return ["static const double %s[] = {" % name] + rows + ["};", ""]


def main(argv):
    if len(argv) != 2:
        sys.exit("usage: entropy_floors.py GATE_DIR SRC_DIRECTORY")
    sys.path.insert(0, argv[0])
    from rigor_lib import patterns
    lines = ['#include "entropy.h"', ""]
    lines += table("hex_floors", patterns, 16) + table("base62_floors", patterns, 62)
    lines += ["double entropy_floor(size_t length, bool hex)", "{",
              "    size_t first = %d;" % patterns.RANDOM_MIN_LENGTH,
              "    size_t fixed = hex ? %d : %d;" % (patterns.FIXED_FLOOR_FROM[16], patterns.FIXED_FLOOR_FROM[62]),
              "    if (length >= fixed || length < first) {",
              "        return hex ? %s : %s;" % (float(patterns.RANDOM_MIN_ENTROPY_HEX).hex(), float(patterns.RANDOM_MIN_ENTROPY).hex()),
              "    }",
              "    return hex ? hex_floors[length - first] : base62_floors[length - first];",
              "}"]
    with open(os.path.join(argv[1], "entropy_floors.c"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
