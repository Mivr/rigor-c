#!/usr/bin/env python3
"""The C style bar of rigor-c, checked roughly over src/ and tests/ (no C parser: a tokenizer and brace counting).

    python3 -I tools/style_check.py [FILE ...]

No comments, no #pragma, no #define other than an include guard (and the POSIX feature-test macro), no 1- or 2-letter identifier except the loop
indices i and j, files of at most 500 lines, lines of at most 160 characters, functions of at most 20 body lines,
20 statements, 4 parameters, nesting 3 and cyclomatic complexity 10. Exit 1 and one line per problem otherwise.
"""

import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIMITS = {"lines": 20, "statements": 20, "parameters": 4, "nesting": 3, "complexity": 10}
KEYWORDS = {"if", "do"}
TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//|/\*|[A-Za-z_]\w*|\d[\w.]*|&&|\|\||\S')
BRANCHES = {"if", "for", "while", "case", "&&", "||", "?"}


def tokens(line):
    return TOKEN.findall(line)


def file_problems(path, lines):
    problems = []
    if len(lines) > 500:
        problems.append("%s: %d lines" % (path, len(lines)))
    guard = None
    for number, line in enumerate(lines, 1):
        where = "%s:%d" % (path, number)
        if len(line) > 160:
            problems.append("%s: line of %d characters" % (where, len(line)))
        found = tokens(line)
        if "//" in found or "/*" in found:
            problems.append("%s: comment" % where)
        stripped = line.strip()
        if stripped.startswith("#ifndef") and guard is None:
            guard = stripped.split()[1]
        if stripped.startswith("#pragma"):
            problems.append("%s: #pragma" % where)
        feature_test = stripped == "#define _POSIX_C_SOURCE 200809L"
        if stripped.startswith("#define") and stripped.split()[1:2] != [guard] and not feature_test:
            problems.append("%s: #define" % where)
        for token in [] if stripped.startswith("#include") else found:
            if re.fullmatch(r"[A-Za-z_]\w?", token) and token not in KEYWORDS | {"i", "j"}:
                problems.append("%s: short name %r" % (where, token))
    return problems


def function_problems(path, lines):
    """Functions are written as a signature, then `{` alone on a line at depth 0, then `}` alone."""
    problems = []
    depth, start, header, body = 0, None, "", []
    for number, line in enumerate(lines, 1):
        if depth == 0 and line == "{":
            start, body = number, []
        elif depth == 0:
            header = "" if line.rstrip().endswith((";", "}")) or not line.strip() else header + " " + line
        elif start is not None and not (depth == 1 and line == "}"):
            body.append(line)
        depth += line.count("{") - line.count("}")
        if depth == 0 and start is not None:
            problems += measure(path, start, header, body)
            start, header = None, ""
    return problems


def measure(path, start, header, body):
    name = re.search(r"(\w+)\s*\(", header)
    where = "%s:%d %s" % (path, start, name.group(1) if name else "?")
    inside = header[header.find("(") + 1:header.rfind(")")]
    parameters = 0 if inside.strip() in ("", "void") else inside.count(",") + 1
    found = [token for line in body for token in tokens(line)]
    statements = sum(1 for token in found if token == ";") - sum(2 for token in found if token == "for")
    complexity = 1 + sum(1 for token in found if token in BRANCHES)
    nesting, deepest = 0, 0
    for token in found:
        nesting += token == "{"
        nesting -= token == "}"
        deepest = max(deepest, nesting)
    measured = {"lines": len(body), "statements": statements, "parameters": parameters, "nesting": deepest,
                "complexity": complexity}
    return ["%s: %s %d > %d" % (where, key, value, LIMITS[key]) for key, value in measured.items()
            if value > LIMITS[key]]


def main(argv):
    paths = argv or sorted(glob.glob(os.path.join(ROOT, "src", "*.[ch]")) + glob.glob(os.path.join(ROOT, "tests", "*.[ch]")))
    problems = []
    for path in paths:
        with open(path, encoding="utf-8") as handle:
            lines = handle.read().split("\n")
        shown = os.path.relpath(path, ROOT)
        problems += file_problems(shown, lines) + function_problems(shown, lines)
    for problem in problems:
        print(problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
