#!/usr/bin/env python3
"""Write tests/toml_vectors.txt: what tomllib makes of each input, for tests/toml_test.c.

    python3 -I tests/toml_vectors.py GATE_DIR GATE_DIR/tests/fixtures/judges > tests/toml_vectors.txt

As a judge reads TOML (`tomllib.loads(data.decode("utf-8"))`), then `jsonio.canonical_dumps` of the table. Each line
is `<input hex> OK <canonical hex>`, `<input hex> ERROR <type>: <message>`, or `<input hex> UNSUPPORTED` for a
document with a date or time, which rigor-c refuses. The inputs are the cases below and every *.toml file of the
golden judge cases.
"""

import datetime
import os
import sys
import tomllib

MANY_TABLES = "".join("[t%d]\nk = %d\n" % (number, number) for number in range(20))
MANY_KEYS = "".join("k%d = %d\n" % (number, number) for number in range(20))

CASES = [
    'id = "canary"\nallowed = ["core/**", "util/**"]\n',
    'a = 1\nb = -2\nc = +3\nd = 1_000\ne = 0x1F\nf = 0o17\ng = 0b101\nh = 0xdead_beef\ni = 9223372036854775808\n',
    'a = 1.5\nb = -0.0\nc = 1e10\nd = 6.626e-34\ne = 1_000.5\nf = 5E+22\ng = 3.0e-2\n',
    'a = inf\nb = -inf\nc = nan\n', 'a = +inf\n', 'x = 01\n', 'x = 1.\n', 'x = .5\n', 'x = 1e\n', 'x = 1__0\n',
    'x = 0x\n', 'x = 0xG\n', 'x = _1\n', 'x = 1_\n', 'x = -0\n', 'x = +0.0\n', 'x = 0e0\n', 'x = 00\n',
    't = true\nf = false\n', 'x = tru\n', 'x = True\n', 'x = falsey\n',
    's = "a\\tb\\n\\"q\\" \\\\ \\u00e9 \\U0001F600 \\b\\f\\r"\n', "s = 'C:\\\\path\\\\x'\n", 's = "é ü 中 😀"\n',
    's = """\nline one\nline two"""\n', 's = """a \\\n    b \\\n\n  c"""\n', "s = '''\nraw \\n text'''\n",
    's = """quote "" inside"""\n', 's = """ends with quotes"""""\n', "s = '''x''''\n", "s = '''x'''''\n",
    's = "\\x"\n', 's = "\\u12"\n', 's = "\\uD800"\n', 's = "\\U00110000"\n', 's = "unterminated\n', "s = 'bad\n",
    's = "tab\there"\n', 's = "ctl\x01"\n', "s = 'ctl\x7f'\n", 's = """a\x01"""\n', 's = """open\n', "s = '''open\n",
    'a = [1, 2, 3]\nb = []\nc = [ ]\nd = [\n  1,\n  2, # comment\n]\ne = [[1], ["a"], [[]]]\n',
    'a = [1 2]\n', 'a = [1,,2]\n', 'a = [\n', 'a = [1,\n', 'a = [,]\n',
    't = {}\nu = { a = 1, b = "x" }\nv = { nested = { deep = true }, list = [1] }\n', 'v = { a.b = 1, a.c = 2 }\n',
    't = { a = 1, }\n', 't = { a = 1 b = 2 }\n', 't = { a = 1, a = 2 }\n', 't = { a = {}, a.b = 1 }\n',
    't = { a = [], a.b = 1 }\n', 't = { a = 1, a.b = 2 }\n', 't = {\n}\n', 't = { a = 1\n',
    '[table]\nkey = "v"\n[table.sub]\nx = 1\n[other]\n', '[a]\n[a]\n', '[a.b]\n[a]\n', '[a]\nb = 1\n[a.b]\n',
    '[ a . b ]\nx = 1\n', '[a\nb = 1\n', '[]\n', '[a]]\n', '["quoted key"]\n"k" = 1\n\'lit\' = 2\n',
    '[[items]]\nname = "x"\n[[items]]\nname = "y"\n[items.sub]\nz = 1\n', '[[a]]\n[a]\n', '[a]\n[[a]]\n',
    'a = []\n[[a]]\n', 'a = 1\n[[a]]\n', '[[a.b]]\n[[a.b]]\n[a.b.c]\n', '[[a]\n', 'a = [{}]\n[[a]]\n',
    'a.b.c = 1\na.b.d = 2\n', 'a.b = 1\na.b.c = 2\n', 'a.b = 1\n[a]\n', 'a.b = 1\n[a.b]\n', '[a]\nb.c = 1\n[a.b]\n',
    'a = 1\na = 2\n', 'a = { b = 1 }\na.c = 2\n', '[a]\nb = { c = 1 }\n[a.b.d]\n', 'x = 1 # c\n# only\n\n',
    'x = 1 y = 2\n', 'x = \n', 'x\n', '= 1\n', '"x\n', 'a.=1\n', 'a. b = 1\n', 'a = 1\r\nb = 2\r\n', 'a = 1\rb = 2\n',
    '# comment \x01\n', 'key with space = 1\n', 'ключ = 1\n', '"ключ" = 1\n', '\ufeffa = 1\n', 'a = 1', '',
    'date = 1979-05-27\n', 'dt = 1979-05-27T07:32:00Z\n', 't = 07:32:00\n', 'x = 1979-13-01\n', 'x = 25:00:00\n',
    'x = 1234-5\n', 'a = "\xff"\n', 'a.b = 1\n[a.b.c]\n', '[x]\n[x.y]\n[x.y.z]\nk=1\n[x.y]\n',
    '[a.b]\nc = 1\n[a]\nd = 2\n', 'name = "annas-c"\n[layout]\ninclude = ["core/**", "json/**"]\nexclude = []\n',
    'a = ' + '1' * 4300 + '\n', 'a = -' + '1' * 4301 + '\n', 'a = +1_' + '1' * 4300 + '\n', 'a = 0x' + 'f' * 15 + '\n',
    'a' + '.b' * 999 + ' = 1\n', 'a' + '.b' * 1000 + ' = 1\n', '[' + '.'.join(['k'] * 1000) + ']\n', '[' + '.'.join(['k'] * 1001) + ']\n',
    '[[' + '.'.join(['k'] * 1001) + ']]\n', 't = {' + '.'.join(['k'] * 1001) + ' = 1}\n', 't = { "\\u0378\\u0600" = 1, "\\u0378\\u0600" = 2 }\n',
    MANY_TABLES + '[[x]]\n[x.y]\n[[x]]\n[x.y]\n[[x]]\n' + MANY_TABLES.replace('[t', '[x.t') + '[[x]]\n' + MANY_TABLES.replace('[t', '[x.t'),
    MANY_TABLES + '[[x]]\n[x.y]\n[x.y]\n', MANY_TABLES + '[t3]\n', MANY_TABLES + '[t19]\n', MANY_TABLES + '[[t19]]\n',
    '[a]\n' + MANY_KEYS + 'k17 = 0\n', '[a]\n' + MANY_KEYS + 'k17.b = 0\n', 'a = { ' + MANY_KEYS.replace('\n', ', ') + 'k0 = 0 }\n',
]


def contains_time(value):
    pending = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, (datetime.date, datetime.time)):
            return True
        pending += item.values() if isinstance(item, dict) else item if isinstance(item, list) else []
    return False


def describe(jsonio, data):
    try:
        table = tomllib.loads(data.decode("utf-8"))
    except Exception as exc:
        return "ERROR %s: %s" % (type(exc).__name__, exc)
    if contains_time(table):
        return "UNSUPPORTED"
    try:
        return "OK " + jsonio.canonical_dumps(table).hex()
    except Exception as exc:
        return "ERROR %s: %s" % (type(exc).__name__, exc)


def fixture_files(directory):
    found = []
    for root, _, names in sorted(os.walk(directory)):
        for name in sorted(names):
            if name.endswith(".toml"):
                with open(os.path.join(root, name), "rb") as handle:
                    found.append(handle.read())
    return sorted(set(found))


def main(argv):
    sys.path[:0] = [argv[0]]
    from rigor_lib import jsonio
    inputs = [case.encode("utf-8") if isinstance(case, str) else case for case in CASES]
    inputs = [data.replace(b"\xc3\xbf", b"\xff") if b'"\xc3\xbf"' in data else data for data in inputs]
    for data in inputs + fixture_files(argv[1]):
        line = "%s %s" % (data.hex() or "-", describe(jsonio, data))
        sys.stdout.write(line.replace("\n", "\\n") + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
