"""Requests for tests/scan/probe.py: hand-written ones and random texts over the characters the scanners look at."""

PIECES = """
# %: ??= ?? ??/ \\ " ' < > ( ) [ ] { } ; , = * & -> . : ? ! ~ + - / | ^ _ $ /* */ // <% %> <: :> %:%: ## 0 1 0x1p+3 .5e-2 1e
error warning include include_next import embed __include_macros pragma GCC clang dependency define undef ifndef if defined
__has_include __has_include_next __has_embed __has_ L u8 u U enum struct union typedef static extern const void int char
sizeof _Alignof __attribute__ asm x y name rigor_require return a.h sys/b.h "c" '"' 'x' 42 "un
""".split()
BLANKS = [" ", " ", " ", "\t", "\n", "\n", "\n", "\r", "\r\n", "\f", "\v", "\x00", "᠎", " ", " ", "　", "\x1c",
          "\x85", " ", "\\\n", "\\ \n", "\\\t\v\r\n", "??/\n", "\\u0020", "\\U0000003d", "\\u{20}", "\\N{SPACE}", "\\u{a#b",
          "\\u00", "é", "٠", "中", "�", "\U0001f600", "﻿"]
HASH = "0123456789abcdef"
SEGMENTS = ["buck-out", "v2", "gen", "art", "gate", "root", "product", "third_party", "mbedtls", "rt", "__require__", HASH, "..", ".", "",
            "buck-headers", "a.c", "core", HASH + "\n", HASH.upper(), "é"]
CELLS = ["root", "product", "gate", ""]
ROOTS = [".", "./product", "product", "./root", "", "./", "./other", "product/", "/product"]
BASES = ["", "/work/tree", "/", "/work/buck-out/v2"]
TARGETS = ["rt:require", "rt:conv", "ctest:ctest", "ctest:perf", "third_party/lvgl:lvgl", "third_party/mbedtls:mbedtls",
           "third_party/tls_peer:tls_peer", "ctest:x", "core:core", "", "//rt:require"]

FIXED_TEXTS = [
    "", "﻿#error a /* b\n", "#error/*\n", "#errorx /* b */\n", "#warning$ /* b */ c\n", "# /* x */ error \"a /* b\n",
    "#include <a/*b> c */ d\n", "#include </*>\n*/\n", "#include_next </*> x\n", "#if __has_include(</*a>)\n",
    "x__has_include (</*a> */ b\n", "#pragma GCC dependency </*> x\n", "#pragmaclang dependency<//>\n", "/*", "a /* b\n\n", "/*/ a */ b",
    "// a \\\n b\nc", "'\\\n'x", "\"a\\\"b\" \"\\", "'a\n'b'", "??=include <a//b>\n", "%:define A\n", "# 1 \"a.c\" 1\n", "# 1 \"a\"\n",
    "#\\u0020define X\n", "\\N{NO-BREAK SPACE}#if 0\n", "#define X\n", "\x00# 12\n", "a\\ \t\n#b\n", "\\\\\n\n", "??/\n??/??/\n",
    "#define F(a, b) a ## b c\n", "#define F(a\n", "#define int x\n#undef y z\n#elif defined(Q)\n", "typedef struct { int a; } t, *u;\n",
    "enum e { A, B = (1, 2), C };\nint f(int p, int (*g)(int q), char b[N]);\n", "int x[sizeof(y)], z __attribute__((m(n)));\n",
    "static inline int g(void) { int l = K; return l; }\n",
]
FIXED_MACROS = ["", " 1", " x + 1", " + 1", " <", " ,", " (a)", "(a) ((a) + 1)", "(a) (a) + 1", "(a) (a) (b)", "(a", "(a)", "(a) ((a)", " {", " a;",
                " if", " #a", " a ## b", " (a]", " [a]", " \"if\"", " -1", " !x", " x ->", " x)", " )(", " a %: b", " 'a'"]


DIRECTIVES = ["error", "warning", "include", "include_next", "import", "embed", "__include_macros", "pragma GCC dependency",
              "pragma\tclang dependency", "if __has_include (", "define x", "undef x", "pragma", "12"]


def directive_start(random_source):
    """The start of a directive line, with the white space clang allows there (and some it does not)."""
    blanks = ["".join(random_source.choice(BLANKS) for _ in range(random_source.randrange(3))) for _ in range(3)]
    marks = random_source.choice(["#", "#", "#", "%:", "??="])
    return blanks[0] + marks + blanks[1] + random_source.choice(DIRECTIVES) + blanks[2] + random_source.choice(["", "<", "/*", "//", '"'])


def text_of(random_source, count):
    words = []
    for _ in range(random_source.randrange(1, count)):
        if random_source.random() < 0.1:
            words.append("\n" + directive_start(random_source))
        words.append(random_source.choice(PIECES))
        if random_source.random() < 0.7:
            words.append(random_source.choice(BLANKS))
    return "".join(words)


def path_of(random_source):
    if random_source.random() < 0.6:
        start = random_source.choice(["buck-out/v2/", "/work/tree/buck-out/v2/", "./buck-out//v2/", "x/buck-out/v2/"])
        start += random_source.choice(["gen", "art", "tmp"]) + "/" + random_source.choice(["root", "product", "gate"]) + "/"
    else:
        start = random_source.choice(["", "/", "//", "/work/tree/", "product/", "product/../"])
    return start + "/".join(random_source.choice(SEGMENTS) for _ in range(random_source.randrange(0, 6)))


def path_request(random_source):
    return {"probe": "path", "path": path_of(random_source), "cell": random_source.choice(CELLS[:3]),
            "base": random_source.choice(BASES), "gate_markers": ["/root/rt/__require__/", "/product/core/"],
            "vendor_markers": random_source.choice([["/art/gate/third_party/"], ["/gen/", "/art/root/third_party/mbedtls/"], []])}


def relative_request(random_source):
    return {"probe": "relative", "path": path_of(random_source), "cell": random_source.choice(CELLS + ["product"] * 8),
            "root": random_source.choice(ROOTS + [".", "./product", "product"] * 3), "base": random_source.choice(BASES)}


def label_request(random_source):
    cell = random_source.choice(["", "gate", "root", "product"])
    return {"probe": "label", "label": cell + random_source.choice(["//", "//", "//", ""]) + random_source.choice(TARGETS),
            "gate": random_source.choice(CELLS), "product": random_source.choice(CELLS)}


def fixed():
    for text in FIXED_TEXTS:
        for probe in ("lex", "refusals", "header"):
            yield {"probe": probe, "text": text}
    for text in FIXED_MACROS:
        yield {"probe": "macro", "text": text}


def generated(random_source, count):
    for index in range(count):
        kind = index % 8
        if kind < 3:
            yield {"probe": ("lex", "refusals", "header")[kind], "text": text_of(random_source, 30)}
        elif kind == 3:
            yield {"probe": "macro", "text": random_source.choice(["", " ", "(a, b)"]) + text_of(random_source, 8)}
        elif kind == 4:
            yield label_request(random_source)
        elif kind == 5:
            yield relative_request(random_source)
        else:
            yield path_request(random_source)
