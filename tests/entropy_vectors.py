#!/usr/bin/env python3
"""Write tests/entropy_vectors.txt: the entropy floors of the gate's `patterns.entropy_floor`, for the table src/entropy_floors.c.

    python3 -I tests/entropy_vectors.py GATE_DIR > tests/entropy_vectors.txt

A line is the hex of `hex LENGTH` or `base62 LENGTH`, `OK` and the hex of the floor as canonical JSON. From `FIXED_FLOOR_FROM` on the floor is the
same for every length. Below it, it is computed from the distribution of the character counts (`patterns.exact_entropy_floor`).
"""

import sys


def main(argv):
    if len(argv) != 1:
        sys.exit("usage: entropy_vectors.py GATE_DIR")
    sys.path.insert(0, argv[0])
    from rigor_lib import jsonio, patterns
    for name, symbols in (("hex", 16), ("base62", 62)):
        for length in list(range(patterns.RANDOM_MIN_LENGTH, 80)) + [1000, 100000]:
            floor = jsonio.canonical_dumps(patterns.entropy_floor(length, symbols))
            print("%s OK %s" % (("%s %d" % (name, length)).encode().hex(), (floor if isinstance(floor, bytes) else floor.encode()).hex()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
