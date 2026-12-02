#!/usr/bin/env python3
"""Ask single modules of rigor-scan (tests/scan/probe.c) what the same functions of the Python scanners answer.

    python3 -I tests/scan/probe.py run --probe BIN [--expected FILE.json.xz]
    python3 -I tests/scan/probe.py record --gate CHECKOUT --expected FILE.json.xz
    python3 -I tests/scan/probe.py fuzz --gate CHECKOUT --probe BIN [--count N] [--seed N]

`record` writes the answers of Python for the texts of `SOURCES` and for generated ones; `run` compares the C modules
with them. `fuzz` generates more requests and asks both. The functions: the lexer (`lex`), the rules over source text
(`source_refusals`), the names of a header, the macro shape, the label binding, the output layout and `ProductRoot`.
"""

import argparse
import importlib.util
import json
import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import probe_requests  # noqa: E402
import store  # noqa: E402

EXPECTED = os.path.join(HERE, "probes", "probe.json.xz")


def load_cscan(gate):
    spec = importlib.util.spec_from_file_location("cscan", os.path.join(gate, "gate/rigor_lib/cscan.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def caught(cscan, function):
    try:
        return function()
    except (cscan.PathRefused, cscan.LexError, ValueError) as error:
        return {"error": type(error).__name__, "message": str(error)}


def path_answer(cscan, request):
    root = cscan.OutputRoot(base=request["base"] or "", absolute=bool(request["base"]))
    path, tree = request["path"], root.tree(request["path"])
    kind, cell, tail = (tree[0], tree[1], "/".join(tree[2])) if tree else (None, None, None)
    return [os.path.normpath(path), cscan.display_file(path), kind, cell, tail,
            cscan.vendor_tail(path, request["vendor_markers"], root),
            cscan.is_gate_path(path, request["cell"], request["gate_markers"], root)]


def relative_answer(cscan, request):
    root = cscan.ProductRoot(request["root"], request["cell"], request["base"] or None)
    return [root.relative(request["path"]), root.holds(request["path"])]


ANSWERS = {
    "lex": lambda cscan, r: [list(piece) for piece in cscan.lex(r["text"])],
    "refusals": lambda cscan, r: [list(found) for found in cscan.source_refusals(r["text"])],
    "header": lambda cscan, r: [sorted(cscan.header_names(r["text"])), sorted(cscan.header_late_names(r["text"]))],
    "macro": lambda cscan, r: cscan.macro_shape_ok(r["text"]),
    "label": lambda cscan, r: cscan.bind_label(r["label"], r["gate"], r["product"] or None),
    "path": path_answer,
    "relative": relative_answer,
}


def python_answers(cscan, requests):
    return [caught(cscan, lambda request=request: ANSWERS[request["probe"]](cscan, request)) for request in requests]


def probe_answers(probe, requests):
    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8") as handle:
        json.dump(requests, handle, ensure_ascii=False)
        handle.flush()
        done = subprocess.run([probe, handle.name], stdout=subprocess.PIPE, check=True)
    answers = json.loads(done.stdout)
    for request, answer in zip(requests, answers):
        if request["probe"] == "lex":
            for piece in answer:   # the text of a comment is the new-lines it held
                piece[1] = "\n" * piece[1].count("\n") if piece[0] in ("comment", "open") else piece[1]
    return answers


def differences(requests, expected, got):
    bad = [(r, e, g) for r, e, g in zip(requests, expected, got) if e != g]
    for request, wanted, answer in bad[:10]:
        print("request %r\n  python %.600r\n  c      %.600r" % (request, wanted, answer))
    return len(bad) + abs(len(expected) - len(got))


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("run", "record", "fuzz"))
    parser.add_argument("--gate")
    parser.add_argument("--probe")
    parser.add_argument("--expected", default=EXPECTED)
    parser.add_argument("--count", type=int, default=20000)
    parser.add_argument("--seed", type=int, default=1)
    options = parser.parse_args(argv)
    if options.action == "run":
        requests, expected = store.read(options.expected)
        bad = differences(requests, expected, probe_answers(options.probe, requests))
        print("scan probes: %d, differing: %d" % (len(requests), bad))
        return 1 if bad or not requests else 0
    cscan = load_cscan(options.gate)
    requests = list(probe_requests.generated(random.Random(options.seed), options.count))
    if options.action == "record":
        requests = list(probe_requests.fixed()) + requests
        store.write(options.expected, [requests, python_answers(cscan, requests)])
        return 0
    bad = differences(requests, python_answers(cscan, requests), probe_answers(options.probe, requests))
    print("scan probes: %d, differing: %d" % (len(requests), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
