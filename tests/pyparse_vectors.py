#!/usr/bin/env python3
"""Write tests/pyparse_vectors.txt: what Python's `ast.parse` says of Python sources, for src/pyparse*.c.

    python3 -I tests/pyparse_vectors.py > tests/pyparse_vectors.txt

The `buckfiles` judge parses every BUCK file with `ast.parse`: any syntax error is a finding, and a valid file is judged
statement by statement. Each line is `<hex of the source> OK <hex of the canonical JSON of the result>` (the format of
tests/vectors.c): "error" when `ast.parse` raises (SyntaxError, ValueError, RecursionError or MemoryError, as the judge
catches them), otherwise the whole tree as `pyparse_dump.dump` writes it (node classes, statement lines, names,
keyword arguments, constant types and string values, operators). The sources are hand-written cases (every statement
and expression form, string prefixes and escapes, f-strings, numbers, indentation, tokenizer errors), random programs
and random mutations of them, random indentation shapes and random token soups. Run it with the gate's CPython 3.12.
"""

import json
import random
import re
import sys
import unicodedata

sys.dont_write_bytecode = True
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import pyparse_dump  # noqa: E402  (a sibling module)

SNIPPETS = [
    'x = 1',
    'f(a=1, a=2)',
    'load("@gate//rules:c.bzl", "c_library", "c_test")\n\nc_library(\n    name = "core",\n    srcs = ["core.c"],\n    headers = ["core.h"],\n    visibility = ["PUBLIC"],\n)\n',
    'native.cxx_library(name = "raw", srcs = ["core.c"])',
    'return 1',
    'break',
    'await x',
    'async for x in y: pass',
    'async with a: pass',
    'yield',
    'nonlocal x',
    'def f(a, a): pass',
    '*a = 1',
    '\ufefff()',
    '# coding: foobar\nf()',
    'x = "\\N{latin small letter a}"',
    '@d\ndef f(): pass',
    'f(**k, *a)',
    'f(a for a in b, c)',
    'del f()',
    '(a, b): int',
    'x = 1if 1 else 2',
    'x = 0x1for',
    'x = 1in [1]',
    'x = 1is 2',
    'x = 1io 2',
    'x = 1.real',
    'x = 1 .real',
    'x = 012',
    'x = 00',
    'x = 1_',
    'b"é"',
    '"a" b"b"',
    'f"{}"',
    'f"{x!z}"',
    'type X = int',
    'match x:\n case 1: pass',
    'print "x"',
    'x = (yield)',
    'from . import (a, b,)',
    'import a.b as c',
    'lambda: (yield)',
    'f(x=1, *y)',
    'f(*y, x)',
    'class A[T]: pass',
    'def f[T](): pass',
    'global x',
    'x: int',
    'a, b += 1',
    'a.b += 1',
    '(a) = 1',
    '[a, *b] = c',
    'f() = 1',
    'x = *a, *b',
    'x = *a',
    'print(*a)',
    'del (a), [b]',
    'del (a, b)',
    'with (a as b, c as d): pass',
    'with (a, b): pass',
    'try:\n pass\nexcept* E: pass',
    'x = [i for i in a if b if c]',
    'x = {**a, b: c}',
    'x = {*a, b}',
    'f(a)(b)',
    'x = a if b else c if d else e',
    'x = not not a',
    'x = a < b < c',
    'x = a is not b not in c',
    'x = ...',
    'x = a[1:2, ::3, ...]',
    'x = a[*b]',
    'x = @a',
    'x = a @ b',
    'x := 1',
    '(x := 1)',
    'f(x := 1)',
    'f(a, x := 1)',
    'f(x=y := 1)',
    'x = [y := 1, 2]',
    'x[y := 1]',
    'f"{x # c}"',
    'f"""{x # c\n}"""',
    'f"{x\n}"',
    'f"""{x\n}"""',
    'f"{x:\n}"',
    'f"""{x:\n}"""',
    'f"{x:{y:{z}}}"',
    'f"{x:{y:{z:{w}}}}"',
    'f"{x=}"',
    'f"{x = }"',
    'f"{x=!r:>{w}}"',
    'f"{x!r :>10}"',
    'f"{x! r}"',
    'f"{x!ｒ}"',
    'f"{"a"}"',
    "f'{'a'}'",
    'f"{x:{{y}}}"',
    'f"{{}}"',
    'f"}"',
    'f"{"',
    'f"{x}}"',
    'f"\\N{DIGIT ONE}"',
    'f"\\N{DIGIT ONE}{x}"',
    'f"{x:\\N{DIGIT ONE}}"',
    'f"\\{x}"',
    'rf"\\{x}"',
    'f"{lambda x: 1}"',
    'f"{(lambda x: 1)}"',
    'f"{x:=1}"',
    'f"{(x:=1)}"',
    'f"{yield}"',
    'f"{*a}"',
    'f"{*a, b}"',
    'f"{a, b}"',
    'f"{x!}"',
    'f"{x!r=}"',
    'f"{x:}"',
    'f"{x:{}}"',
    'f"{\\n}"',
    'f"{x!r}{y=}"',
    'f"{x:a}}"',
    'f"{x:a{{b}"',
    'f"{a[1:2]}"',
    'f"{a!=b}"',
    'f"{a!=b:x}"',
    'f"{x:%H:%M}"',
    'b"\\777"',
    '"\\777"',
    '"\\N{LATIN SMALL LETTER A}"',
    '"\\N{}"',
    '"\\N"',
    '"\\N{BULLET"',
    '"\\N{BULLET}"',
    '"\\N{HANGUL SYLLABLE GAG}"',
    '"\\N{CJK UNIFIED IDEOGRAPH-4E00}"',
    '"\\N{cjk unified ideograph-4E00}"',
    '"\\N{CJK UNIFIED IDEOGRAPH-4e00}"',
    '"\\N{hangul syllable gag}"',
    '"\\x1"',
    'b"\\x1"',
    '"\\U00110000"',
    '"\\ud800"',
    'b"\\u1234"',
    'b"\\N{X}"',
    'rb"\\x"',
    'u"x"',
    'ur"x"',
    'Rb"x"',
    'bR"x"',
    'Fr"x"',
    'fb"x"',
    'bu"x"',
    '"a" f"{x}" "b"',
    'b"a" rb"b"',
    '1if x else y',
    '0x1fand',
    '1e',
    '1e+',
    '1e5j',
    '1_000',
    '0_0',
    '0_1',
    '00.5',
    '0e5',
    '0j',
    '09.5',
    '09',
    '0b102',
    '0o78',
    '0o',
    '0b',
    '0x',
    '0x_1',
    '0b_',
    '1__2',
    '1.__x',
    '1..x',
    '.5',
    '1.e',
    '1.j',
    '1jx',
    '1else 2',
    '1Else',
    'x = 1\n  \n',
    'if x:\n\tpass\n        pass\n',
    'if x:\n        pass\n\tpass\n',
    'if x:\n  pass\n pass\n',
    'x\\\n',
    'x \\ y',
    '\\\nx',
    ' \\\nx',
    'if x:\n \\\n  pass\n',
    '\x0cx',
    ' \x0cx',
    'x\x0b',
    'x = 1;',
    'x = 1;;',
    ';',
    'pass;pass',
    '\x7f',
    'x = $',
    'x = ?',
    'a <> b',
    'a != b',
    '`',
    'x = 1\r\ny = 2\rz=3',
    '"""a\r\nb"""',
    '# only comment',
    '   ',
    '\n\n',
    'if 1:\n# c\n  pass',
    'if 1:\n  pass\n# c\n    \nx',
    '(a).b: int',
    'case _.x: pass',
    'match x:\n case _.x: pass',
    'match x:\n case _(): pass',
    'match x:\n case 1+2: pass',
    'match x:\n case 1j+2j: pass',
    'match x:\n case 1+2j: pass',
    'match x:\n case -1-2j: pass',
    'match x:\n case {1: a, **r}: pass',
    'match x:\n case {**r, 1: a}: pass',
    'match x:\n case C(a, b=1): pass',
    'match x:\n case C(b=1, a): pass',
    'match x:\n case [a, *b, c]: pass',
    'match x:\n case (a, b) | [c] as d if d: pass',
    'match x:\n case a.b.c: pass',
    'match x:\n case "a" "b": pass',
    'match x:\n case f"a": pass',
    'match x:\n case None | True | False: pass',
    'match x, y:\n case _: pass',
    'match *x, y:\n case _: pass',
    'match = 1',
    'match(x)',
    'match x:\n  case 1:\n    pass\n  case 2:\n    pass',
    'def f(a, b=1, /, c=2, *, d, e=3, **f): pass',
    'def f(a=1, b): pass',
    'def f(*, a): pass',
    'def f(*): pass',
    'def f(*, **k): pass',
    'def f(**k, a): pass',
    'def f(a, /): pass',
    'def f(/): pass',
    'def f(*args: *Ts): pass',
    'def f(a: int = 1, *b: str, c: float, **d: bool) -> None: pass',
    'lambda a, b=1, /, c=2, *d, e, f=3, **g: 0',
    'lambda *: 0',
    'lambda: 0',
    'lambda x=: 0',
    'async def f():\n    await x\n    async for a in b: pass\n    async with c as d: pass',
    '@a.b(c)\n@d\nclass E(F, metaclass=G, *H, **I): pass',
    'class A(): pass',
    'class A(x for x in y): pass',
    'for x, in y: pass',
    'for (x, y), z in w: pass',
    'for x in *a, *b: pass',
    'while x: pass\nelse: pass',
    'if a: pass\nelif b: pass\nelif c: pass\nelse: pass',
    'try: pass\nfinally: pass',
    'try: pass\nexcept: pass\nelse: pass\nfinally: pass',
    'try: pass\nexcept E as e: pass\nexcept* F: pass',
    'try: pass\nelse: pass',
    'try: pass',
    'with a as (b, c): pass',
    'with a as b.c, d as e[0]: pass',
    'with (a): pass',
    'with (a, b) as c: pass',
    'with (yield): pass',
    'x = yield from y',
    'x = [*a, *b]',
    'f(*a, *b, c=1, **d, e=2)',
    'f(**d, e=2, *a)',
    'f(a, *b, c, d=1)',
    'x = a[b:c:d, e]',
    'x = a[:]',
    'x = a[::]',
    'x = a[1:2:3:4]',
    'del x[0], y.z',
    'del *x',
    'del (x for x in y)',
    'assert x, y',
    'raise E from F',
    'raise',
    'import a, b.c as d, e',
    'from .. import *',
    'from ...a.b import c as d, e',
    'from a import (b)',
    'from a import b,',
    'from a import (b,)',
    'from a import *, b',
    'global a, b',
    'x = 1 if 2 else 3',
    'x = (1 if 2 else 3)',
    'x = 1 if 2',
    'x = {}',
    'x = {1}',
    'x = {1: 2, **a, 3: 4}',
    'x = {a: b for a, b in c}',
    'x = {a for a in b}',
    'x = (a for a in b)',
    'x = (a for a in b if c for d in e)',
    'x = [a async for a in b]',
    'x = (*a,)',
    'x = ()',
    'x = (a,)',
    'x = (a)',
    'x = (*a)',
    'x = [*a]',
    'x = {**a}',
    'x = a ** -b ** c',
    'x = -a ** b',
    'x = ~a + +b - -c',
    'x = a.b.c(d)[e].f',
    'x = a and b or c and not d',
    'x = a | b ^ c & d << e >> f + g - h * i / j // k % l @ m',
    'x = a < b <= c > d >= e == f != g in h not in i is j is not k',
    'x = [a for a in b if c else d]',
    'x = lambda: lambda: 0',
    'x = a if b else lambda: c',
    'x: int = yield',
    'x: int = 1, 2',
    '(x): int = 1',
    'x.y: int',
    'x[0]: int',
    'x, y: int',
    'x = y = z = 1',
    'x = y = ',
    'x += yield',
    'x += 1, 2',
    'x.y += 1',
    'x[0] += 1',
    '(x) += 1',
    '[x] += 1',
    'type X[T] = list[T]',
    'type X[*T] = T',
    'type X[**P] = P',
    'type X[T: int] = T',
    'type X[*T: int] = T',
    'type = 1',
    'type(x)',
    'type X',
    'x = "a" "b" \'c\' """d""" \'\'\'e\'\'\'',
    'x = r"\\" R\'\\"\'',
    "x = '''a\nb'''",
    'x = "a\\\nb"',
    "x = 'a\nb'",
    'x = 1_0.0_1e1_0j',
    'x = 0xDEAD_beef',
    'x = 0o17_7',
    'x = 0B1_0',
    'x = 1e-5',
    'x = 1E+5',
    'x = 1.5J',
    'x = 0.',
    'x = 00e1',
    'x = 0_0.5',
    'if x:\n    if y:\n        pass\n    else:\n        pass',
    'if x:\n  pass\n  \n\n  pass',
    'if x:\npass',
    'if x:\n    pass\n  pass',
    'def f():\n    """doc"""\n    return',
    'class A:\n    x = 1\n    def f(self): pass',
    'x = (\n1,\n2\n)',
    'x = [\n# c\n1\n]',
    'x = f(a,\n  b)',
    '\tx = 1',
    'x = 1\n\ty = 2',
    'if x:\n\tif y:\n\t\tpass',
    'if x:\n\tif y:\n\t        pass',
    'if x:\n        if y:\n\t\tpass',
    'x = f(*)',
    'x = f(**)',
    'x = f(a=)',
    'x = f(=1)',
    'x = f(a=1 for a in b)',
    'x = f(a, b for b in c)',
    'x = f((b for b in c), a)',
    'x = a[]',
    'x = a.1',
    'x = a.',
    'x = .a',
    'x = a..b',
    'x = 1 2',
    'x = "a" 1',
    'x = not',
    'x = a not b',
    'x = a is',
    'pass\n\n\n',
    '\n\npass',
    'pass # comment',
    'pass\\\n',
    'x = [1,\n2,]',
    "x = {\n'a': 1,\n}",
    'f(\n)',
    'f(a\n)',
    'f(',
    'x = )',
    'x = ]',
    'x = }',
    'x = (]',
    'x = (\n]',
    'x = "abc',
    'x = """abc',
    "x = 'abc\n'",
    'x = f"abc',
    "x = f'''abc",
    "x = f'{a'",
    "x = f'{a!r'",
    "x = f'{a:'",
    "x = f'{a:{b'",
    "x = f'{'",
    "x = f'{}'",
    "x = f'{ }'",
    "x = f'{a}'",
    "x = f'{a!r}'",
    "x = f'{a!s:>10}'",
    "x = f'{a=!s:>10}'",
    "x = f'{{a}}'",
    "x = f'{a}{{b}}{c}'",
    "x = f'a{{'",
    "x = f'a}}'",
    "x = f'{a:{{}}}'",
    "x = f'{a:}}'",
    'x = f"{f\'{f"{1}"}\'}"',
    'x = F"{a}" f"{b}"',
    'x = rf"{a}\\d"',
    "x = fr'\\{a}'",
    'x = f"\\{6:x}"',
    'x = f"{1:\\x41}"',
    'x = rf"{1:\\x41}"',
    'x = f"{1:\\N{BULLET}}"',
    'x = f"{a}" b"x"',
    'x = b"x" f"{a}"',
    'x = f"a" "b"',
    'x = f"" ""',
    'x = f"{a!a}"',
    'x = f"{a!r!s}"',
    'x = f"{a:!r}"',
    'x = f"{a:#}"',
    'x = f"{a #}"',
    'x = f"{a:{b!r}}"',
    'x = f"{a:{b=}}"',
    'x = f"{a:{b:{c}}}"',
    'x = f"{3.14:.2f}"',
    'x = f"{a[\'b\']}"',
    'x = f"{a["b"]}"',
    'x = f"{a:{\'b\'}}"',
    "x = f'''{\na\n}'''",
    "x = f'''{a:\nb}'''",
    'x = f"{a:b\nc}"',
    'match x:\n case a(_=a()): pass',
    'match x:\n case a(_=1, b=2): pass',
    'match x:\n case _(): pass',
    'f"{x!ｒ}"',
    'ｉｆ = 1',
    'ｃ_library(ｎａｍｅ="x")',
    'ﬁ = 1',
    'x = ℌ',
    'x€ = 1',
    'x = a\xa0+ b',
    'é = 1\nÉ = 2',
    '_ = 1',
    'x = 1 # é\n',
    'x = "é" b"\\x00"',
    "x = '\\N{LATIN SMALL LETTER E WITH ACUTE}'",
    "x = '\\N{latin small letter e with acute}'",
    "x = '\\N{NO-BREAK SPACE}'",
    "x = '\\N{HANGUL SYLLABLE GAGG}'",
    "x = '\\N{HANGUL SYLLABLE KA}'",
    "x = '\\N{HANGUL SYLLABLE A}'",
    "x = '\\N{CJK UNIFIED IDEOGRAPH-20000}'",
    "x = '\\N{CJK UNIFIED IDEOGRAPH-2A6E0}'",
    "x = '\\N{CJK UNIFIED IDEOGRAPH-4E0}'",
    "x = '\\N{NOT_A_NAME}'",
    "x = '\\N{é}'",
    "x = b'\\N{X}' '\\N{SPACE}'",
    'f"{x:{y}{{z}}"', 'f"{x:{y}{{z}}}"', 'f"{x:{y}}}"', 'f"{x:{y:{z}}}"', 'f"{x:{x:\n}{{}"', 'f"{x:{y}\n}"', 'f"{x:{y}{{}"',
    'f"{x:a{y}b}}c{{d}}"', 'f"""{x:{y}\n}"""', 'f"""{x:{y\n}\n{{}}}"""', 'f"{x:{{y}}}"', 'f"{x:}}"', 'f"{ {1: 2}[1]:{y}{{}}"', "f'{a}{{{b:{{}}}}}'",
    'x = ' + '1' * 4300, 'x = ' + '1' * 4301, 'x = 1_' + '1' * 4299, 'x = 1_' + '1' * 4300, 'x = ' + '0' * 5000, 'x = ' + '1' * 5000 + '.0',
    'x = ' + '1' * 5000 + 'j', 'x = ' + '1' * 5000 + 'e1', 'x = 0x' + 'f' * 5000, 'x = 0b' + '1' * 20000, 'x = ' + '1' * 4301 + 'if a else b',
    'x = ' + 'lambda a=' * 745 + '1' + ': 1' * 745, 'x = ' + 'lambda a=' * 746 + '1' + ': 1' * 746,
]

NAMES = ["a", "b", "x", "y", "f", "g", "self", "_", "match", "case", "type", "print", "é", "ｃ_library", "ﬁ", "λ",
         "c_library", "name", "srcs", "deps"]
NUMBERS = ["0", "1", "42", "1_000", "0x1F", "0o17", "0b101", "1.5", "1e10", "1E-3", "3j", "1.5j", ".5", "5.", "0_0", "00",
           "1_0.0_1e1_0j", "0xdead_BEEF", "1e5j", "0.", "07", "1__0", "0x", "1e", "09.5", "1if", "0b12"]
ESCAPES = ["\\n", "\\t", "\\\\", "\\'", '\\"', "\\x41", "\\x4", "\\u00e9", "\\U0001F600", "\\N{LATIN SMALL LETTER A}",
           "\\N{latin capital letter b}", "\\N{NOT_A_NAME}", "\\N{HANGUL SYLLABLE GAG}", "\\777", "\\0", "\\q", "\\\n", "é",
           "😀", "{", "}", "{{", "}}", " ", "abc", "\\N{DIGIT ONE}", "\\d"]
PREFIXES = ["", "", "", "r", "b", "rb", "Br", "u", "U", "R", "bR", "ur", "f", "rf", "F", "fR"]
TOKENS = ["a", "b", "f", "x", "_", "match", "case", "type", "1", "0", "0x1", "1.", ".5", "1e5", "1j", "0o7", "0b1", "1_0",
          "07", "00", "(", ")", "[", "]", "{", "}", ":", ",", ";", ".", "...", "=", "==", "!=", "<>", "+", "-", "*", "**",
          "/", "//", "%", "@", "|", "&", "^", "~", "<", ">", "<<", ">>", "->", ":=", "!", "+=", "**=", "//=", "@=", "if",
          "else", "elif", "for", "in", "not", "is", "and", "or", "lambda", "yield", "await", "async", "def", "class",
          "return", "pass", "del", "import", "from", "as", "with", "try", "except", "finally", "while", "global",
          "nonlocal", "assert", "raise", "break", "continue", "None", "True", "False", '"s"', "'t'", '"""u"""', "b'x'",
          "r'\\d'", "f'{a}'", 'f"{a!r:>{b}}"', "f'{'", "f'}'", "f'{a=}'", 'rb"\\x"', "u''", "'\\N{DIGIT ONE}'", "'\\x4'",
          'f"{f"{1}"}"', "f'''{\n}'''", "\n", "\n", "\n", "\n    ", "\n  ", "\n\t", " ", " ", "  ", "\t", "\\\n", "#c\n",
          "\x0c", "\r\n", "\r", "é", "λ", "ｉｆ", "ﬁ", "€", "$", "?", "`", "\x00", "\x7f", "\xa0"]
SPACES = ["", " ", "  ", "    ", "\t", " \t", "\t ", "        ", "\x0c", " \x0c ", "\\\n", " \\\n ", "\t\t"]
HEADS = ["if x:", "while y:", "for a in b:", "def f():", "class C:", "with z:", "try:", "except:", "finally:", "else:",
         "elif q:", "match m:", "case 1:", "case _:"]
BODIES = ["pass", "x = 1", "f(a,\n b)", "x = [\n1]", "'''a\nb'''", "# c", "", "y = (1 +\n\t2)", "z = f'''{\na}'''",
          "return", "a = 1; b = 2", "f(x) \\\n + 1"]
MUTATIONS = list("()[]{}:,;=*@.\\'\"#\n\t xfrb0_-!") + ["\r", "\r\n", "\x0c", "é", " if ", " as ", "lambda", "\x00", "\xa0"]


class Programs:
    """Random Python programs, mostly but not always valid."""

    def __init__(self, generator):
        self.random = generator

    def pick(self, items):
        return self.random.choice(items)

    def string(self, depth):
        prefix, quote = self.pick(PREFIXES), self.pick(['"', "'", '"""', "'''"])
        if "f" in prefix.lower():
            return prefix + quote + self.fstring_body(quote, depth) + quote
        return prefix + quote + self.string_body(quote[0]) + quote

    def string_body(self, quote):
        return "".join(self.pick(ESCAPES) for _ in range(self.random.randint(0, 3))).replace(quote, "\\" + quote)

    def fstring_body(self, quote, depth):
        out = []
        for _ in range(self.random.randint(0, 3)):
            if self.random.random() < 0.5:
                body = self.string_body(quote[0])
                out.append(body.replace("{", "{{").replace("}", "}}") if self.random.random() < 0.8 else body)
                continue
            field = "{" + self.pick(["", " "]) + (self.expression(depth + 1) if depth < 3 else self.pick(NAMES))
            field += self.pick(["", "=", " = "]) + self.pick(["", "", "!r", "!s", "!a", "!x", "! r"])
            if self.random.random() < 0.4:
                field += ":" + self.pick(["", ">10", ".2f", "{w}", "{w:{z}}", "%H:%M", "x{y}z", "\\n", "\\N{DIGIT ONE}"])
            out.append(field + "}")
        return "".join(out)

    def arguments(self, depth):
        forms = [lambda: self.expression(depth + 1), lambda: self.pick(NAMES) + "=" + self.expression(depth + 1),
                 lambda: "*" + self.expression(depth + 1), lambda: "**" + self.expression(depth + 1),
                 lambda: self.expression(depth + 1) + " for " + self.pick(NAMES) + " in " + self.expression(depth + 1),
                 lambda: "(" + self.pick(NAMES) + " := " + self.expression(depth + 1) + ")"]
        items = [self.pick(forms)() for _ in range(self.random.randint(0, 3))]
        return ", ".join(items) + ("," if items and self.random.random() < 0.2 else "")

    def parameters(self, lambda_form):
        out = []
        for _ in range(self.random.randint(0, 4)):
            name = self.pick(NAMES)
            if not lambda_form and self.random.random() < 0.3:
                name += ": " + self.pick(["int", "a.b", "*Ts", "list[int]"])
            kind = self.random.random()
            out.append(name + "=" + self.pick(NUMBERS) if kind < 0.3 else "*" + name if kind < 0.4 else
                       "**" + name if kind < 0.5 else "/" if kind < 0.55 else "*" if kind < 0.6 else name)
        return ", ".join(out)

    def slices(self, depth):
        forms = [lambda: self.expression(depth + 1), lambda: self.expression(depth + 1),
                 lambda: self.pick(["", "1"]) + ":" + self.pick(["", "2"]) + self.pick(["", ":", ":3"]),
                 lambda: "*" + self.pick(NAMES)]
        return ", ".join(self.pick(forms)() for _ in range(self.random.randint(1, 3)))

    def expression(self, depth=0):
        if depth > 4:
            return self.pick([self.pick(NAMES), self.pick(NUMBERS), self.string(depth)])
        return self.pick(self.expression_forms(depth))()

    def expression_forms(self, depth):
        sub = lambda: self.expression(depth + 1)  # noqa: E731
        name = lambda: self.pick(NAMES)  # noqa: E731
        operators = [" + ", " - ", "*", " / ", " // ", " % ", " @ ", " ** ", " << ", " >> ", " | ", " ^ ", " & ", " and ",
                     " or ", " < ", " == ", " != ", " <> ", " is not ", " not in ", " in ", " is ", " >= "]
        return [name, name, name, lambda: self.pick(NUMBERS), lambda: self.pick(NUMBERS), lambda: self.string(depth),
                lambda: self.string(depth), lambda: self.pick(["-", "+", "~", "not ", "await "]) + sub(),
                lambda: sub() + self.pick(operators) + sub(), lambda: sub() + "(" + self.arguments(depth) + ")",
                lambda: sub() + "." + name(), lambda: sub() + "[" + self.slices(depth) + "]",
                lambda: "[" + ", ".join(sub() for _ in range(self.random.randint(0, 3))) + "]",
                lambda: "(" + ", ".join(sub() for _ in range(self.random.randint(0, 3))) + self.pick(["", ","]) + ")",
                lambda: "{" + ", ".join(self.pick([sub() + ": " + sub(), "**" + name()]) for _ in range(self.random.randint(0, 3))) + "}",
                lambda: "{" + ", ".join(sub() for _ in range(self.random.randint(1, 3))) + "}",
                lambda: self.pick("[({") + sub() + self.pick([": " + name(), ""]) + " for " +
                self.pick([name(), name() + ", " + name(), "(a, *b)"]) + " in " + sub() +
                self.pick(["", " if " + sub(), " async for z in w"]) + self.pick(")]}"),
                lambda: "lambda " + self.parameters(True) + ": " + sub(), lambda: sub() + " if " + sub() + " else " + sub(),
                lambda: "(" + name() + " := " + sub() + ")",
                lambda: "(yield " + self.pick(["", sub(), "from " + sub()]) + ")", lambda: "*" + sub(),
                lambda: self.pick(["True", "False", "None", "...", "__debug__"]),
                lambda: self.string(depth) + " " + self.string(depth),
                lambda: "glob([" + ", ".join(self.string(depth) for _ in range(self.random.randint(0, 2))) + "])",
                lambda: "[" + self.string(depth) + "] + glob([\"src/*.c\"])",
                lambda: sub() + self.pick([" if ", " else ", " for ", " lambda ", " , ", "(", ")", "[", "]", ":", " = ", " := "]) + sub(),
                lambda: name() + "." + name() + "(" + self.arguments(depth) + ")"]

    def target(self):
        name = self.pick(NAMES)
        return self.pick([name, name + ".b", name + "[0]", "(" + name + ", b)", "[" + name + ", *b]", "*" + name,
                          name + "()", "(" + name + ")"])

    def pattern(self, depth=0):
        sub = lambda: self.pattern(depth + 1)  # noqa: E731
        forms = [lambda: self.pick(NAMES), lambda: self.pick(NUMBERS), lambda: "-" + self.pick(NUMBERS), lambda: "1 + 2j",
                 lambda: self.string(3), lambda: "None", lambda: "a.b.c",
                 lambda: "[" + ", ".join(sub() for _ in range(self.random.randint(0, 3))) + "]",
                 lambda: "(" + ", ".join(sub() for _ in range(self.random.randint(0, 3))) + self.pick(["", ","]) + ")",
                 lambda: "{" + ", ".join(self.pick(["1: " + sub(), "'k': " + sub(), "a.b: " + sub(), "**rest"])
                                         for _ in range(self.random.randint(0, 3))) + "}",
                 lambda: self.pick(NAMES) + "(" + ", ".join(self.pick([sub(), self.pick(NAMES) + "=" + sub()])
                                                         for _ in range(self.random.randint(0, 3))) + ")",
                 lambda: sub() + " | " + sub(), lambda: sub() + " as " + self.pick(NAMES), lambda: "*" + self.pick(NAMES),
                 lambda: "_"]
        return self.pick(forms[:7] if depth >= 2 else forms)()

    def simple(self):
        target, expression = self.target, self.expression
        forms = [lambda: target() + " = " + expression()] * 4 + [expression, expression] + [
            lambda: target() + self.pick([" += ", " -= ", " **= ", " //= ", " @= ", " >>= "]) + expression(),
            lambda: target() + ": " + expression() + self.pick(["", " = " + expression()]),
            lambda: self.pick(["pass", "break", "continue", "return", "return " + expression(), "raise",
                               "raise " + expression() + " from " + expression()]),
            lambda: "del " + ", ".join(target() for _ in range(self.random.randint(1, 2))),
            lambda: self.pick(["import a", "import a.b as c, d", "from . import x", "from .a import (b, c,)",
                               "from a import *", "from a import b as c", "from ... import x", "import a as",
                               "from a import (b)"]),
            lambda: self.pick(["global a, b", "nonlocal x", "assert x", "assert x, y"]),
            lambda: "type " + self.pick(NAMES) + self.pick(["", "[T]", "[*Ts, **P]", "[T: int]"]) + " = " + expression(),
            lambda: target() + " = " + target() + " = " + expression(), lambda: "yield " + expression(),
            lambda: 'load("@gate//rules:c.bzl", "c_library", "c_test")',
            lambda: "c_library(name = " + self.string(3) + ", srcs = [" + self.string(3) + "], deps = [\":x\"])",
            lambda: self.pick(["c_test", "c_binary", "c_embed", "native.cxx_library"]) + "(" + self.arguments(1) + ")",
            lambda: expression() + self.pick(["", ";", "; pass"])]
        return self.pick(forms)()

    def block(self, depth, indent):
        if depth > 2 or self.random.random() < 0.3:
            return " " + self.simple() + "\n"
        inner = indent + self.pick(["    ", "  ", "\t", " "])
        return "\n" + "".join(self.statement(depth + 1, inner) for _ in range(self.random.randint(1, 3)))

    def statement(self, depth=0, indent=""):
        block = lambda: self.block(depth, indent)  # noqa: E731
        expression = self.expression
        forms = [lambda: self.simple() + "\n"] * 7 + [
            lambda: "if " + expression() + ":" + block() +
            (indent + "elif " + expression() + ":" + block() if self.random.random() < 0.3 else "") +
            (indent + "else:" + block() if self.random.random() < 0.3 else ""),
            lambda: "while " + expression() + ":" + block(),
            lambda: self.pick(["", "async "]) + "for " + self.target() + " in " + expression() + ":" + block(),
            lambda: "try:" + block() + self.pick([indent + "except " + self.pick(["", "E", "E as e", "(A, B)", "* E"]) +
                                                  ":" + block(), ""]) + self.pick([indent + "finally:" + block(), ""]),
            lambda: self.pick(["", "async "]) + "with " +
            self.pick([expression(), expression() + " as " + self.target(), "(" + expression() + " as a, b)"]) + ":" + block(),
            lambda: self.pick(["", "@" + expression() + "\n" + indent]) + self.pick(["", "async "]) + "def " +
            self.pick(NAMES) + self.pick(["", "[T]"]) + "(" + self.parameters(False) + ")" +
            self.pick(["", " -> " + expression()]) + ":" + block(),
            lambda: self.pick(["", "@d\n" + indent]) + "class " + self.pick(NAMES) +
            self.pick(["", "()", "(" + self.arguments(1) + ")"]) + ":" + block(),
            lambda: "match " + expression() + ":\n" + "".join(
                indent + "    case " + self.pattern() + self.pick(["", " if " + expression()]) + ":" +
                self.block(depth + 1, indent + "    ") for _ in range(self.random.randint(1, 2))),
            lambda: self.pick(["# comment\n", "\n", "   \n", "x = (1,\n 2)\n", "x = 1 + \\\n 2\n", "\tpass\n"])]
        return indent + (self.pick(forms)() if depth < 3 else self.simple() + "\n")

    def mutate(self, source):
        for _ in range(self.random.randint(1, 3)):
            index = self.random.randrange(len(source) + 1)
            kind = self.random.random()
            if kind < 0.35:
                source = source[:index] + source[index + 1:]
            elif kind < 0.7:
                source = source[:index] + self.pick(MUTATIONS) + source[index:]
            else:
                other = self.random.randrange(len(source) + 1)
                low, high = min(index, other), max(index, other)
                source = source[:low] + source[high:] + source[low:high]
        return source

    def program(self):
        source = "".join(self.statement() for _ in range(self.random.randint(1, 4)))
        source = self.mutate(source) if self.random.random() < 0.5 else source
        return source.rstrip("\n") if self.random.random() < 0.1 else source

    def indentation(self):
        lines = []
        for _ in range(self.random.randint(1, 8)):
            spaces = "".join(self.pick(SPACES) for _ in range(self.random.randint(0, 3)))
            lines.append(spaces + (self.pick(HEADS) if self.random.random() < 0.4 else self.pick(BODIES)) +
                         self.pick(["", " ", " # t", "\t"]))
        return self.pick(["\n", "\r\n", "\r"]).join(lines) + self.pick(["", "\n", "\n\n", " ", "\\\n"])

    def soup(self):
        return "".join(self.pick(TOKENS) + self.pick(["", " ", " "]) for _ in range(self.random.randint(1, 25)))

    def lines(self):
        """An expression in parentheses with line ends between its tokens: where each node starts."""
        words = re.findall(r"[fFrRbBuU]*(?:\"[^\"]*\"|'[^']*')|\w+|\s|[^\w\s]+", self.expression())
        return "f(x = (" + "".join(word + self.pick(["", "", "\n"]) for word in words) + "))"


LATIN_NAMES = {unicodedata.name(chr(code)) for code in range(256) if unicodedata.name(chr(code), None)}
NAMED_ESCAPE = re.compile(r"\\N\{([^}]*)\}")


def undecidable(source):
    """A `\\N{...}` name that rigor-c cannot decide (src/pyname.c knows only the Latin-1 names and the algorithmic ones)."""
    for name in NAMED_ESCAPE.findall(source):
        algorithmic = name.upper().startswith(("HANGUL SYLLABLE ", "CJK UNIFIED IDEOGRAPH-"))
        if re.fullmatch(r"[A-Za-z0-9 -]+", name) and not algorithmic and name.upper() not in LATIN_NAMES:
            return True
    return False


UNDECIDED = ['x = "\\N{BULLET}"', 'x = f"{1:\\N{BULLET}}"', "c_library(name = '\\N{GREEK SMALL LETTER ALPHA}')",
             "x = '\\N{NOT A NAME}'", "x = '\\N{LF}'", "x = '\\N{XANGUL SYLLABLE GA}'", "x = '\\N{XJK UNIFIED IDEOGRAPH-4E00}'"]


def vector(source):
    """The line of `source`: none when it holds a `\\N{...}` name rigor-c cannot decide (UNDECIDED lists such sources
    rigor-c must answer "undecided" for, UNSUPPORTED), else what Python says."""
    data = source.encode("utf-8", "surrogatepass")
    if source in UNDECIDED:
        return "%s UNSUPPORTED" % data.hex()
    if undecidable(source):
        return None
    described = pyparse_dump.describe(data)
    answer = json.dumps(described, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    return "%s OK %s" % (data.hex(), answer.encode().hex())


def main():
    if sys.version_info[:2] != (3, 12):
        sys.exit("pyparse_vectors.py: run it with CPython 3.12, the gate's Python")
    programs = Programs(random.Random(20261201))
    sources = list(SNIPPETS) + UNDECIDED
    sources += [programs.program() for _ in range(1500)]
    sources += [programs.indentation() for _ in range(400)]
    sources += [programs.soup() for _ in range(400)]
    sources += [programs.lines() for _ in range(600)]
    lines = [vector(source) for source in sources]
    sys.stdout.write("\n".join(line for line in lines if line is not None) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
