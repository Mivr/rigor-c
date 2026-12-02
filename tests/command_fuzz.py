#!/usr/bin/env python3
"""Differential fuzzing of the commands: the Python gate and rigor-c in the same random world.

    python3 -I tests/command_fuzz.py GATE_DIR --rigor BIN GROUP [--count N] [--seed N] [--workers N]

BIN is a `san` build, so a bad read is a failure too. The worlds come from `command_random*.py`; what is compared is what
`command_cases.py` compares. A number that differs is printed with the difference: `--seed N --count 1` makes it again.
Each process may use 700 MB. A world for which that is not enough for Python is counted apart, as it has no result.
"""

import argparse
import collections
import multiprocessing
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
import command_cases  # noqa: E402  (a sibling module: python3 -I leaves the script's directory off sys.path)
import command_random  # noqa: E402
import command_random_checks  # noqa: E402
import command_random_gitfacts  # noqa: E402
import command_random_verdict  # noqa: E402
from command_world import python_program  # noqa: E402

KILLED = (137, -9)
# The address space of a Python process, and what a sanitizer build may hold (its address space is no measure).
MEMORY_MB = 700
LIMITS = ["prlimit", "--as=%d" % (MEMORY_MB << 20), "--core=0"]
GROUPS = {**command_random.GROUPS, **command_random_verdict.GROUPS, **command_random_gitfacts.GROUPS,
          **command_random_checks.GROUPS}


def work_on(job):
    gate_dir, rigor, group, number = job
    outcomes = []

    def made(world):
        world.environment["ASAN_OPTIONS"] = "hard_rss_limit_mb=%d" % MEMORY_MB
        return GROUPS[group](world, random.Random(number))
    for program in (LIMITS + python_program(gate_dir), [rigor]):
        outcomes.append(command_cases.observe(program, made, "stand-in"))
        if any("MemoryError" in run["stderr"] for run in outcomes[-1]["runs"]) and program != [rigor]:
            return number, None, None
        if any(run["exit"] in KILLED for run in outcomes[-1]["runs"]):
            raise RuntimeError("killed: a resource limit is no result")
    return number, outcomes[0], outcomes[1]


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("gate")
    parser.add_argument("--rigor", required=True)
    parser.add_argument("group", choices=sorted(GROUPS))
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args(argv)
    jobs = ((args.gate, os.path.abspath(args.rigor), args.group, args.seed + i) for i in range(args.count))
    different, without, exits, distinct = 0, 0, collections.Counter(), set()
    with multiprocessing.Pool(args.workers) as pool:
        for number, expected, got in pool.imap_unordered(work_on, jobs):
            if expected is None:
                without += 1
                continue
            exits.update(run["exit"] for run in expected["runs"])
            distinct.update(run["stderr"][:200] for run in expected["runs"])
            if expected != got:
                different += 1
                command_cases.show_difference("%s %d" % (args.group, number), expected, got)
    print("%s: %d worlds from %d, %d without a result (Python had no memory), %d differ; exits %s; %d distinct messages" %
          (args.group, args.count, args.seed, without, different, sorted(exits.items()), len(distinct)))
    return 1 if different else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
