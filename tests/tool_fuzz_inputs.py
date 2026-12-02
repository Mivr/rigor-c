"""Random inputs for `tool_fuzz.py`: command lines and files near the interesting ones, most of them almost valid."""

import json

import tool_fuzz_mutate
from tool_cases import CSCAN, pack

NAMES = ["a", "cmd", "CMD_PING", "x1", "strx", "str", "E9", "int", "raw", "_x", "9a", "a b", "a-b", "", "é", "\udcff", "a" * 24,
         "a" * 25, "a" * 63, "a" * 64, "memo", "isX", "cmd_decode", "bool", "NULL", " ", "a\n", "'", "\"'"]
HEADERS = ["pkg/a.h", "a.h", "/a.h", "a/../b.h", "..", "a b", "", "a/..b", "a+-_.h", "Ж.h", "a\\b", "a/" * 40 + "b.h"]
NUMBERS = ["0", "1", "2", "7", "100", "2147483647", "2147483648", "00", "01", "-1", "+1", "1_0", " 1", "x", "", "16777216",
           "16777217", "123456789012345678901234567890", "\u0665", "\x1c5", "\u00a05", "\uff11_\u0660"]
NOISE = ["--", "-x", "--nope", "-5", "-5.5", "x y", "-x y", "--symbol", "--symbol=z", "-", "", "-h=1", "-hh=1", "-\u0663"]


def pick(rng, usual, odd, chance=0.85):
    return rng.choice(usual) if rng.random() < chance else rng.choice(odd)


def noisy(rng, args):
    """ARGS, sometimes with a word dropped, repeated, moved or added."""
    args = list(args)
    while rng.random() < 0.12 and args:
        place = rng.randrange(len(args))
        change = rng.randrange(4)
        if change == 0:
            del args[place]
        elif change == 1:
            args.insert(place, rng.choice(args))
        elif change == 2:
            args.insert(place, rng.choice(NOISE))
        else:
            other = rng.randrange(len(args))
            args[place], args[other] = args[other], args[place]
    return args


def random_bytes(rng, most):
    return bytes(rng.randrange(256) for _ in range(rng.choice([0, 1, 2, 15, 16, 17, 31, 32, 33, rng.randrange(most)])))


def bin2c_input(rng):
    args = ["--symbol", pick(rng, NAMES[:4], NAMES), "--max-bytes", pick(rng, ["100", "300", "16777216"], NUMBERS),
            "--header", pick(rng, HEADERS[:2], HEADERS), "--src", pick(rng, ["in.bin"], ["in.bin", "no", "dir", "", "dir/x"]),
            "--out-h", "o.h", "--out-c", pick(rng, ["o.c"], ["o.c", "dir", "none/o.c", "o.h"], 0.97)] + ["--nul"] * rng.randrange(2)
    return noisy(rng, args), {"in.bin": pack(random_bytes(rng, 400)), "dir/": None}


def enum2c_input(rng):
    args = ["--symbol", pick(rng, ["cmd", "Cmd", "state_x"], NAMES), "--header", pick(rng, HEADERS[:2], HEADERS)]
    for index in range(rng.choice([0, 1, 2, 3, 5, 20])):
        name = pick(rng, ["V%d" % index, "v_%d" % index], NAMES, 0.96)
        value = pick(rng, [str(index), str(index * 7), str(2147483647 - index)], NUMBERS, 0.96)
        args += ["--value", pick(rng, ["%s=%s" % (name, value)], [name, "=" + value, "%s==%s" % (name, value)], 0.98)]
    return noisy(rng, args + ["--out-h", "o.h", "--out-c", "o.c"]), {}


ODD_VALUES = [None, True, False, 0, 1, 1.0, 2.5, -1, 10 ** 25, "", "ab", [], [1], ["b", "a"], [[1]], {}, {"a": 1}, {"a": {"checked": 1}}, 0.1, 1e16]


def number(rng):
    return pick(rng, [0, 1, 2, 3, 50], [0.1, 0.2, 1e16, True, 10 ** 22, -(10 ** 22), 9223372036854775807, -9223372036854775808, "x", None], 0.97)


def sum_table(rng, fields):
    return {rng.choice("abcde") * rng.randrange(1, 3): {field: number(rng) for field in fields} for _ in range(rng.randrange(5))}


def sim_stats(rng, first, count):
    failures = [{"index": pick(rng, [first + n, rng.randrange(20)], [1.5, "x", None, True, 10 ** 22], 0.97), "rule": "sim-crash"}
                for n in range(rng.choice([0, 0, 0, 1, 2, 5]))]
    stats = {"count": count, "failures": failures, "first": first, "run_ms": pick(rng, [5], [5.0, 6, "5", None, [5]], 0.97),
             "salt_sha256": "s", "seeds_run": pick(rng, [count], [count - 1, 0, float(count)], 0.95), "world_sha256": pick(rng, ["w"], ["x"], 0.97)}
    extras = {"invariants": lambda: sum_table(rng, ("checked", "violated")), "faults": lambda: sum_table(rng, ("fired", "observed")),
              "counters": lambda: {rng.choice("abcde\u00e9"): number(rng) for _ in range(rng.randrange(6))},
              "screens": lambda: [pick(rng, ["open", "welcome", "\u00e9", "a b"], ODD_VALUES, 0.97) for _ in range(rng.randrange(6))]}
    stats.update((key, make()) for key, make in extras.items() if rng.random() < 0.4)
    if rng.random() < 0.06:
        stats[rng.choice(sorted(stats))] = rng.choice(ODD_VALUES)
    if rng.random() < 0.03:
        del stats[rng.choice(sorted(stats))]
    return json.dumps(stats, ensure_ascii=rng.random() < 0.5)


def sim_rows(rng, first, count):
    lines = ["%d s%d t%d e%d" % (index, index, pick(rng, [index], [0, 1], 0.95), index) for index in range(first, first + count)]
    return pick(rng, ["\n"], ["\r\n", "\r", "\x0b", "\x85", "\u2028", " \n"], 0.96).join(lines) + "\n" * (rng.random() < 0.95)


def cut(rng, text, chance):
    """TEXT as bytes, sometimes with a byte changed, dropped or doubled."""
    data = bytearray(text.encode("utf-8", "surrogateescape"))
    while data and rng.random() < chance:
        place = rng.randrange(len(data))
        data[place:place + rng.randrange(2)] = rng.choice([b"", b"\xff", b"\0", b" ", b"\n", b"\r", b'"', b"{", b"]", b"9", b"\xc3\xa9", b"\\",
                                                          bytes([rng.randrange(256)]), bytes(data[place:place + 5]) * 2])
    return pack(bytes(data))


def sim_merge_input(rng):
    if rng.random() < 0.25:
        rows = sim_rows(rng, 0, 10)
        return noisy(rng, ["compare", "a", "b"]), {"a": cut(rng, rows, 0.1), "b": cut(rng, rng.choice([rows, sim_rows(rng, 0, 12)]), 0.2)}
    count, shards = rng.choice([1, 2, 5]), rng.choice([0, 1, 2, 3, 4])
    args, files = ["--expect", str(pick(rng, [count * shards], [0, 1, 7, -1, 10 ** 20], 0.93)), "--out-stats", "o.json", "--out-hashes", "o.txt",
                   "--out-verdict", "o.verdict"], {}
    for shard in range(shards):
        names = ["%d.stats" % shard, "%d.hashes" % shard, "%d.verdict" % shard]
        texts = [sim_stats(rng, shard * count, count), sim_rows(rng, shard * count, count),
                 pick(rng, ["pass\n"], ["fail sim-crash\n", "fail", "", "\u2003pass x", "fail \u00e9\u3000y"], 0.8)]
        files.update((name, cut(rng, text, 0.02)) for name, text in zip(names, texts))
        args += ["--shard"] + names
    return noisy(rng, args) if rng.random() < 0.1 else args, files


PO_WORDS = ["a", "b", "Hello", "{0}", "{0} {1}", "{0}{0}", "{{", "}}", " ", "-", "\u00e9", "\u0417\u0434", "\U0001f600", "?", "\\n", "\\t", "\\\\", '\\"', "1", "_", "x" * 30]
PO_ODD = ["{", "}", "{2}", "{a}", "\\", "\\x", '"', "\\\u00e9", "\t", "\u2028", "\x0c", "{9}", ""]
PO_LINES = ["", "# c", "#, fuzzy", "#, c-format", "#,\u2003fuzzy ", '"x"', "msgctxt", "msgid_plural", "msgstr[0]", "x", "msgid", "msgstr", 'msgid "a"', 'msgstr "a"', '"', 'msgid ""', 'msgstr ""']


def po_phrase(rng):
    return "".join(pick(rng, PO_WORDS, PO_ODD, 0.997) for _ in range(rng.choice([1, 2, 3, 5])))


def po_quoted(rng, text):
    """A value as one string, or cut into continuation lines."""
    if rng.random() < 0.8:
        return '"%s"' % text
    place = rng.randrange(len(text) + 1)
    return '"%s"\n"%s"' % (text[:place], text[place:])


def po_entries(rng, pairs):
    lines = []
    if rng.random() < 0.4:
        charset = pick(rng, ["UTF-8", "utf-8"], ["latin1", "", "utf-8x"], 0.9)
        lines.append('msgid ""\nmsgstr "%s: text/plain; %s=%s\\n"' % (rng.choice(["Content-Type", "content-type", "X"]), rng.choice(["charset", "CHARSET", "char\u017fet"]), charset))
    for msgid, msgstr in pairs:
        lines.append("msgid %s%smsgstr %s" % (po_quoted(rng, msgid), rng.choice(["\n", "\r\n", "\n\t"]), po_quoted(rng, msgstr)))
        if rng.random() < 0.01:
            lines.insert(rng.randrange(len(lines) + 1), rng.choice(PO_LINES))
    return "\n".join(lines) + "\n" * rng.randrange(2)


def po_translation(rng, msgid):
    """Words around the placeholders of MSGID, in another order; now and then a wrong one."""
    if rng.random() < 0.004:
        return rng.choice(["", "{0}", "{", msgid + "{3}"])
    indices = [index for index in ("{0}", "{1}", "{2}") if index in msgid]
    rng.shuffle(indices)
    return " ".join([rng.choice(["x", "\u0417", "{{", "y"])] + indices)


def po2c_input(rng):
    langs = rng.choice([["bg", "en"], ["en"], ["en", "bg", "de"], ["z", "en", "a"]])
    cell = pick(rng, [("product", "./product"), ("root", ".")], [("product", "."), ("product", "product"), ("", "."), ("x", "./y")], 0.97)
    prefix = "product/" if cell[1].endswith("product") else ""
    args, files = ["--cscan", CSCAN, "--product-cell", cell[0], "--product-root", cell[1], "--symbol", pick(rng, ["cat", "lk_Cat"], NAMES, 0.98),
                   "--langs", pick(rng, [",".join(langs)], ["", "en,en", "bg", ",".join(langs) + ",\u00e9"], 0.98), "--source-lang", pick(rng, ["en"], ["bg", ""], 0.98),
                   "--header", pick(rng, HEADERS[:2], HEADERS, 0.98), "--runtime-header", pick(rng, HEADERS[:2], HEADERS, 0.98), "--out-h", "o.h", "--out-c", "o.c"], {}
    shared, every = {po_phrase(rng): None for _ in range(2)}, []
    for number in range(rng.choice([1, 1, 2, 3])):
        msgids = list(dict.fromkeys([po_phrase(rng) + (" %d" % rng.randrange(1000) if rng.random() < 0.95 else "") for _ in range(rng.randrange(1, 7))] + [m for m in shared if rng.random() < 0.3]))
        every += msgids
        files["%sp%d.pot" % (prefix, number)] = cut(rng, po_entries(rng, [(msgid, "") for msgid in msgids]), 0.01)
        args += ["--pot", pick(rng, ["%sp%d.pot" % (prefix, number)], ["no", "product/../x", "./product/p0.pot"], 0.995)]
        for lang in langs:
            if lang != "en":
                pairs = [(msgid, shared.get(msgid) or po_translation(rng, msgid)) for msgid in msgids if rng.random() < 0.998]
                shared.update((msgid, text) for msgid, text in pairs if msgid in shared)
                rng.shuffle(pairs)
                files["%sp%d.%s" % (prefix, number, lang)] = cut(rng, po_entries(rng, pairs), 0.01)
                args += ["--po", lang, "%sp%d.%s" % (prefix, number, lang)]
    while rng.random() < 0.12:
        args += ["--name", pick(rng, every, NAMES, 0.95), pick(rng, ["X", "Y%d" % rng.randrange(9), "A", "HELLO"], NUMBERS + NAMES, 0.95)]
    return args[:2] + noisy(rng, args[2:]) if rng.random() < 0.1 else args, files


MAKERS = {"bin2c": bin2c_input, "enum2c": enum2c_input, "po2c": po2c_input, "sim_merge": sim_merge_input}


def make(tool, rng, gate):
    """Arguments and files of one input; GATE holds the sources that the ASTs of `mutate_gen` start from."""
    if tool in tool_fuzz_mutate.MAKERS:
        return tool_fuzz_mutate.MAKERS[tool](rng, gate)
    return MAKERS[tool](rng)
