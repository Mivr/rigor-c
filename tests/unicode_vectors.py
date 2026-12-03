#!/usr/bin/env python3
"""Write tests/unicode_vectors.txt: what CPython says of NFC, NFKC, casefold, lower, digits, isupper and identifier characters.

    python3 -I tests/unicode_vectors.py > tests/unicode_vectors.txt

Each line is `<hex of MODE NUL ARGUMENT> OK <hex of the canonical JSON result>` (the format of tests/vectors.c).
MODE is nfc, nfkc, casefold, lower, xid_start, xid_continue or upper on a list of strings, or one of these, decimal or
digit with _block on one block of code points. A string is its code points in hex separated by spaces, the strings of a
list are separated by `;`, and the result is one item per string: the code points of `unicodedata.normalize`,
`str.casefold` or `str.lower` (whose capital sigma depends on the letters around it), or for each code point whether
`chr(c).isidentifier()` (xid_start), `("a" + chr(c)).isidentifier()` (xid_continue), `chr(c).isupper()` (upper) or
`chr(c).isdigit()` (digit). A block is `FIRST LAST` and the result lists each code point the function changes as
[code point, result] (normalize, casefold, lower, and decimal, which makes a decimal digit of any script its value) or
the ranges [first, last] where the answer is true (the others). The blocks cover every code point; the strings put starters,
combining marks in odd orders, strings that start with combining marks, composition pairs, Hangul jamo, lone surrogates and edge code points together.
The classes of CLASSES, `combining` (the combining classes that are not 0) and `names` (the names of U+0000 to U+00FF), are there to check the tables of src/ and scan/ from end to end.
"""

import json
import random
import sys
import unicodedata

LAST = 0x10FFFF
BLOCK = 0x1000
GROUP = 24
EDGES = [0x0, 0x1, 0x7F, 0x80, 0xFF, 0x100, 0x2FF, 0x300, 0x36F, 0x370, 0xD7FF, 0xD800, 0xDBFF, 0xDC00, 0xDFFF, 0xE000,
         0xFDD0, 0xFFFD, 0xFFFE, 0xFFFF, 0x10000, 0x1FFFF, 0xEFFFF, 0x10FFFE, 0x10FFFF]
HANGUL = [0x1100, 0x1101, 0x1112, 0x1113, 0x115F, 0x1160, 0x1161, 0x1175, 0x1176, 0x11A2, 0x11A7, 0x11A8, 0x11C2, 0x11C3,
          0x11FF, 0xAC00, 0xAC01, 0xAC1B, 0xAC1C, 0xD788, 0xD7A3, 0xD7A4, 0x3131, 0x314F, 0x3164, 0xFFA0, 0xFFA1, 0xFFC2]
NORMALIZERS = {"nfc": "NFC", "nfkc": "NFKC"}
LEADING_MARKS = [[0x301], [0x301, 0x41], [0x316, 0x301], [0x301, 0x316], [0x301, 0x316, 0x41], [0x301, 0x301, 0x316, 0x327, 0x61],
                 [0x345, 0x301, 0x316, 0x334, 0x65, 0x301], [0x5B0, 0x591, 0x5B9, 0x5D0], [0x308, 0x301, 0x1100, 0x1161],
                 [0x327, 0x300, 0x43], [0x302, 0x323, 0x61, 0x302, 0x323], [0x1D16D, 0x1D165, 0x301], [0x344, 0x316],
                 [0xFF9E, 0xFF9F, 0x304B], [0x3099, 0x302, 0x5B0, 0x334, 0x316, 0x301, 0x345]]


def apply(mode, text):
    if mode in NORMALIZERS:
        return [ord(character) for character in unicodedata.normalize(NORMALIZERS[mode], text)]
    if mode == "casefold":
        return [ord(character) for character in text.casefold()]
    if mode == "lower":
        return [ord(character) for character in text.lower()]
    if mode == "decimal":
        return [unicodedata.decimal(character, ord(character)) for character in text]
    if mode == "upper":
        return [character.isupper() for character in text]
    if mode == "digit":
        return [character.isdigit() for character in text]
    if mode == "xid_start":
        return [character.isidentifier() for character in text]
    return [("a" + character).isidentifier() for character in text]


def final_sigma(before, code_point):
    return (before + chr(code_point) + "\u03a3").lower()[-1] == "\u03c2"


# The classes that only whole blocks are asked for. `printable` is not asked about ASCII by any caller. `uppercase` is what the fact scanners take for a capital.
CLASSES = {"alnum": lambda code_point: chr(code_point).isalnum(), "space": lambda code_point: chr(code_point).isspace(),
           "printable": lambda code_point: code_point < 0x80 or chr(code_point).isprintable(), "alphabetic": lambda code_point: chr(code_point).isalpha(),
           "lowercase": lambda code_point: chr(code_point).islower(),
           "uppercase": lambda code_point: chr(code_point).isupper() or chr(code_point).istitle(),
           "sigma_after_letter": lambda code_point: final_sigma("A", code_point), "sigma_itself": lambda code_point: final_sigma("!", code_point)}


def class_lines():
    lines = []
    for mode, holds in CLASSES.items():
        for first in range(0, LAST + 1, 0x10000):
            ranges = []
            for code_point in filter(holds, range(first, first + 0x10000)):
                if ranges and ranges[-1][1] == code_point - 1:
                    ranges[-1][1] = code_point
                else:
                    ranges.append([code_point, code_point])
            lines.append(line(mode + "_block", "%X %X" % (first, first + 0xFFFF), ranges))
    for first in range(0, LAST + 1, 0x10000):
        classes = [[code_point, [unicodedata.combining(chr(code_point))]] for code_point in range(first, first + 0x10000)]
        lines.append(line("combining_block", "%X %X" % (first, first + 0xFFFF), [entry for entry in classes if entry[1] != [0]]))
    names = sorted((unicodedata.name(chr(code_point)), code_point) for code_point in range(256) if unicodedata.name(chr(code_point), None))
    lines.append("%s OK %s" % (b"names".hex(), (json.dumps(names, separators=(",", ":")) + "\n").encode().hex()))
    return lines


def line(mode, argument, result):
    case = ("%s\x00%s" % (mode, argument)).encode()
    return "%s OK %s" % (case.hex(), (json.dumps(result, separators=(",", ":")) + "\n").encode().hex())


def string_line(mode, strings):
    argument = ";".join(" ".join("%X" % ord(character) for character in text) for text in strings)
    return line(mode, argument, [apply(mode, text) for text in strings])


def block_result(mode, first, last):
    if mode.startswith("xid") or mode in ("upper", "digit"):
        ranges = []
        for code_point in range(first, last + 1):
            if apply(mode, chr(code_point))[0] and ranges and ranges[-1][1] == code_point - 1:
                ranges[-1][1] = code_point
            elif apply(mode, chr(code_point))[0]:
                ranges.append([code_point, code_point])
        return ranges
    changed = []
    for code_point in range(first, last + 1):
        result = apply(mode, chr(code_point))
        if result != [code_point]:
            changed.append([code_point, result])
    return changed


def block_lines():
    lines = []
    for mode in ("nfc", "nfkc", "casefold", "lower", "decimal", "xid_start", "xid_continue", "upper", "digit"):
        for first in range(0, LAST + 1, BLOCK):
            last = first + BLOCK - 1
            lines.append(line(mode + "_block", "%X %X" % (first, last), block_result(mode, first, last)))
    return lines


def classes():
    marks, decomposable, foldable, pairs = [], [], [], []
    for code_point in range(LAST + 1):
        character = chr(code_point)
        if unicodedata.combining(character):
            marks.append(code_point)
        if unicodedata.decomposition(character):
            decomposable.append(code_point)
        if character.casefold() != character:
            foldable.append(code_point)
        parts = unicodedata.decomposition(character).split()
        if len(parts) == 2 and not parts[0].startswith("<"):
            pairs.append((int(parts[0], 16), int(parts[1], 16), code_point))
    return marks, decomposable, foldable, pairs


def text_of(code_points):
    return "".join(chr(code_point) for code_point in code_points)


def mark_strings(marks, generator):
    strings = []
    for mark in marks:
        other = generator.choice(marks)
        strings += [text_of([0x61, mark, 0x301]), text_of([0x41, mark, 0x300, 0x327]), text_of([0x55, other, mark, 0x308, 0x304])]
    return strings


def pair_strings(pairs, marks, generator):
    strings = []
    for first, second, composite in pairs:
        mark = generator.choice(marks)
        strings += [text_of([first, mark, second]), text_of([first, 0x334, second, second]), text_of([composite, second]),
                    text_of([first, 0x5B0, second, 0x316]), unicodedata.normalize("NFD", chr(composite))[::-1]]
    return strings


def decomposable_strings(decomposable, marks, generator):
    strings = []
    for index, code_point in enumerate(decomposable):
        mark = generator.choice(marks)
        patterns = ([code_point, mark], [mark, code_point, 0x301], [code_point, 0x323, 0x302])
        strings.append(text_of(patterns[index % 3]))
    return strings


def hangul_strings(generator):
    leading = list(range(0x1100, 0x1114)) + [0x115F, 0x1160]
    vowel = list(range(0x1160, 0x1177)) + [0x11A2]
    trailing = list(range(0x11A6, 0x11C4))
    strings = []
    for _ in range(800):
        pool = generator.choice([leading, vowel, trailing, HANGUL, [0x300, 0x334, 0x41, 0xD800]])
        strings.append(text_of(generator.choice(pool if generator.random() < 0.3 else generator.choice([leading, vowel, trailing]))
                               for _ in range(generator.randrange(1, 7))))
    for syllable in range(0xAC00, 0xD7A4, 23):
        strings.append(text_of([syllable, generator.choice(trailing)]))
    return strings


def random_strings(alphabet, generator, count):
    return [text_of(generator.choice(alphabet) for _ in range(generator.randrange(0, 13))) for _ in range(count)]


def grouped(mode, strings):
    return [string_line(mode, strings[index:index + GROUP]) for index in range(0, len(strings), GROUP)]


def string_lines(generator):
    marks, decomposable, foldable, pairs = classes()
    firsts = sorted({first for first, _, _ in pairs})
    alphabet = marks[:200] + generator.sample(marks, 100) + firsts + decomposable[::7] + HANGUL + EDGES + foldable[::5]
    normal = (mark_strings(marks, generator) + pair_strings(pairs, marks, generator) +
              decomposable_strings(decomposable, marks, generator) + hangul_strings(generator) +
              random_strings(alphabet, generator, 2000) + [text_of([code_point]) for code_point in EDGES] + [""] +
              [text_of(code_points) for code_points in LEADING_MARKS])
    lines = []
    for mode in ("nfc", "nfkc"):
        lines += grouped(mode, normal)
    folding = random_strings(foldable + EDGES + HANGUL + marks[:50], generator, 2000) + [text_of(foldable[index:index + 9])
                                                                                     for index in range(0, len(foldable), 9)]
    lines += grouped("casefold", folding)
    identifiers = random_strings(EDGES + marks[::3] + list(range(0x20, 0x80)) + foldable[::3], generator, 1000)
    lines += grouped("xid_start", identifiers) + grouped("xid_continue", identifiers) + grouped("upper", identifiers)
    lines += grouped("lower", folding + sigma_strings(foldable, marks, generator))
    return lines


def sigma_strings(foldable, marks, generator):
    """Strings around a capital sigma: cased letters, case-ignorable ones (marks, apostrophes, modifiers) and others."""
    ignorable = [0x27, 0x2E, 0x3A, 0x5E, 0x60, 0xAD, 0xB7, 0x2B0, 0x37A, 0x387, 0x2019, 0x2024, 0xFE13] + marks[:40]
    alphabet = [0x3A3] * 6 + ignorable + foldable[::40] + [0x20, 0x21, 0x31, 0x5F, 0x2160, 0x24B6, 0x1D400, 0x10400, 0x3C3]
    return [text_of(generator.choice(alphabet) for _ in range(generator.randrange(1, 9))) for _ in range(3000)]


def main():
    if sys.version_info[:2] != (3, 12) or unicodedata.unidata_version != "15.0.0":
        sys.exit("unicode_vectors.py: run it with CPython 3.12 (Unicode 15.0.0), the gate's Python")
    generator = random.Random(20261201)
    sys.stdout.write("\n".join(block_lines() + string_lines(generator) + class_lines()) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
