"""Random inputs for `tool_fuzz.py`: command lines and files near the interesting ones, most of them almost valid."""

from tool_cases import pack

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


MAKERS = {"bin2c": bin2c_input, "enum2c": enum2c_input}


def make(tool, rng):
    return MAKERS[tool](rng)
