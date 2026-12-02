#!/usr/bin/env python3
"""Write src/unicode_table_*.c: the Unicode tables of src/unicode_normal.c, read off the running CPython.

    python3 -I tools/unicode_tables.py src

Run it with the CPython of the gate (3.12, Unicode 15.0.0). Everything comes from that Python: the one-level
decompositions of `unicodedata.decomposition` (canonical and compatibility, Hangul syllables excepted: those are
algorithmic), `unicodedata.combining`, the composition pairs (the two-code-point canonical decompositions whose
first code point is a starter and that NFC really recomposes, so the composition exclusions drop out), `str.casefold`
and `str.lower` of each code point, `str.isidentifier`, the classes of `re` (`str.isalnum`, `str.isdecimal`,
`str.isspace`), `str.isupper`, the digits that are not decimals (`str.isdigit`) and the two properties of the final sigma of `str.lower` (`sigma_flags`). Runs of code
points with the same value, or mapped with a constant shift, are stored as ranges. Each table sits in one file behind a getter; the searches are in src/unicode_lookup.c.
"""

import os
import sys
import unicodedata

WIDTH = 156
MAX_LINES = 500
LAST = 0x10FFFF
HANGUL_FIRST, HANGUL_LAST = 0xAC00, 0xD7A3

HEADER = '#include "unicode_table.h"\n\n#include <stddef.h>\n'
VIEWS = {"unicode_range": "unicode_ranges", "unicode_shift": "unicode_shifts", "unicode_expansion": "unicode_expansions",
         "unicode_pair": "unicode_pairs", "unsigned int": "unicode_values"}


def decompositions():
    found = {}
    for code_point in range(LAST + 1):
        parts = unicodedata.decomposition(chr(code_point)).split()
        if not parts:
            continue
        compatibility = parts[0].startswith("<")
        found[code_point] = (compatibility, [int(part, 16) for part in parts[compatibility:]])
    if any(HANGUL_FIRST <= code_point <= HANGUL_LAST for code_point in found):
        sys.exit("unicode_tables.py: this Python lists Hangul syllable decompositions")
    return found


def compositions(found):
    pairs = []
    for composite, (compatibility, parts) in sorted(found.items()):
        if compatibility or len(parts) != 2 or unicodedata.combining(chr(parts[0])) != 0:
            continue
        if unicodedata.normalize("NFC", chr(parts[0]) + chr(parts[1])) == chr(composite):
            pairs.append((parts[0], parts[1], composite))
    return sorted(pairs)


def constant_ranges(value_of):
    ranges = []
    for code_point in range(LAST + 1):
        value = value_of(code_point)
        if value and ranges and ranges[-1][1] == code_point - 1 and ranges[-1][2] == value:
            ranges[-1][1] = code_point
        elif value:
            ranges.append([code_point, code_point, value])
    return ranges


def shifts(mapping):
    """Runs [first, last, target of first, step]: first + k*step maps to target + k*step, code points between unmapped."""
    runs = []
    for code_point, target in sorted(mapping.items()):
        if runs:
            first, last, start, step = runs[-1]
            gap = code_point - last
            same_shift = target - code_point == start - first
            if same_shift and ((first == last and gap in (1, 2)) or gap == step):
                runs[-1] = [first, code_point, start, gap]
                continue
        runs.append([code_point, code_point, target, 1])
    return runs


def expansions(mapping, data):
    entries = []
    for code_point, parts in sorted(mapping.items()):
        entries.append((code_point, len(data), len(parts)))
        data.extend(parts)
    return entries


def identifier_flags(code_point):
    character = chr(code_point)
    return ((1 if character.isidentifier() else 0) | (2 if ("a" + character).isidentifier() else 0)
            | (4 if character.isalnum() else 0) | (8 if character.isdecimal() else 0) | (16 if character.isspace() else 0)
            | (32 if character.isupper() else 0) | sigma_flags(character)
            | (256 if character.isdigit() and not character.isdecimal() else 0))


def sigma_flags(character):
    """The two properties `str.lower` reads around a capital sigma (Final_Sigma): a case-ignorable character is skipped,
    and the first other one decides by being cased. Read off `lower` itself: after `!` (neither) the sigma is final only
    when the character is cased and not case-ignorable; after `A` (cased) also when it is case-ignorable."""
    after_neither = ("!" + character + "\u03a3").lower()[-1] == "\u03c2"
    after_cased = ("A" + character + "\u03a3").lower()[-1] == "\u03c2"
    return (64 if after_cased and not after_neither else 0) | (128 if after_neither else 0)


def folding_split():
    singles, multiples = {}, {}
    for code_point in range(LAST + 1):
        folded = chr(code_point).casefold()
        if folded == chr(code_point):
            continue
        if len(folded) == 1:
            singles[code_point] = ord(folded)
        else:
            multiples[code_point] = [ord(character) for character in folded]
    return singles, multiples


def lowering_split():
    singles, multiples = {}, {}
    for code_point in range(LAST + 1):
        lowered = chr(code_point).lower()
        if lowered == chr(code_point):
            continue
        if len(lowered) == 1:
            singles[code_point] = ord(lowered)
        else:
            multiples[code_point] = [ord(character) for character in lowered]
    return singles, multiples


def decomposition_split(found):
    singles = {False: {}, True: {}}
    multiples = {False: {}, True: {}}
    for code_point, (compatibility, parts) in found.items():
        if len(parts) == 1:
            singles[compatibility][code_point] = parts[0]
        else:
            multiples[compatibility][code_point] = parts
    return singles, multiples


def number(value):
    return "%d" % value if value < 10 else "0x%X" % value


def cell(row):
    if isinstance(row, int):
        return number(row) + ","
    return "{" + ", ".join(number(value) for value in row) + "},"


def packed_lines(cells):
    lines, line = [], ""
    for text in cells:
        if line and len(line) + 1 + len(text) > WIDTH:
            lines.append(line)
            line = ""
        line = (line + " " + text) if line else "    " + text
    if line:
        lines.append(line)
    return lines


def table_source(c_type, name, rows):
    view = VIEWS[c_type]
    lines = ["", "static const %s%s %s[] = {" % ("" if c_type == "unsigned int" else "struct ", c_type, name)]
    lines += packed_lines([cell(row) for row in rows])
    lines += ["};", "", "struct %s unicode_table_%s(void)" % (view, name), "{",
              "    struct %s view = {%s, sizeof %s / sizeof %s[0]};" % (view, name, name, name), "    return view;", "}"]
    return lines


def write_file(directory, name, tables):
    lines = HEADER.split("\n")[:-1]
    for c_type, table_name, rows in tables:
        lines += table_source(c_type, table_name, rows)
    if len(lines) > MAX_LINES:
        sys.exit("unicode_tables.py: %s would have %d lines" % (name, len(lines)))
    with open(os.path.join(directory, "unicode_table_%s.c" % name), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return len(lines)


def all_tables():
    found = decompositions()
    single_decompositions, multiple_decompositions = decomposition_split(found)
    single_foldings, multiple_foldings = folding_split()
    data = []
    canonical = expansions(multiple_decompositions[False], data)
    compatibility = expansions(multiple_decompositions[True], data)
    folding = expansions(multiple_foldings, data)
    single_lowerings, multiple_lowerings = lowering_split()
    lowering = expansions(multiple_lowerings, data)
    return {
        "decompose": [("unicode_shift", "canonical_singles", shifts(single_decompositions[False])),
                      ("unicode_expansion", "canonical_expansions", canonical)],
        "compatibility": [("unicode_shift", "compatibility_singles", shifts(single_decompositions[True])),
                          ("unicode_expansion", "compatibility_expansions", compatibility)],
        "data": [("unsigned int", "expansion_data", data)],
        "compose": [("unicode_range", "combining_classes", constant_ranges(lambda code_point: unicodedata.combining(chr(code_point)))),
                    ("unicode_pair", "compositions", compositions(found))],
        "case": [("unicode_shift", "folding_shifts", shifts(single_foldings)),
                 ("unicode_expansion", "folding_expansions", folding)],
        "lower": [("unicode_shift", "lowering_shifts", shifts(single_lowerings)),
                  ("unicode_expansion", "lowering_expansions", lowering)],
        "class": [("unicode_range", "identifier_ranges", constant_ranges(identifier_flags))],
    }


def main(argv):
    if sys.version_info[:2] != (3, 12) or unicodedata.unidata_version != "15.0.0":
        sys.exit("unicode_tables.py: run it with CPython 3.12 (Unicode 15.0.0), the gate's Python")
    if len(argv) != 1:
        sys.exit("usage: unicode_tables.py SRC_DIRECTORY")
    for name, tables in all_tables().items():
        count = write_file(argv[0], name, tables)
        sizes = ", ".join("%s %d" % (table_name, len(rows)) for _, table_name, rows in tables)
        sys.stderr.write("unicode_table_%s.c: %d lines (%s)\n" % (name, count, sizes))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
