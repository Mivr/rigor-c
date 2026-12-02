#!/usr/bin/env python3
"""Differential fuzzing of the generators and mutation tools: the Python program and the C one on the same random input.

    python3 -I tests/tool_fuzz.py GATE_DIR BIN_DIR TOOL [--count N] [--seed N] [--workers N] [--keep DIR]

BIN_DIR is a `san` build of tools/cc_build.sh, so a bad read is a failure too. The Python program runs in this process
(its `main`), the C one as a process. Compared: exit code, stdout, stderr (the last line of a traceback) and every file
written. The inputs come from `tool_fuzz_inputs.py`. A case that differs is kept in DIR, in the form of `tool_cases.py`.
"""

import argparse
import collections
import contextlib
import importlib.util
import io
import json
import multiprocessing
import os
import platform
import random
import re
import shutil
import subprocess
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
import tool_cases  # noqa: E402  (a sibling module: python3 -I leaves the script's directory off sys.path)
import tool_fuzz_inputs  # noqa: E402

C_TIMEOUT = 120
# clang never prints such an AST, so the C generator refuses it before it looks at anything else (README, divergences).
MALFORMED = (1, b"", "TypeError: a value of the AST has the wrong type\n")
# Python sorts a set of mixed types in hash order (random for strings), so its TypeError names any two of the types.
MIXED_ORDER = re.compile(rb"('<' not supported between instances of) '\w+' and '\w+'")


def load(gate, tool):
    path = os.path.join(gate, tool_cases.SCRIPTS[tool].split()[0])
    spec = importlib.util.spec_from_file_location("fuzzed_" + tool, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if tool == "mutate_tool":
        module.main = lambda args: module.COMMANDS[args[0]](args[1:])
    return module


def exit_status(done, stderr):
    """The exit code of a SystemExit, its text (if any) written to STDERR as the interpreter does."""
    if done.code is None:
        return 0
    if isinstance(done.code, int):
        return done.code
    stderr.write("%s\n" % done.code)
    return 1


def run_python(module, args, work):
    """What the Python program does with ARGS in WORK: its exit code, stdout and stderr."""
    stdout = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", errors="surrogateescape", newline="\n")
    stderr = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", errors="backslashreplace", newline="\n")
    os.chdir(work)
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        try:
            code = module.main(args) or 0
        except SystemExit as done:
            code = exit_status(done, stderr)
        except Exception as error:
            code = 1
            stderr.write("".join(traceback.format_exception_only(error)).rstrip("\n").split("\n")[-1] + "\n")
    stdout.flush()
    stderr.flush()
    return code, stdout.buffer.getvalue(), stderr.buffer.getvalue()


def run_c(binary, args, work):
    environment = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "TMPDIR": os.environ["TMPDIR"], "PWD": work}
    done = subprocess.run([binary] + [tool_cases.native(word) for word in args], cwd=work, env=environment,
                          stdin=subprocess.DEVNULL, capture_output=True, timeout=C_TIMEOUT)
    if done.returncode in tool_cases.KILLED:
        raise SystemExit("killed: a resource limit is no result")
    return done.returncode, done.stdout, done.stderr


def comparable(stderr):
    """STDERR without what no two runs have in common."""
    return tool_cases.SCRATCH_NAME.sub("@SCRATCH@/mutant-@", MIXED_ORDER.sub(rb"\1", stderr).decode("utf-8", "surrogateescape"))


def compare(module, binary, args, files):
    """What the Python program and the C one did with one input."""
    seen = []
    for runner, program in ((run_python, module), (run_c, binary)):
        work = os.path.join(os.environ["TMPDIR"], "fuzz-work-%d" % os.getpid())
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        tool_cases.populate(work, files)
        code, stdout, stderr = runner(program, args, work)
        seen.append((code, stdout, comparable(stderr), tool_cases.snapshot(work)))
        os.chdir(HERE)
    return seen


def work_on(job):
    gate, directory, tool, seed, count, keep = job
    module = load(gate, tool)
    sys.argv = [os.path.basename(tool_cases.SCRIPTS[tool])]
    os.environ["COLUMNS"] = "80"
    binary = os.path.join(directory, tool)
    different, exits = {}, collections.Counter()
    for number in range(seed, seed + count):
        args, files = tool_fuzz_inputs.make(tool, random.Random(number), gate)
        found = compare(module, binary, tool_cases.with_cscan(args, os.path.join(gate, "gate/rigor_lib/cscan.py")), files)
        exits[found[0][0]] += 1
        if found[0] == found[1]:
            continue
        if found[1][:3] == MALFORMED:
            exits["malformed for C"] += 1
            continue
        different[number] = [(side[0], side[2][-300:], sorted(side[3])) for side in found]
        if keep:
            with open(os.path.join(keep, "%s-%d.json" % (tool, number)), "w", encoding="ascii") as handle:
                json.dump({"args": args, "files": files, "name": "fuzz-%d" % number}, handle, sort_keys=True)
    return different, exits


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("gate")
    parser.add_argument("directory")
    parser.add_argument("tool")
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--keep")
    args = parser.parse_args(argv)
    if platform.python_version() != tool_cases.PYTHON:
        raise SystemExit("compare with CPython %s" % tool_cases.PYTHON)
    os.environ.setdefault("TMPDIR", tempfile.gettempdir())
    if args.keep:
        os.makedirs(args.keep, exist_ok=True)
    step = max(1, min(500, args.count // args.workers))
    jobs = [(os.path.abspath(args.gate), os.path.abspath(args.directory), args.tool, args.seed + start, min(step, args.count - start),
             args.keep and os.path.abspath(args.keep)) for start in range(0, args.count, step)]
    differ, exits = 0, collections.Counter()
    with multiprocessing.Pool(args.workers) as pool:
        for different, codes in pool.imap_unordered(work_on, jobs):
            differ += len(different)
            exits.update(codes)
            for number, sides in sorted(different.items())[:3]:
                print("%s seed %d\n  python %.500r\n  c      %.500r" % (args.tool, number, sides[0], sides[1]))
    print("%s: %d inputs, %d differ (seeds %d to %d; exit codes of Python: %s)" % (
        args.tool, args.count, differ, args.seed, args.seed + args.count - 1, dict(sorted(exits.items(), key=str))))
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
