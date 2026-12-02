"""Cases of `tool_cases.py` written here: command lines and odd inputs that the gate's unit tests do not reach."""

ENUM = ["--symbol", "cmd", "--header", "proto/cmd.h", "--out-h", "o.h", "--out-c", "o.c"]
EMBED = ["--symbol", "blob", "--header", "pkg/blob.h", "--src", "in.bin", "--out-h", "o.h", "--out-c", "o.c"]


def case(name, args, files=None):
    return {"name": name, "args": args, "files": files or {}}


def command_lines(good, extra):
    """How argparse reads a command line: what both tools share."""
    return [
        case("no-arguments", []),
        case("one-missing", good[2:]),
        case("unknown-option", good + ["--nope"]),
        case("unknown-words", good + ["x", "--nope=1", "y z", "-q r"]),
        case("abbreviated", good + ["--sym", "x"]),
        case("no-value", good + ["--symbol"]),
        case("option-as-value", good + ["--symbol", "--header"]),
        case("unknown-option-as-value", good + ["--symbol", "-x"]),
        case("dash-as-value", good + ["--symbol", "-"]),
        case("number-as-value", good + ["--symbol", "-5"]),
        case("other-digits-as-value", good + ["--symbol", "-\u0663\U0001d7d7.\u0969"]),
        case("superscript-as-value", good + ["--symbol", "-\u00b2"]),
        case("fraction-as-value", good + ["--symbol", "-.5"]),
        case("not-a-number-as-value", good + ["--symbol", "-5."]),
        case("space-in-value", good + ["--symbol", "-x y"]),
        case("separator-as-value", good + ["--symbol", "--"]),
        case("separator-then-words", good + ["--", "a", "--symbol", "b"]),
        case("separator-alone", good + ["--"]),
        case("last-one-wins", good + ["--symbol", "other"]),
        case("attached-empty", good + ["--symbol="]),
        case("attached-equals", good + ["--symbol=a=b"]),
        case("help-with-value", good + ["--help=x"]),
        case("short-help-with-value", good + ["-h=x"]),
        case("short-help-twice-with-value", good + ["-hh=x"]),
        case("short-help-twice-with-dash", good + ["-hh-h"]),
        case("invalid-utf-8", good + ["--symbol", "a\udcffé \U0001f600"]),
        case("quotes", good + ["--symbol", "it's \"x\"\\\n\t\x01"]),
        case("out-directory-missing", good + ["--out-c", "none/o.c"]),
        case("out-is-a-directory", good + ["--out-h", "dir"], {"dir/": None}),
    ] + extra


def embed_cases():
    data = {"in.bin": "hello"}
    good = EMBED + ["--max-bytes", "100"]
    limits = ["0", "-1", "+5", " 7 ", "1_0", "1__0", "_1", "1_", "x", "", "5.0", "0x10", "16777216", "16777217", "007",
              "99999999999999999999999", "-0", "- 1", "\u0665", "\U0001d7ce\U0001d7d9_\uff12", "\u00b2", "\u00a0\u20287\u0085", "\x1c5",
              "5\x1f", "\x1c\u0665", "\x0b\x0c5\r", "-\u00a05", "9" * 4300, "9" * 4301, "0" * 4301, "4"]
    extra = [case("limit-%s" % limit[:24], EMBED + ["--max-bytes=" + limit], data) for limit in limits]
    extra += [
        case("nul-with-value", good + ["--nul=1"], data),
        case("nul-twice", good + ["--nul", "--nul"], data),
        case("source-is-a-link", good, {"in.bin": {"link": "real"}, "real": "abc"}),
        case("source-is-a-loop", good, {"in.bin": {"link": "in.bin"}}),
        case("source-under-a-file", good + ["--src", "in.bin/x"], data),
        case("source-name-invalid", good + ["--src", "no\udcffneé"], data),
        case("source-empty-name", good + ["--src", ""], data),
        case("header-absolute", good + ["--header", "/a/b.h"], data),
        case("header-dots", good + ["--header", "a/..b/...h"], data),
        case("header-parent-last", good + ["--header", "a/.."], data),
        case("header-newline", good + ["--header", "a.h\n"], data),
        case("symbol-newline", good + ["--symbol", "a\n"], data),
        case("reserved-c11", good + ["--symbol", "_Bool"], data),
    ]
    cases = command_lines(good, extra)
    return [dict(each, files=dict(data, **each["files"])) for each in cases]


def enum_cases():
    good = ENUM + ["--value", "A=1", "--value", "B=2"]
    values = ["A", "=", "A=", "=1", "A=01", "A=0", "A=-1", "A=+1", "A=1_0", "A=2147483647", "A=2147483648", "A=4294967296",
              "A=99999999999999999999999999", "A=" + "9" * 4301, "A=1=2", "A b=1", "_A=1", "raw=1", "out=1", "NULL=1", "cmd=1",
              "cmd_decode=1", "A=1\n", "é=1", "A=١", "A\n=1", "", "cmd_decoder=3", "raws=1"]
    extra = [case("value-%d" % index, ENUM + ["--value=" + value]) for index, value in enumerate(values)]
    symbols = ["str", "strx", "str_x", "strX", "mem", "memo", "is", "isA", "isa", "to", "tok", "E", "E_", "E1", "EA", "Ea", "raw",
               "out", "x" * 24, "x" * 25, "NULL", "_Generic"]
    extra += [case("symbol-%s" % symbol, good + ["--symbol", symbol]) for symbol in symbols]
    extra += [
        case("name-twice", good + ["--value", "A=3"]),
        case("number-twice", good + ["--value", "C=2"]),
        case("both-twice", good + ["--value", "B=1"]),
        case("no-value-at-all", ENUM),
        case("most-values", ENUM + ["--value=V%d=%d" % (n, n * 3) for n in range(4096)]),
        case("too-many-values", ENUM + ["--value=V%d=%d" % (n, n) for n in range(4097)]),
        case("header-absolute", good + ["--header", "/a/b.h"]),
        case("header-parent", good + ["--header", "a/../b.h"]),
        case("header-long", good + ["--header", "a/" * 400 + "b.h"]),
    ]
    return command_lines(good, extra)


WRITTEN = {"bin2c": embed_cases, "enum2c": enum_cases}


def cases(tool):
    return WRITTEN[tool]()
