#!/usr/bin/env python3
"""Replay the recorded runs of the gate's fact scanners against rigor-scan.

    python3 -I tests/scan/replay.py run --scanner BIN [--jobs N] [FILE.json.xz ...]
    python3 -I tests/scan/replay.py record --gate CHECKOUT FILE.json.xz    (writes the expected results again)

The files (default: tests/scan/data/*.json.xz) come from tests/scan/harvest.py (the gate's unit tests), tests/scan/edges.py
and tests/scan/actions.py (real build actions). The exit code, the error line and every written file must be Python's.
"""

import argparse
import concurrent.futures
import glob
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import sandbox  # noqa: E402
import store  # noqa: E402

JOBS = 6


def run(options):
    files = options.files or sorted(glob.glob(os.path.join(HERE, "data", "*.json.xz")))
    scanner = os.path.abspath(options.scanner)
    bad = total = 0
    for path in files:
        cases = [case for case in store.read(path) if not options.only or options.only in case["name"]]
        with concurrent.futures.ProcessPoolExecutor(options.jobs) as pool:
            found = list(pool.map(sandbox.check, cases, [scanner] * len(cases), chunksize=4))
        for case, problems in zip(cases, found):
            for problem in problems:
                print("%s: %s %s: %s" % (os.path.basename(path), case["tool"], case["name"], problem), file=sys.stderr)
        wrong = sum(1 for problems in found if problems)
        print("%s: %d cases, %d differ" % (os.path.basename(path), len(cases), wrong))
        total, bad = total + len(cases), bad + wrong
    print("scan cases: %d, differing: %d" % (total, bad))
    return 1 if bad or not total else 0


def record(options):
    for path in options.files:
        cases = store.read(path)
        with concurrent.futures.ProcessPoolExecutor(JOBS) as pool:
            store.write(path, list(pool.map(sandbox.record, cases, [options.gate] * len(cases))))
    return 0


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("run", "record"))
    parser.add_argument("--scanner")
    parser.add_argument("--gate")
    parser.add_argument("--only")
    parser.add_argument("--jobs", type=int, default=JOBS)
    parser.add_argument("files", nargs="*")
    options = parser.parse_args(argv)
    return run(options) if options.action == "run" else record(options)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
