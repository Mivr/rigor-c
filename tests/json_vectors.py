#!/usr/bin/env python3
"""Write tests/json_vectors.txt: what c-rigor-gate's jsonio makes of each input, for tests/json_test.c.

    python3 -I tests/json_vectors.py GATE_DIR > tests/json_vectors.txt

GATE_DIR is the gate/ directory of c-rigor-gate at oracle/GATE_COMMIT. Each line is `<input hex> OK <canonical_dumps
hex>` or `<input hex> ERROR <exception type>: <message>`: `strict_loads` then `canonical_dumps`, exactly as a judge
reads a file and writes a result.
"""

import random
import struct
import sys

HAND_WRITTEN = [
    b"0", b"-0", b"1.0", b"1e5", b"1E-7", b"123456789012345678901234567890", b"-123456789012345678901234567890",
    b"-9223372036854775808", b"9223372036854775807", b"9223372036854775808", b"-9223372036854775809",
    b"1.7976931348623157e308", b"5e-324", b"2.5e-5", b"0.1", b"1e16", b"1e15", b"123.456", b"-0.0", b"1e400",
    b"-1e400", b"1e-400", b"100", b"1.5E+3", b"0.000001", b"1234567890123456789.0", b"[1e22,1e21,1e-4,1e-5]",
    b'"plain"', b'"\\"\\\\\\/\\b\\f\\n\\r\\t"', b'"\\u0000\\u001f\\u007f\\u0080\\u00ff\\u0100\\uffff"',
    b'"\\ud83d\\ude00"', b'"\\ud800"', b'"\\udc00"', b'"\\ud800\\u0041"', b'"\\ud800\\ud800"', b'"\\uDBFF\\uDFFF"',
    '"é ü 中 😀  "'.encode(), b'"\x7f"', b'"\\u00E9"', b"[]", b"{}", b"[[],{},[[]]]", b' \t\n\r[ 1 , 2 ]\r\n',
    b'{"b":1,"a":2,"c":{"z":[3,{"y":null,"x":true}],"y":false}}', '{"é":1,"e":2,"😀":3,"￿":4}'.encode(),
    b'{"\\ud800":1,"\\uffff":2,"\\ud83d\\ude00":3,"\\u007f":4,"~":5}', b'{"":0," ":1}', b'["a","b"]',
    b'{"a":[1,2,{"b":"c"}]}', b'[true,false,null]', b'"\\/"',
    b"", b" ", b"[1,]", b'{"a":1,}', b'{"a" 1}', b"{1:2}", b"[1 2]", b'"abc', b'"a\\x"', b'"\\u12"', b'"\\u12zz"',
    b'"a\x01"', b'"a\n"', b"01", b"1 2", b"-", b"-a", b"nul", b"tru", b"fals", b"1.", b"1.e5", b"1e", b"1e+",
    b"1e-", b".5", b"[", b"{", b'"\\ud800', b"NaN", b"Infinity", b"-Infinity", b"[NaN]", b'{"a":-Infinity}',
    b"\xef\xbb\xbf1", b'["\\', b'{"a":}', b'{"a":1 "b":2}', b"[1,2", b"[1,", b"[1, ", b'{"a":1,', b'{"a"', b'{"a":',
    b'["\\u0041', b'"ab\\u12"', b'"\\ud800\\udc0', b"\n\n  [1,\n x]", b'"\xc3\xa9" x', b'{"a":1,"a":2}',
    b'{"a":{"b":1,"b":2},"a":3}', b'[{"x":1,"y":2,"x":3}]', b'{"b":1,"a":2,"b":3,"a":4}', b"\xff", b"a\xe2\x82",
    b'"a\xe2\x82b"', b"\xed\xa0\x80", b"\xf4\x90\x80\x80", b"\xc0\x80", b'"ok" \xff', b"\xe2\x82", b"[1]x",
    b"tRue", b"True", b"None", b"'a'", b"[1,,2]", b'{"a":1}}', b"[-]", b"-01", b"+1", b"0x10", b"1_000",
    b'"\\U0001F600"', b'"\\u004"', b'"tab\there"', b"\x00", b"[\x00]", b'{"a\x00":1}', b'"\\ud800\\uZZZZ"',
    b"1" * 4300, b"-" + b"1" * 4300, b"1" * 4301, b"-" + b"1" * 4301, b"[" + b"9" * 5000 + b"]", b"1" * 4301 + b".5",
    b"[" * 9997 + b"]" * 9997, b"[" * 9998 + b"]" * 9998, b'{"a":' * 9995 + b"0" + b"}" * 9995, b'{"a":' * 9996 + b"0" + b"}" * 9996,
    b'{"a":' * 9998 + b"0" + b"}" * 9998,
] + [b'{"\\u%04x":1,"\\u%04x":2}' % (code, code) for code in (0x378, 0x600, 0x1680, 0x180E, 0x890, 0x8E2, 0xFFF0, 0xE000, 0xA0, 0x3000)] + [
    b'{"\\udb40\\udc01":1,"\\udb40\\udc01":2}', '{"\u0378x\u00e9\U0001F600\U000E0100\U0001FB93":1,"\u0378x\u00e9\U0001F600\U000E0100\U0001FB93":2}'.encode(),
]


def random_floats(generator, count):
    found = []
    for _ in range(count):
        number = struct.unpack("<d", generator.getrandbits(64).to_bytes(8, "little"))[0]
        if number == number and abs(number) != float("inf"):
            found.append(repr(number).encode())
    for _ in range(count):
        found.append(repr(generator.uniform(-1e6, 1e6)).encode())
        found.append(("%.*g" % (generator.randint(1, 20), generator.uniform(-1, 1) * 10 ** generator.randint(-30, 30)))
                     .encode())
    return found


def powers_of_two():
    """Floats whose neighbour below is nearer than the one above: the shortest text is not always the nearest one."""
    return [repr(2.0 ** exponent).encode() for exponent in range(-1074, 1024)]


def random_strings(generator, count):
    alphabet = ["a", "~", " ", "\\\"", "\\\\", "\\n", "\\u0001", "\\u00e9", "é", " ", "😀", "\\ud83d", "\\ude00",
                "中", "\\u007f", "\x7f", "/", "\\/"]
    return [('"%s"' % "".join(generator.choice(alphabet) for _ in range(generator.randint(0, 12)))).encode()
            for _ in range(count)]


def describe(jsonio, data):
    try:
        return "OK " + jsonio.canonical_dumps(jsonio.strict_loads(data)).hex()
    except Exception as exc:
        return "ERROR %s: %s" % (type(exc).__name__, exc)


def main(argv):
    sys.path[:0] = [argv[0]]
    from rigor_lib import jsonio
    generator = random.Random(359)
    inputs = HAND_WRITTEN + random_floats(generator, 300) + random_strings(generator, 200) + powers_of_two()
    for data in inputs:
        line = "%s %s" % (data.hex() or "-", describe(jsonio, data))
        sys.stdout.write(line.replace("\n", "\\n") + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
