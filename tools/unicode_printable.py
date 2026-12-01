#!/usr/bin/env python3
"""Write src/unicode_printable.c: the code points beyond ASCII that Python's str.isprintable() refuses.

    python3 -I tools/unicode_printable.py > src/unicode_printable.c

Run it with the CPython of the gate (3.12, Unicode 15.0.0): `repr` of a string escapes exactly these code points, so
the error messages of rigor-c quote strings as the Python gate does.
"""

import sys

PER_LINE = 5


def unprintable_ranges():
    ranges, start = [], None
    for code_point in range(0x80, 0x110000):
        unprintable = not chr(code_point).isprintable()
        if unprintable and start is None:
            start = code_point
        if not unprintable and start is not None:
            ranges.append((start, code_point - 1))
            start = None
    if start is not None:
        ranges.append((start, 0x10FFFF))
    return ranges


def main():
    if sys.version_info[:2] != (3, 12):
        sys.exit("unicode_printable.py: run it with CPython 3.12, the gate's Python")
    ranges = unprintable_ranges()
    cells = ["{0x%X, 0x%X}," % pair for pair in ranges]
    out = sys.stdout
    out.write('#include "unicode_printable.h"\n\n#include <stddef.h>\n\n')
    out.write("struct code_point_range {\n    unsigned long first;\n    unsigned long last;\n};\n\n")
    out.write("static const struct code_point_range unprintable_ranges[] = {\n")
    for index in range(0, len(cells), PER_LINE):
        out.write("    " + " ".join(cells[index:index + PER_LINE]) + "\n")
    out.write("};\n\n")
    out.write("""bool unicode_is_printable(unsigned long code_point)
{
    size_t low = 0;
    size_t high = sizeof unprintable_ranges / sizeof unprintable_ranges[0];
    while (low < high) {
        size_t middle = low + (high - low) / 2;
        if (code_point < unprintable_ranges[middle].first) {
            high = middle;
        } else if (code_point > unprintable_ranges[middle].last) {
            low = middle + 1;
        } else {
            return false;
        }
    }
    return true;
}
""")
    return 0


if __name__ == "__main__":
    sys.exit(main())
