#!/usr/bin/env python3
"""Write tests/regex_vectors.txt: what Python's `re` says of each pattern the C judges use, on generated inputs.

    python3 -I tests/regex_vectors.py > tests/regex_vectors.txt

Each line is `<hex of MODE NUL PATTERN NUL INPUT> OK <hex of true or false>` (the format of tests/vectors.c):
`re.fullmatch` (MODE full) or `re.match` (MODE match, a prefix) of the pattern on the input. Patterns of REFUSED are
outside the engine's subset (anchors other than `$`, a repeated `$`, a repeated group, escapes of letters and digits,
flags, named groups, `{,n}`) and must fail to compile. The inputs are hand-written near misses and random strings over
the pattern's own characters, the range ends and their neighbours, and a few non-ASCII ones.
"""

import random
import re
import sys

FULL = [
    r"[A-Za-z0-9_.-]*//[A-Za-z0-9_./+-]*:[A-Za-z0-9_.+-]+",
    r"[A-Za-z0-9_.$@]+",
    r"(member|object|typedef) [A-Za-z_][A-Za-z0-9_]*",
    r"return|store|call [A-Za-z_][A-Za-z0-9_]*",
    r"gate//third_party/[a-z0-9_]+:[a-z0-9_]+",
    r"[A-Za-z_][A-Za-z0-9_]*",
    r"[A-Za-z][A-Za-z0-9_]*_",
    r"[a-z][a-z0-9_]*",
    r"(//[A-Za-z0-9_./+-]*:[A-Za-z0-9_.+-]+|//[A-Za-z0-9_./+-]*:\*|//[A-Za-z0-9_./+-]*/\*\*)",
    r"[A-Za-z0-9_.-]+",
    r"[A-Za-z0-9_.+:-]+/[A-Za-z0-9_.+:-]+",
    r"[0-9a-f]{4}",
    r"pass|fail rc=[0-9]+",
    r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,5}",
    r"([0-9]{2})\.jsonl",
    r"(ab|a)(bc|c)?d",
    r"[^/]*x.y",
    r"(:[A-Za-z0-9_.+-]+|//[A-Za-z0-9_./+-]*:[A-Za-z0-9_.+-]+)",
    r":[A-Za-z0-9.+-][A-Za-z0-9_.+-]*",
    r"(__bin|__shard[0-9]+|__soak|__facts_unit|_facts|_facts_san|_facts_msan|_facts_tsan)?",
    r"src/([A-Za-z0-9_+-]+|[A-Za-z0-9_+-]*\*[A-Za-z0-9_+-]*)\.[ch]",
    r"[a-z0-9][a-z0-9-]*",
]
REFUSED = [r"^a", r"a$*", r"$+", r"${2}", r"$?", r"(?:[0-9a-f]{2})*", r"a(b|bc)*?c", r"(a)+", r"(ab){2,3}", r"(a|b){0,}",
           r"\d", r"[\w]", r"\Aa", r"a\Z", r"\ba", r"(?i)a", r"(?P<n>a)", r"a{,2}", r"a{2,1}", r"a**", r"*a", r"a{",
           r"[a", r"(a", r"a)", r"[b-a]", r"\1"]
MATCH = [
    r"[0-9]+ of [0-9]+ checks failed(;|$)",
    r"timeout after [0-9]+ s(;|$)",
    r"no checks executed(;|$)",
    r"(killed by signal [0-9]+|exited with status [0-9]+ (before|after) reporting|exited without reporting|"
    r"invalid report from the test process|sanitizer report in a test that looked passing)",
]
HAND = ["", "a", "//a:b", "x//y:z", "//:a", "//a/b:c+d", "//a:*", "//a/**", "//a/b/**", "//**", "/a:b", "//a:", "a$b",
        "member x", "object _y9", "typedef 9a", "return", "store", "call f", "call ", "returnx", "gate//third_party/a:b",
        "a_", "A_b_", "_", "lookup", "core/a.c/t", "a/b/c", "00ff", "0", "abc", "pass", "fail rc=", "fail rc=12",
        "12.jsonl", "ac", "abc", "abcbc", "abbc", "abd", "ad", "abcd", "x/x.y", "xxy", "1 of 2 checks failed",
        "1 of 2 checks failed; x", "3 of 4 checks failed\n", "3 of 4 checks failed\nx", "timeout after 10 s",
        "no checks executed;", "killed by signal 9", "exited with status 1 before reporting", "exited without reporting",
        "é", "a\n", "\n", "a\x00b", "😀"]


def alphabet(pattern):
    found = set(re.sub(r"\\(.)", r"\1", pattern))
    for low, high in re.findall(r"(.)-(.)", pattern):
        if low < high:
            found |= {low, high, chr(ord(low) - 1), chr(ord(high) + 1), chr((ord(low) + ord(high)) // 2)}
    return sorted(found | {"é", "😀", "\n", "\x00", " ", "/", ":"})


def inputs(pattern, generator):
    letters = alphabet(pattern)
    found = list(HAND)
    for _ in range(300):
        found.append("".join(generator.choice(letters) for _ in range(generator.randrange(0, 14))))
    for _ in range(100):
        base = generator.choice(HAND)
        cut = generator.randrange(0, len(base) + 1)
        found.append(base[:cut] + generator.choice(letters) + base[cut:])
    return found


def main():
    generator = random.Random(20261201)
    lines = []
    for mode, patterns in (("full", FULL), ("match", MATCH)):
        for pattern in patterns:
            compiled = re.compile(pattern)
            test = compiled.fullmatch if mode == "full" else compiled.match
            for text in inputs(pattern, generator):
                case = ("%s\x00%s\x00%s" % (mode, pattern, text)).encode()
                answer = b"true\n" if test(text) else b"false\n"
                lines.append("%s OK %s" % (case.hex(), answer.hex()))
    for pattern in REFUSED:
        case = ("full\x00%s\x00a" % pattern).encode()
        lines.append("%s ERROR error: the pattern does not compile" % case.hex())
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
