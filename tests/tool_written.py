"""Cases of `tool_cases.py` written here: command lines and odd inputs that the gate's unit tests do not reach."""

import base64
import json
import zlib

import tool_written_mutate
from tool_cases import CSCAN

ENUM = ["--symbol", "cmd", "--header", "proto/cmd.h", "--out-h", "o.h", "--out-c", "o.c"]
EMBED = ["--symbol", "blob", "--header", "pkg/blob.h", "--src", "in.bin", "--out-h", "o.h", "--out-c", "o.c"]


def case(name, args, files=None):
    return {"name": name, "args": args, "files": files or {}}


def pack_bytes(data):
    return base64.b64encode(zlib.compress(data, 9)).decode("ascii")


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


SIM_OUT = ["--out-stats", "o.json", "--out-hashes", "o.txt", "--out-verdict", "o.verdict"]
STATS = {"count": 2, "failures": [], "run_ms": 5, "salt_sha256": "s", "seeds_run": 2, "world_sha256": "w"}


def hashes(*indices):
    return "".join("%d s%d t%d e%d\n" % (index, index, index, index) for index in indices)


def sim_case(name, *shards, expect=4):
    """Shards are (stats: a dict of changes to STATS or a text, hashes, verdict)."""
    args, files = ["--expect=%s" % expect] + SIM_OUT, {}
    for index, (stats, rows, verdict) in enumerate(shards):
        text = stats if isinstance(stats, str) else json.dumps({key: value for key, value in dict(STATS, **stats).items() if value != "-"})
        files.update({"%d.stats" % index: text, "%d.hashes" % index: rows, "%d.verdict" % index: verdict})
        args += ["--shard", "%d.stats" % index, "%d.hashes" % index, "%d.verdict" % index]
    return case(name, args, files)


def sim_stats_cases():
    """One odd `stats` document beside a good one: every value the merge reads, with every kind of JSON value."""
    good = ({}, hashes(0, 1), "pass\n")
    found = []
    values = [None, True, False, 0, 2, 2.0, 2.5, -1, 10 ** 30, 1e300, "", "ab", [], [1], ["a"], [[1]], {}, {"a": 1}, {"a": {}}]
    for key in ("count", "seeds_run", "failures", "run_ms", "world_sha256", "invariants", "faults", "counters", "screens"):
        for number, value in enumerate(["-"] + values):
            found.append(sim_case("%s-%d" % (key, number), good, ({key: value}, hashes(2, 3), "pass\n")))
    rows = [{"checked": 1, "violated": 2}, {"checked": 1.5, "violated": True}, {"checked": 1}, {"checked": "1", "violated": 0}, [], 5, "x",
            {"checked": 10 ** 20, "violated": -(10 ** 25)}, {"checked": 9223372036854775807, "violated": -9223372036854775808}]
    for number, row in enumerate(rows):
        shard = ({"invariants": {"a": row, "b": rows[0]}}, hashes(2, 3), "pass\n")
        found.append(sim_case("row-%d" % number, ({"invariants": {"a": rows[0]}}, hashes(0, 1), "pass\n"), shard))
    counters = [[1, 0.1, 0.2, 0.3], [1e16, 1.0, -1e16], [1e308, 1e308, -1e308], [0.1, 10 ** 400], [10 ** 400, 0.1], [0.1, 3, 0.2, True],
                [9223372036854775807, 1], [-9223372036854775808, -1], [0.1, 10 ** 20, 0.2], ["x"], [None], [1.5, "x"], [1e16, 1, 1.0, 0.5],
                [9223372036854775807, 1, 0.1, 0.2, 0.3, 1e16, -1e16], [10 ** 20, -10 ** 20, 0.1, 0.2, 0.3], [True, 0.1, 0.2, 0.3],
                [int("9" * 4300), 1], [-int("9" * 4300), -1], [int("9" * 4300), 1, -1], [999, 1], [-1000, 1], [10 ** 30, 5 - 10 ** 30]]
    for number, numbers in enumerate(counters):
        found.append(sim_case("counters-sum-%d" % number, *[({"counters": {"n": value}}, hashes(i), "pass\n")
                                                           for i, value in enumerate(numbers)]))
    indices = [[3, 1, 2], [1, 1.0, True, 0], ["b", "a"], [1, "a"], ["a", 1], [None, 1], [[2], [1, 1]], [{}, {}], [10 ** 30, 5, -10 ** 30],
               [1.5, 1, 2], [None], [{}], [10 ** 22 + 1, 1e22, 10 ** 22, 10 ** 22 - 1], [2 ** 63, 2.0 ** 63, 2 ** 63 + 1, -2 ** 63, -2.0 ** 63, -2 ** 63 - 1],
               [10 ** 400, 1e308, float("inf"), -10 ** 400, float("-inf")], [3, float("nan"), 2, 1], [[float("nan"), 2], [float("nan"), 1], [1, 5]],
               [[1, "b"], [1, "a"], [0, 5], [1]], [n * 37 % 101 // 3 for n in range(150)], ["%d" % (n * 37 % 101) for n in range(150)], list(range(90, 0, -1))]
    for number, keys in enumerate(indices):
        failures = [{"index": key, "n": n} for n, key in enumerate(keys)]
        found.append(sim_case("failures-order-%d" % number, good, ({"failures": failures}, hashes(2, 3), "fail x\n")))
    for number, worlds in enumerate([[float("nan")] * 2, [float("nan"), 5], [10 ** 22, 1e22], [10 ** 22 + 1, 1e22], [1, True], [None, None]]):
        found.append(sim_case("worlds-%d" % number, *[({"run_ms": world}, hashes(2 * i, 2 * i + 1), "pass\n") for i, world in enumerate(worlds)]))
    for number, screens in enumerate([[float("nan")], [0, -0.0, False], [10 ** 22, 1e22, 10 ** 22 + 1], list(range(200, 0, -3))]):
        found.append(sim_case("screens-odd-%d" % number, good, ({"screens": screens}, hashes(2, 3), "pass\n")))
    for depth in (100, 9996, 9997):
        found.append(sim_case("nested-%d" % depth, good, (json.dumps(STATS)[:-1] + ", \"x\": " + "[" * depth + "]" * depth + "}", hashes(2, 3), "pass\n")))
    texts = ["", "{", "[]", "1", "\"x\"", "{}", "{} x", "\ufeff{}", "{\"failures\": [], \"failures\": 5}", "{\"a\":01}", "nul", "{\r\n\r\"a\"",
             json.dumps(STATS)[:-1] + ", \"run_ms\": NaN}", json.dumps(STATS)[:-1] + ", \"run_ms\": -Infinity, \"count\": 1, \"count\": 2}",
             json.dumps(STATS)[:-1] + ", \"screens\": [\"\\ud800\", \"\\u00e9\", \"\U0001f600\", \"a\", \"a\", \"B\"]}",
             json.dumps(STATS)[:-1] + ", \"screens\": [3, 1, 2.0, 2, true, 1e400]}", json.dumps(STATS)[:-1] + ", \"count\": 1e400}"]
    return found + [sim_case("stats-text-%d" % number, good, (text, hashes(2, 3), "pass\n")) for number, text in enumerate(texts)]


def sim_text_cases():
    good = ({}, hashes(0, 1), "pass\n")
    rows = ["", "\n", "2 a b\n", "2 a b c d\n", "2  a b\n", "2 a b c", "2 a b c\r\n3 a b c\r", "002 a b c\n2 a b c\n", "2 a b c\n3 d b c\n2 a b c\nx\n",
            "x a b c\n", " a b c\n", "-1 a b c\n", "+1 a b c\n", "2 a b c\x0b3 a x c\x0c4 a y c\x1c5 a b c\x1d6 a b c\x1e7 a b c\x858 a b c\u20289 a b c\u202910 a b c",
            "\u0662 a b c\n\U0001d7db a x c\n", "\u0662 a b c\n2 a x c\n", "\u00b2 a b c\n", "2\u00b2 a b c\n", "\u2460" * 250 + " a b c\n", "\u00bd a b c\n",
            "9" * 4301 + "\u00b2 a b c\n", "\u0660\u0662 a b c\n", "2\ta\tb\tc\n", "0 x y z\n1 y z x\n", "9" * 30 + " a b c\n3 a d c\n", "9" * 4301 + " a b c\n", "2 '\u00e9 \x01 \"\n3\n", "2 \u00e9 \U0001f600 \x00\n"]
    verdicts = ["", "pass", "pass extra\n", "passed\n", "fail\n", "fail x y\n", "\u2003pass\u2003\n", "\x1cfail\u3000r\u00e9gle\x85z", "PASS\n", "fail pass\n"]
    found = [sim_case("hashes-%d" % number, good, ({}, text, "pass\n")) for number, text in enumerate(rows)]
    found += [sim_case("verdict-%d" % number, good, ({}, hashes(2, 3), text)) for number, text in enumerate(verdicts)]
    found += [sim_case("expect-%d" % number, good, ({}, hashes(2, 3), "pass\n"), expect=value)
              for number, value in enumerate([0, -1, 3, 5, "004", 10 ** 30, -10 ** 30, "x", "4.0"])]
    other = [("missing", ["--shard", "0.stats", "no", "0.verdict"]), ("two-files", ["--shard", "0.stats", "0.hashes"]),
             ("options-as-files", ["--shard", "--expect", "--shard", "-x"]), ("separator-in-files", ["--shard", "a", "--", "b"]),
             ("directory", ["--shard", "0.stats", "dir", "0.verdict"]), ("out-missing", ["--out-hashes", "none/x"])]
    first = sim_case("base", good)
    files = dict(first["files"], **{"dir/": None})
    found += [case("files-" + name, first["args"] + args, files) for name, args in other]
    bad = {"zlib": pack_bytes(b"pass\n\xff\xfe")}
    found += [case("not-utf-8-%d" % index, first["args"], dict(first["files"], **{name: bad})) for index, name in enumerate(sorted(first["files"]))]
    return found + sim_compare_cases(rows)


def sim_compare_cases(rows):
    ten = hashes(*range(10))
    found = [case("compare-arguments-%d" % count, ["compare"] + ["a"] * count, {"a": ten}) for count in range(4)]
    texts = rows + [ten, ten.replace("t3", "x3"), ten.replace("s9", "x9\u00e9"), hashes(*range(9)), hashes(*range(12)), ten.replace("0 s0", "00 s0")]
    found += [case("compare-%d" % index, ["compare", "a", "b"], {"a": ten, "b": text}) for index, text in enumerate(texts)]
    return found + [case("compare-first-bad", ["compare", "a", "b"], {"a": "x", "b": "y"}), case("compare-missing", ["compare", "a", "no\udcff"], {"a": ten}),
                    case("compare-not-utf-8", ["compare", "a", "b"], {"a": ten, "b": {"zlib": pack_bytes(b"0 a \xc3")}})]


def sim_cases():
    return sim_stats_cases() + sim_text_cases()


PO = ["--cscan", CSCAN, "--product-cell", "product", "--product-root", "./product", "--symbol", "lk_cat", "--langs", "bg,en", "--source-lang",
      "en", "--header", "cat/m.h", "--runtime-header", "i18n/i18n.h", "--out-h", "o.h", "--out-c", "o.c"]
PO_FILES = {"product/a.pot": 'msgid "Hello {0}"\nmsgstr ""\n', "product/a.bg.po": 'msgid "Hello {0}"\nmsgstr "\u0417\u0434\u0440\u0430\u0432\u0435\u0439 {0}"\n'}
PO_GOOD = PO + ["--pot", "product/a.pot", "--po", "bg", "product/a.bg.po"]


def po_text_cases():
    """One odd template file each, read as the pot of a catalog of one language."""
    texts = ["", "\n\n", "x", 'msgid"a"\n', 'msgid  "a"\nmsgstr\t"b"\n', 'msgid "a"\nmsgstr "b"\n"c"\n"d" x\n', 'msgid "a"\r\nmsgstr ""\r\n', '\tmsgid "a"\t\n msgstr "" \n',
             '\u00a0msgid "a"\nmsgstr ""\n', 'msgid \u2003"a"\u00a0\nmsgstr ""\n', 'msgid "a"\nmsgid "b"\nmsgstr ""\n', 'msgstr "a"\n', '"a"\n', 'msgid ""\n"a"\n"b"\nmsgstr ""\n',
             'msgid "a"\nmsgstr ""\nmsgstr ""\n', 'msgid "a\nmsgstr ""\n', 'msgid "\nmsgstr ""\n', 'msgid a"\nmsgstr ""\n', 'msgid "a"b"\nmsgstr ""\n', 'msgid "a\\"\nmsgstr ""\n', 'msgid "a\\x\u00e9"\nmsgstr ""\n',
             'msgid "a\\\u00e9b"\nmsgstr ""\n', 'msgid "a\\\U0001f600"\nmsgstr ""\n', 'msgid "\\\\\\"\\n\\t?"\nmsgstr ""\n', 'msgctxt "x"\n', 'msgctxtual\n', 'msgid_plural "x"\n', 'msgid_plurals[x y\n', 'msgstr[0] "x"\n',
             '#, fuzzy\n', '#,fuzzy\n', '#, c-format, \u2003fuzzy\u3000 ,x\n', '#, fuzzyx\n', '#,\n', '#fuzzy\n', '# , fuzzy\n', '#~ msgid "a"\n', "x" * 60 + "\n", "\u00e9" * 60 + "\n", 'x\\y"z\tq\n',
             'msgid "a"\nmsgstr ""\nx "\n', 'msgid ""\nmsgstr ""\n', 'msgid ""\nmsgstr ""\nmsgid ""\nmsgstr ""\n', 'msgid "a"\nmsgstr ""\nmsgid "a"\nmsgstr "c"\n', 'msgid "a\x00b"\nmsgstr ""\n',
             'msgid "a"\nmsgstr ""\nmsgid "b"\n', 'MSGID "a"\n', 'msgid\n', 'msgid "..."\nmsgstr ""\n', 'msgid "1 a"\nmsgstr ""\n', 'msgid "\u00e9a\u00e9"\nmsgstr ""\n', 'msgid "%s!b"\nmsgstr ""\n' % ("a" * 47),
             'msgid "%s"\nmsgstr ""\n' % ("1" * 60), 'msgid "a b"\nmsgstr ""\nmsgid "a  b"\nmsgstr ""\n', 'msgid "_count"\nmsgstr ""\n', 'msgid "count"\nmsgstr ""\n']
    templates = ["{0}{1}{2}", "{1}", "{0}{2}", "{0}{0}", "{{0}}", "{", "}", "{}", "{a}", "{0", "{00}", "{0}}", "{{0}", "a\u00e9{x", "\U0001f600}", "{\u0660}", "{9}{8}{7}{6}{5}{4}{3}{2}{1}{0}", "{{{0}}}"]
    texts += ['msgid "a%s"\nmsgstr ""\n' % template for template in templates]
    charsets = ["UTF-8", "utf-8", "Utf-8;x", "latin1", "", ";", " UTF-8", "UTF-8\u2003x", "utf-8x", "\u00e9", "UTF-8\\ncontent-type: charset=x", "\"", "x charset=UTF-8"]
    texts += ['msgid ""\nmsgstr "A: b\\nContent-Type: text/plain; charset=%s\\n"\nmsgid "a"\nmsgstr ""\n' % charset for charset in charsets]
    texts += ['msgid ""\nmsgstr "%s"\nmsgid "a"\nmsgstr ""\n' % line for line in
              ["CONTENT-TYPE: CHARSET=x", " Content-Type: charset=x", "Content-Type: char\u017fet=x", "Content-Type: CHAR\u017fET=utf-8", "Content-Type: charset= charset=x", "Content-Type:charset=charset=y", "X-Content-Type: charset=x"]]
    args = [word if word != "bg,en" else "en" for word in PO] + ["--pot", "f.pot"]
    found = [case("text-%d" % number, args, {"f.pot": text}) for number, text in enumerate(texts)]
    blobs = [b"\xff", b"a\n\n\xc3\nb", b'msgid "a\xed\xa0\x80"\n', b"\n\xf0\x9f\x98", b"x\n\xc3"]
    return found + [case("not-utf-8-%d" % number, args, {"f.pot": {"zlib": pack_bytes(blob)}}) for number, blob in enumerate(blobs)]


def po_translation_cases():
    pot = 'msgid "a {0}"\nmsgstr ""\nmsgid "b {0} {0} {1}"\nmsgstr ""\n'
    good = {"a {0}": "x {0}", "b {0} {0} {1}": "{1}{0}"}

    def po(changes):
        return "".join('msgid "%s"\nmsgstr "%s"\n' % item for item in dict(good, **changes).items() if item[1] is not None)
    changes = [{}, {"a {0}": ""}, {"a {0}": None}, {"a {0}": "x"}, {"a {0}": "{0}{0}"}, {"a {0}": "{1}"}, {"a {0}": "{0}{1}"}, {"a {0}": "{"}, {"b {0} {0} {1}": "{0}{1}{1}"},
               {"b {0} {0} {1}": "{0}{0}{0}{1}"}, {"b {0} {0} {1}": "{1}"}, {"c": "d"}, {"": "Content-Type: charset=x"}, {"": "x"}]
    found = [case("translation-%d" % number, PO_GOOD, {"product/a.pot": pot, "product/a.bg.po": po(change)}) for number, change in enumerate(changes)]
    second = ["--pot", "product/b.pot", "--po", "bg", "product/b.bg.po"]
    for number, change in enumerate(changes[:1] + [{"a {0}": "y {0}"}, {"b {0} {0} {1}": "{0}{1}"}]):
        files = {"product/a.pot": pot, "product/a.bg.po": po({}), "product/b.pot": pot, "product/b.bg.po": po(change)}
        found.append(case("two-pots-%d" % number, PO_GOOD + second, files))
    three = [word if word != "bg,en" else "z,en,bg,a" for word in PO_GOOD + second]
    others = ["--po", "z", "z1", "--po", "a", "a1", "--po", "a", "a2", "--po", "z", "z2"]
    files = {"product/a.pot": pot, "product/a.bg.po": po({}), "product/b.pot": pot, "product/b.bg.po": po({}), "z1": po({}), "a1": po({}), "a2": po({"a {0}": "1{0}"}), "z2": po({"a {0}": "2{0}"})}
    return found + [case("four-languages", three + others, files), case("four-languages-same", three + others, dict(files, a2=po({}), z2=po({})))]


def po_command_cases():
    clash = {"product/a.pot": 'msgid "a b"\nmsgstr ""\nmsgid "a-b"\nmsgstr ""\nmsgid "c"\nmsgstr ""\n', "product/a.bg.po": 'msgid "a b"\nmsgstr "1"\nmsgid "a-b"\nmsgstr "2"\nmsgid "c"\nmsgstr "3"\n'}
    names = [["a b", "X"], ["a b", "A_B"], ["a b", ""], ["a b", "1X"], ["a b", "x"], ["a b", "X" * 48], ["a b", "X" * 49], ["a b", "_COUNT"], ["a b", "C"], ["nope", "X"], ["c", "X"],
             ["a b", "X\n"], ["a b", "\u00e9"], ["--pot", "X"], ["-x", "X"], ["a \"b\"\n\t\\", "X"], ["a\udcff", "X"]]
    found = [case("name-%d" % number, PO_GOOD + ["--name"] + name, clash) for number, name in enumerate(names)]
    found += [case("name-twice", PO_GOOD + ["--name", "a b", "BAD!", "--name", "a b", "GOOD"], clash), case("names-both", PO_GOOD + ["--name", "a b", "P", "--name", "a-b", "Q"], clash),
              case("names-sorted", PO_GOOD + ["--name", "zz", "P", "--name", "yy", "Q"], clash)]
    changes = [("--symbol", "1x"), ("--symbol", ""), ("--symbol", "a\n\"b"), ("--langs", "bg"), ("--langs", "bg,en,bg"), ("--langs", ""), ("--langs", "bg,en,"), ("--langs", "en"), ("--langs", "bg,en,fr,\u00e9"),
               ("--langs", ",".join(["bg", "en"] + ["l%d" % n for n in range(254)])), ("--source-lang", "fr"), ("--source-lang", "bg"), ("--header", "../x"), ("--header", "a \"b\".h"), ("--runtime-header", ""),
               ("--product-cell", ""), ("--product-cell", "other"), ("--product-root", "."), ("--product-root", "product"), ("--product-root", "./a/product"), ("--product-root", ""), ("--product-root", "/w/product"),
               ("--out-h", "none/o.h"), ("--out-c", "none/o.c")]
    found += [case("changed-%d" % number, PO_GOOD + list(change), PO_FILES) for number, change in enumerate(changes)]
    files = ["no.pot", "product/no.pot", "product", "product/", "product/../product/a.pot", "product/../x", "product/buck-out/x", "./product/no.pot", "/no", "product/no\udcff.pot", "productx/no.pot", "", "product//a.pot"]
    found += [case("pot-%d" % number, PO_GOOD + ["--pot", name], PO_FILES) for number, name in enumerate(files)]
    found += [case("po-%d" % number, PO_GOOD + ["--po", "bg", name], PO_FILES) for number, name in enumerate(files)]
    languages = [("--langs", "b\u00e9,en"), ("--langs", "b\u00e9\U0001f600,en"), ("--langs", "b g,en"), ("--langs", "b\udcff,en")]
    for number, change in enumerate(languages):
        name = change[1][:-3]
        found.append(case("language-%d" % number, PO + list(change) + ["--pot", "product/a.pot", "--po", name, "product/a.bg.po"], PO_FILES))
    return found + [case("no-pot", PO, PO_FILES), case("no-po", PO + ["--pot", "product/a.pot"], PO_FILES)]


def po_cases():
    shared = [dict(each, files=dict(PO_FILES, **each["files"])) for each in command_lines(PO_GOOD, [])]
    return shared + po_text_cases() + po_translation_cases() + po_command_cases()


def pem(label, *lines, end=None):
    return "-----BEGIN %s-----\n%s-----END %s-----\n" % (label, "".join(line + "\n" for line in lines), end or label)


def pem_cases():
    """No key is in here: a block is any base64."""
    cert, key = pem("CERTIFICATE", "QUJD", "REVGRw=="), pem("PRIVATE KEY", "a+/b")
    texts = {
        "one-block": cert, "two-blocks": cert + key, "note-first": "# a throwaway key\n" + key, "note-between": cert + "# two\n#\n" + key,
        "note-without-end": cert + "# last", "note-inside": "-----BEGIN CERTIFICATE-----\n# x\nQUJD\n-----END CERTIFICATE-----\n",
        "empty": "", "only-a-note": "# x\n", "blank-line": cert + "\n" + key, "words": "hello\n", "words-after": cert + "x\n", "no-line-end": cert[:-1],
        "other-end": pem("CERTIFICATE", "QUJD", end="PRIVATE KEY"), "no-lines": pem("CERTIFICATE"), "empty-line": pem("CERTIFICATE", "QUJD", ""),
        "odd-byte": pem("CERTIFICATE", "QU-D"), "windows": cert.replace("\n", "\r\n"), "lower-label": pem("certificate", "QUJD"), "no-label": pem("", "QUJD"),
        "other-label": pem("PUBLIC KEY", "QUJD"), "other-label-second": cert + pem("RSA PRIVATE KEY", "QUJD"), "space-label": pem(" ", "QUJD"),
        "other-label-then-words": pem("PUBLIC KEY", "QUJD") + "x\n", "cut": cert[:30], "space-before": " " + cert, "note-with-return": "# a\r" + cert,
        "note-with-form-feed": "# a\f# b\n" + cert, "note-with-vertical-tab": "# a\v# b\x1c# c\n" + cert, "note-with-both": "# a\r\n" + cert,
    }
    cases = [case(name, ["out.h", "x.pem"], {"x.pem": text}) for name, text in texts.items()]
    for name in ("a.b.pem", "a_1.pem", "A.pem", "a-b.pem", "a..pem", ".pem", "a.PEM", "a.pem.txt", "pem", "a b.pem", "a'.pem"):
        cases.append(case("name-" + name, ["out.h", name], {name: cert}))
    return cases + [
        case("sorted-by-name", ["out.h", "z/a.pem", "b.pem", "a/c.pem", "a_.pem", "a.b.pem"],
             {"z/a.pem": cert, "b.pem": key, "a/c.pem": cert, "a_.pem": key, "a.b.pem": key}),
        case("same-name", ["out.h", "z/a.pem", "b/a.pem"], {"z/a.pem": cert, "b/a.pem": key}),
        case("no-arguments", []), case("no-files", ["out.h"]), case("file-missing", ["out.h", "x.pem"]),
        case("second-file-bad", ["out.h", "a.pem", "b.pem"], {"a.pem": cert, "b.pem": "x"}),
        case("out-directory-missing", ["none/out.h", "x.pem"], {"x.pem": cert}), case("out-is-there", ["out.h", "x.pem"], {"x.pem": cert, "out.h": "old"}),
    ]


def rename_cases():
    def facts(*units, kind="c_third_party"):
        return json.dumps({"kind": kind, "units": [{"defined": list(unit)} for unit in units]})
    texts = {
        "two-units": facts(["b", "a"], ["c", "a"]), "one": facts(["ssl_read"]), "empty-unit": facts([], ["x"]), "order": facts(["a_", "a", "aB", "ab", "B", "_z", "a1"]),
        "no-units": facts(), "no-symbols": facts([], []), "other-kind": facts(["a"], kind="c_library"), "no-kind": "{}", "torn": '{"kind":', "nothing": "",
        "other-letters": facts(["a", "caf\u00e9"]), "more-members": '{"kind": "c_third_party", "x": 1, "units": [{"defined": ["a"], "undefined": ["b"]}]}',
    }
    cases = [case(name, ["in.json", "out.map", "out.h"], {"in.json": text}) for name, text in texts.items()]
    good = {"in.json": facts(["a"])}
    return cases + [case("facts-missing", ["in.json", "out.map", "out.h"]), case("map-directory-missing", ["in.json", "none/out.map", "out.h"], good),
                    case("header-directory-missing", ["in.json", "out.map", "none/out.h"], good)]


WRITTEN = {"bin2c": embed_cases, "enum2c": enum_cases, "pem2c": pem_cases, "po2c": po_cases, "rename_map": rename_cases, "sim_merge": sim_cases, **tool_written_mutate.WRITTEN}


def cases(tool):
    return WRITTEN[tool]()
