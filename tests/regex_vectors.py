#!/usr/bin/env python3
"""Write tests/regex_vectors.txt: what Python's `re` says of each pattern the C judges use, on generated inputs.

    python3 -I tests/regex_vectors.py > tests/regex_vectors.txt

Each line is `<hex of MODE NUL PATTERN NUL INPUT> OK <hex of the answer>` (the format of tests/vectors.c):
`re.fullmatch` (MODE full) or `re.match` (MODE match, a prefix) of the pattern on the input, true or false, or with MODE
search every match of `re.finditer`, as [start, end, [span of each named group, or null]] in code points. Patterns of
REFUSED are outside the engine's subset (anchors other than `^`, `$` and `\b`, a repeated assertion, a repeated
capturing group or one inside a repeated group, lookarounds other than a one-character `(?<!...)`, escapes of other
letters and digits, flags, `{,n}`) and must fail to compile. The inputs are hand-written near misses and random strings
over the pattern's own characters, the range ends and their neighbours, and a few non-ASCII ones; LONG adds inputs of
100k characters and more, which a repeated group must walk without one stack frame per repetition.
"""

import json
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
    r"(?:[0-9a-f]{2})*",
    r"(?:ab|a)*c",
    r"(?:a|ab)+?b",
    r"(?:(?:ab)*c)*d",
    r"(?:a*)*b",
    r"(?:a?){2,4}",
    r"(?:ab|a){1,2}b",
    r"^a\d+",
    r"[\w-]+\b",
    r"\ba(?:b|c)?\B",
    r"(?P<k>[a-z]+)=(?P<v>\d*)",
]
REFUSED = [r"a$*", r"$+", r"${2}", r"$?", r"^*", r"\b+", r"(?<!a)*", r"a(b|bc)*?c", r"(a)+", r"(ab){2,3}", r"(a|b){0,}",
           r"(?:(a))*", r"(?:x(?P<n>a))+", r"(?<!ab)", r"(?=a)", r"(?!a)", r"(?<=a)", r"\Aa", r"a\Z", r"(?i)a", r"a{,2}",
           r"a{2,1}", r"a**", r"*a", r"a{", r"[a", r"(a", r"a)", r"[b-a]", r"\1", r"\e", r"[\W]"]
LONG = [("full", r"(?:ab)*", "ab" * 100000), ("full", r"(?:ab)*", "ab" * 100000 + "a"), ("full", r"(?:a|b)*c", "ab" * 60000 + "c"),
        ("match", r"(?:[A-Z0-9]+ )*PRIVATE", "A " * 70000 + "PRIVATE"), ("match", r"(?:[A-Z0-9]+ )*PRIVATE", "AB " * 50000 + "X"),
        ("full", r"(?:x[0-9]*)+?y", "x1" * 80000 + "y"), ("full", r"[a-z]*", "q" * 200000)]
MATCH = [
    r"[0-9]+ of [0-9]+ checks failed(;|$)",
    r"timeout after [0-9]+ s(;|$)",
    r"no checks executed(;|$)",
    r"(killed by signal [0-9]+|exited with status [0-9]+ (before|after) reporting|exited without reporting|"
    r"invalid report from the test process|sanitizer report in a test that looked passing)",
]
SEARCH = [
    '[a-z]*b\\d', '[a-z]+?b\\b', '[\\w-]+ c', '[^=]*=$', 'x?[ab]+c', '[ab]{2,}c', '\\B', '^\\B', '(?<!a)\\B.?', '[a-c]+(?:b|cd)',
    '#\\s*pragma\\s+(clang|GCC)\\s+(diagnostic|optimize|system_header)',
    '_Pragma\\s*\\(',
    'NOLINT',
    '-Wno-',
    '(?<![\\w-])-w\\b',
    'no_sanitize',
    '__attribute__\\s*\\(\\(.*\\b_{0,2}(optnone|no_instrument_function|no_profile_instrument_function|disable_sanitizer_instrumentation|no_sanitize)_{0,2}\\b',
    '\\[\\[.*\\b_{0,2}(optnone|no_instrument_function|no_profile_instrument_function|disable_sanitizer_instrumentation|no_sanitize)_{0,2}\\b',
    "\\?\\?[=/'()!<>-]",
    '#\\s*line\\b',
    '#\\s*(define|undef)\\s+(assert|NDEBUG)\\b',
    '__SANITIZE_ADDRESS__',
    '__has_feature\\s*\\(\\s*\\w*sanitizer',
    'getenv\\s*\\(\\s*"(CI|GATE|RIGOR|BUCK|TEST)',
    'LLVM_PROFILE|__llvm_profile',
    'LLVMFuzzer',
    '-fno-sanitize',
    '[A-Z]+SAN_OPTIONS',
    '-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----|PuTTY-User-Key-File-\\d+:',
    '\\b(?:Bearer|bearer|BEARER)\\s+(?P<token>[A-Za-z0-9._~+/-]{20,}=*)',
    '\\b(?:AKIA|ASIA|ABIA|ACCA)[0-9A-Z]{16}\\b|\\bgh[pousr]_[A-Za-z0-9]{36,}|\\bgithub_pat_[A-Za-z0-9_]{22,}|\\bglpat-[A-Za-z0-9_-]{20,}|\\bxox[abposr]-[A-Za-z0-9-]{10,}|\\bnpm_[A-Za-z0-9]{36,}|\\bAIza[0-9A-Za-z_-]{35}|\\b[rs]k_live_[0-9A-Za-z]{24,}|\\bsk-(?:ant|proj)-[A-Za-z0-9_-]{20,}|AccountKey=[A-Za-z0-9+/]{40,}={0,2}',
    '(?P<name1>(?:[Pp]ass(?:word|wd)|PASS(?:WORD|WD)))(?:\\[\\w*\\])?[\\"\']?\\s*(?:=>|:=|[:=])\\s*[\\"\'](?P<value1>[^\\"\'\\s$<{%*.(][^\\"\'\\s]*)[\\"\']|#\\s*define\\s+(?P<name2>\\w*(?:[Pp]ass(?:word|wd)|PASS(?:WORD|WD)))\\s+\\"(?P<value2>[^\\"\'\\s$<{%*.(][^\\"\'\\s]*)\\"|^\\s*(?:export\\s+)?(?P<name3>[A-Z0-9_]*PASS(?:WORD|WD))=(?P<value3>[^\\"\'\\s$<{%*.(][^\\"\'\\s]*)\\s*$',
]
SEARCH_HAND = ["#pragma GCC diagnostic push", "# pragma  clang optimize", "_Pragma (\"x\")", "// NOLINT", "-Wno-x", "cc -w x",
               "re-write --w", "x-w", "\u00e9-w", "\u00aa-w", "_-w", " -w\u00e9", " -w\u0663", "no_sanitize",
               "__attribute__((unused, optnone))", "__attribute__ ((__no_sanitize__(\"x\")))", "[[gnu::no_sanitize]]",
               "[[clang::optnone_]]", "[[optnonex]]", "??=", "??-", "# line 3", "#line", "#  define NDEBUG",
               "#undef assert", "#define assertx", "__SANITIZE_ADDRESS__", "__has_feature( address_sanitizer)",
               "getenv (\"CI\")", "getenv(\"TESTING\")", "LLVM_PROFILE_FILE", "__llvm_profile_x", "LLVMFuzzerTestOneInput",
               "-fno-sanitize=all", "ASAN_OPTIONS", "SAN_OPTIONS", "-----BEGIN RSA PRIVATE KEY-----",
               "-----BEGIN OPENSSH PRIVATE KEY BLOCK-----", "PuTTY-User-Key-File-2:", "PuTTY-User-Key-File-\u0663:",
               "Authorization: Bearer abcdefghijklmnopqrstuvwxyz0123==", "bearer\u00a0abcdefghijklmnopqrstu",
               "xBearer abcdefghijklmnopqrstuvwxyz", "Bearer short", "AKIAABCDEFGHIJKLMNOP", "xAKIAABCDEFGHIJKLMNOP",
               "ghp_" + "a" * 36, "github_pat_" + "b" * 22, "glpat-" + "c" * 20, "xoxb-0123456789", "npm_" + "d" * 36,
               "AIza" + "e" * 35, "sk_live_" + "f" * 24, "sk-ant-" + "g" * 20, "AccountKey=" + "h" * 40 + "==",
               'password = "hunter2"', '"password": "x"', "db_password := 'abc'", 'char password[] = "pw"',
               'passwd => "s3cret"', '#define DB_PASSWORD "abc"', '#  define LN_userPassword "userPassword"',
               "export DB_PASSWORD=abc", "  PASSWORD=x  ", "PASSWORD=$X", "password = \"<V>\"", "Password: 'a b'",
               'password = "a" and passwd = "b"', "PASSWD=\u00e9\u00e0", "PASSWORD=x\u0085", "\u0085PASSWORD=x"]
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


def search_inputs(pattern, generator):
    letters = alphabet(pattern) + ["\u0085", "\u00a0", "\u00aa", "\u00b2", "\u00b5", "\u00d7", "\u00ff", "\u2028", "\u0663",
                                   "\u3000", "\t", "\x1c", "-", "_", "=", '"', "'", "[", "("]
    found = list(SEARCH_HAND)
    found.append("")
    for _ in range(150):
        found.append("".join(generator.choice(letters) for _ in range(generator.randrange(0, 30))))
    for _ in range(150):
        base = generator.choice(SEARCH_HAND)
        cut = generator.randrange(0, len(base) + 1)
        found.append(base[:cut] + generator.choice(letters) + base[cut + generator.randrange(0, 3):])
    return found


def search_answer(compiled, text):
    names = sorted(compiled.groupindex, key=compiled.groupindex.get)
    found = [[m.start(), m.end(), [list(m.span(name)) if m.group(name) is not None else None for name in names]]
             for m in compiled.finditer(text)]
    return (json.dumps(found, separators=(",", ":")) + "\n").encode()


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
    for pattern in SEARCH:
        compiled = re.compile(pattern)
        for text in search_inputs(pattern, generator):
            case = ("search\x00%s\x00%s" % (pattern, text)).encode()
            lines.append("%s OK %s" % (case.hex(), search_answer(compiled, text).hex()))
    for pattern in REFUSED:
        case = ("full\x00%s\x00a" % pattern).encode()
        lines.append("%s ERROR error: the pattern does not compile" % case.hex())
    for mode, pattern, text in LONG:
        test = re.compile(pattern).fullmatch if mode == "full" else re.compile(pattern).match
        case = ("%s\x00%s\x00%s" % (mode, pattern, text)).encode()
        lines.append("%s OK %s" % (case.hex(), (b"true\n" if test(text) else b"false\n").hex()))
    sys.stdout.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
