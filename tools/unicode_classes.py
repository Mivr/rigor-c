#!/usr/bin/env python3
"""Write scan/unicode_classes.c: the character classes of Python's `str` beyond ASCII that the fact scanners read.

    python3 -I tools/unicode_classes.py > scan/unicode_classes.c

Run it with the CPython of the gate (3.12, Unicode 15.0.0): isalnum() (`\\w` without `_`), isalpha(), islower(), isupper() or
istitle(), and the decimal digits int() reads.
"""

import sys

PER_LINE = 5

HEAD = """#include "unicode_classes.h"

#include <stddef.h>

struct code_point_run {
    unsigned long first;
    unsigned long last;
    unsigned long step;
};

"""

TAIL = """static const struct code_point_run *find_run(const struct code_point_run *runs, size_t count, unsigned long code_point)
{
    size_t low = 0;
    size_t high = count;
    while (low < high) {
        size_t middle = low + (high - low) / 2;
        if (code_point < runs[middle].first) {
            high = middle;
        } else if (code_point > runs[middle].last) {
            low = middle + 1;
        } else {
            return (code_point - runs[middle].first) % runs[middle].step == 0 ? &runs[middle] : NULL;
        }
    }
    return NULL;
}

bool unicode_is_alphanumeric(unsigned long code_point)
{
    if (code_point < 0x80) {
        unsigned long lower = code_point | 0x20;
        return (code_point >= '0' && code_point <= '9') || (lower >= 'a' && lower <= 'z');
    }
    return find_run(alphanumeric_runs, sizeof alphanumeric_runs / sizeof alphanumeric_runs[0], code_point) != NULL;
}

bool unicode_is_alphabetic(unsigned long code_point)
{
    bool number = find_run(number_runs, sizeof number_runs / sizeof number_runs[0], code_point) != NULL;
    return unicode_is_alphanumeric(code_point) && !number;
}

bool unicode_is_lowercase(unsigned long code_point)
{
    return find_run(lowercase_runs, sizeof lowercase_runs / sizeof lowercase_runs[0], code_point) != NULL;
}

bool unicode_is_uppercase(unsigned long code_point)
{
    return find_run(uppercase_runs, sizeof uppercase_runs / sizeof uppercase_runs[0], code_point) != NULL;
}

int unicode_decimal_digit(unsigned long code_point)
{
    const struct code_point_run *run = find_run(decimal_runs, sizeof decimal_runs / sizeof decimal_runs[0], code_point);
    return run == NULL ? -1 : (int)((code_point - run->first) % 10);
}

bool unicode_is_space(unsigned long code_point)
{
    if (code_point > 0x20 && code_point < 0x80) {
        return false;
    }
    static const unsigned long others[] = {0x20, 0x85, 0xA0, 0x1680, 0x2028, 0x2029, 0x202F, 0x205F, 0x3000};
    for (size_t i = 0; i < sizeof others / sizeof others[0]; i++) {
        if (code_point == others[i]) {
            return true;
        }
    }
    bool control = (code_point >= 0x09 && code_point <= 0x0D) || (code_point >= 0x1C && code_point <= 0x1F);
    return control || (code_point >= 0x2000 && code_point <= 0x200A);
}
"""


def runs_of(members):
    """[first, last, step] rows in order: a run of consecutive members, or of every second one."""
    rows = []
    for code_point in members:
        if rows and code_point - rows[-1][1] == rows[-1][2]:
            rows[-1][1] = code_point
        elif rows and rows[-1][0] == rows[-1][1] and code_point - rows[-1][1] == 2:
            rows[-1][1:] = [code_point, 2]
        else:
            rows.append([code_point, code_point, 1])
    return rows


def decimal_rows():
    digits = [c for c in range(0x110000) if chr(c).isdecimal()]
    rows = [[c, c + 9, 1] for c in digits if int(chr(c)) == 0]
    assert sorted(c for first, last, _ in rows for c in range(first, last + 1)) == digits
    return rows


def main():
    if sys.version_info[:2] != (3, 12):
        sys.exit("unicode_classes.py: run it with CPython 3.12, the gate's Python")
    every = [chr(c) for c in range(0x110000)]
    assert [ord(c) for c in every if c.isspace()] == [0x9, 0xA, 0xB, 0xC, 0xD, 0x1C, 0x1D, 0x1E, 0x1F, 0x20, 0x85, 0xA0,
                                                      0x1680] + list(range(0x2000, 0x200B)) + [0x2028, 0x2029, 0x202F,
                                                                                               0x205F, 0x3000]
    tables = [("alphanumeric", runs_of(ord(c) for c in every if c.isalnum())),
              ("number", runs_of(ord(c) for c in every if c.isalnum() and not c.isalpha())),
              ("lowercase", runs_of(ord(c) for c in every if c.islower())),
              ("uppercase", runs_of(ord(c) for c in every if c.isupper() or c.istitle())),
              ("decimal", decimal_rows())]
    out = sys.stdout
    out.write(HEAD)
    for name, rows in tables:
        cells = ["{0x%X, 0x%X, %d}," % tuple(row) for row in rows]
        out.write("static const struct code_point_run %s_runs[] = {\n" % name)
        for index in range(0, len(cells), PER_LINE):
            out.write("    " + " ".join(cells[index:index + PER_LINE]) + "\n")
        out.write("};\n\n")
    out.write(TAIL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
