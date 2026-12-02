#!/usr/bin/env python3
"""Run the real build actions of the gate's fact scanners, as the farm ran them, against rigor-scan.

    python3 -I tests/scan/actions.py compare --store DIR --work DIR --scanner BIN [--gate CHECKOUT] [--only TOOL] [--jobs N]
    python3 -I tests/scan/actions.py harvest --store DIR --work DIR --gate CHECKOUT --out DIR [--every NAME]

The store holds captured remote actions: `actions/<digest>.json` (command line, every input file, the outputs the farm wrote)
and `blobs/<first two hex digits>/<sha256>`. `compare` lays out the input tree of each scanner action, runs rigor-scan in it
with the real llvm-nm or clang, and compares the written files with the farm's. With `--gate` the Python scanner runs there
too: its output must be the farm's, and the two times are reported. `harvest` picks, for each tool, the actions that together show
the most different facts and makes cases for replay.py of them: the files Python opens, and what the toolchain answers.
"""

import argparse
import ast
import concurrent.futures
import contextlib
import glob
import hashlib
import json
import os
import resource
import shutil
import subprocess
import sys
import tempfile
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import sandbox  # noqa: E402
import store  # noqa: E402

TOOLS = {"cscan.py": "cscan", "facts_modes.py": "facts_modes", "facts_inert.py": "facts_inert", "tp_facts.py": "tp_facts",
         "structure_scan.py": "structure_scan"}
COMMAND_WORDS = 5   # /usr/bin/env python3 -I -B SCRIPT


def tool_of(action):
    args = action["args"]
    script = os.path.basename(args[COMMAND_WORDS - 1]) if len(args) >= COMMAND_WORDS else ""
    return TOOLS.get(script) if "inputs" in action else None


def scanner_actions(store, only=None):
    """[(digest, tool)] of the scanner actions in the store, one for each command and input tree."""
    found = []
    for path in sorted(glob.glob(os.path.join(store, "actions", "*.json"))):
        with open(path, encoding="utf-8") as handle:
            tool = tool_of(json.load(handle))
        if tool is not None and only in (None, tool):
            found.append((os.path.basename(path)[:-5], tool))
    return found


class Action:
    def __init__(self, options, digest):
        self.options = options
        self.digest = digest
        with open(os.path.join(options.store, "actions", digest + ".json"), encoding="utf-8") as handle:
            self.record = json.load(handle)
        self.tool = tool_of(self.record)
        self.argv = self.record["args"][COMMAND_WORDS:]
        self.root = None

    def blob(self, sha, size):
        if size == 0:
            return b""
        with open(os.path.join(self.options.store, "blobs", sha[:2], sha), "rb") as handle:
            return handle.read()

    def local_file(self, sha, size, executable):
        """A copy of an input in the work directory, shared by every action that reads it."""
        path = os.path.join(self.options.work, "x" if executable else "f", sha[:2], sha)
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            temporary = "%s.%d" % (path, os.getpid())
            with open(temporary, "wb") as handle:
                handle.write(self.blob(sha, size))
            os.chmod(temporary, 0o555 if executable else 0o444)
            with contextlib.suppress(FileExistsError):
                os.link(temporary, path)
            os.unlink(temporary)
        return path

    def lay_out(self):
        self.root = tempfile.mkdtemp(prefix="action-", dir=self.options.work)
        made = {self.root}
        for name, entry in self.record["inputs"].items():
            path = os.path.join(self.root, name)
            directory = path if entry[0] == "dir" else os.path.dirname(path)
            if directory not in made:
                os.makedirs(directory, exist_ok=True)
                made.add(directory)
            if entry[0] == "link":
                os.symlink(entry[1], path)
            elif entry[0] == "file":
                os.link(self.local_file(*entry[1:]), path)
        os.makedirs(os.path.join(self.root, self.record["env"].get("BUCK_SCRATCH_PATH", "tmp")), exist_ok=True)

    def __enter__(self):
        self.lay_out()
        return self

    def __exit__(self, *_):
        shutil.rmtree(self.root, ignore_errors=True)

    def run(self, command):
        """(exit, stderr, {output: sha256 or None}, seconds of processor time)"""
        for name in self.record["outputs"]:
            path = os.path.join(self.root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if os.path.exists(path):
                os.unlink(path)
        env = {"PATH": "/usr/bin:/bin", "TMPDIR": os.path.join(self.root, "tmp-work"), "ASAN_OPTIONS": "detect_leaks=1"}
        os.makedirs(env["TMPDIR"], exist_ok=True)
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        start = time.perf_counter()
        done = subprocess.run(command + self.argv, cwd=self.root, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              check=False)
        wall = time.perf_counter() - start
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        used = after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime
        return done.returncode, done.stderr, {name: self.written(name) for name in self.record["outputs"]}, (wall, used)

    def written(self, name):
        path = os.path.join(self.root, name)
        if not os.path.isfile(path):
            return None
        with open(path, "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()

    def expected(self):
        empty = hashlib.sha256(b"").hexdigest()
        return {name: entry[0] or empty for name, entry in self.record["outputs"].items()}


def compare_one(options, digest):
    with Action(options, digest) as action:
        python = action.run(sandbox.python_command(options.gate, action.tool)) if options.gate else None
        refused = "exit" not in action.record   # the farm keeps no result of an action that failed: Python says it here
        wanted = python[:3] if refused else (action.record["exit"], action.record["stderr"].encode(), action.expected())
        got = action.run([options.scanner, action.tool])
        result = {"digest": digest, "tool": action.tool, "identity": action.record["identity"], "time": got[3], "problems": []}
        if got[:3] != wanted:
            result["problems"].append("C: %r, the farm: %r" % (got[:3], wanted))
        result["refused"] = wanted[0] != 0
        if python:
            result["python_time"] = python[3]
            if python[:3] != wanted:
                result["problems"].append("Python here: %r, the farm: %r" % (python[:3], wanted))
        return result


def compare(options):
    digests = scanner_actions(options.store, options.only)
    with concurrent.futures.ProcessPoolExecutor(options.jobs) as pool:
        results = list(pool.map(compare_one, [options] * len(digests), [digest for digest, _ in digests]))
    for result in results:
        for problem in result["problems"]:
            print("%s %s %s\n    %s" % (result["tool"], result["digest"], result["identity"], problem[:2000]))
    for tool in sorted(set(result["tool"] for result in results)):
        report(tool, [result for result in results if result["tool"] == tool])
    bad = sum(1 for result in results if result["problems"])
    print("real actions: %d (%d that fail), differing: %d" % (len(results), sum(r["refused"] for r in results), bad))
    return 1 if bad or not results else 0


def report(tool, results):
    line = "%s: %d actions, %d differ, C %s" % (tool, len(results), sum(1 for r in results if r["problems"]),
                                                times([r["time"] for r in results]))
    if "python_time" in results[0]:
        line += ", Python %s" % times([r["python_time"] for r in results])
    print(line)


HARVEST = {"cscan": 60, "facts_modes": 15, "facts_inert": 15, "tp_facts": 4, "structure_scan": 40}
WATCH = """import runpy, sys
def note(event, values):
    if event == "open" and isinstance(values[0], str) and values[2] & 3 == 0:
        sys.__stderr__.write("opened %r\\n" % values[0])
sys.addaudithook(note)
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def facts_of(value, path=""):
    """What an output shows, without the names of places: every (key path, short text or number) in it."""
    if isinstance(value, dict):
        return {fact for key, item in value.items() if key not in ("file", "line", "path") for fact in facts_of(item, path + "." + key)}
    if isinstance(value, list):
        return {fact for item in value for fact in facts_of(item, path + "[]")}
    return {(path, value)}


def shown_facts(options, digest):
    action = Action(options, digest)
    found = {("mode", action.argv[0])} if action.tool == "structure_scan" else set()
    for sha, size in action.record["outputs"].values():
        data = action.blob(sha, size)
        found |= facts_of(json.loads(data)) if data.startswith(b"{") else {("text", line) for line in data.splitlines()}
    return {zlib.crc32(repr(fact).encode()) for fact in found}


def chosen(options, tool):
    """The actions of a tool that show the most facts no action before them shows."""
    digests = [digest for digest, _ in scanner_actions(options.store, tool)]
    with concurrent.futures.ProcessPoolExecutor(options.jobs) as pool:
        left = dict(zip(digests, pool.map(shown_facts, [options] * len(digests), digests, chunksize=8)))
    picked, shown = [], set()
    while left and len(picked) < HARVEST[tool]:
        best = max(left, key=lambda digest: (len(left[digest] - shown), digest))
        if not left[best] - shown:
            break
        shown |= left.pop(best)
        picked.append(best)
    return picked


def case_of(options, digest):
    """The action as a case of replay.py; Python must write what the farm wrote."""
    with Action(options, digest) as action, tempfile.TemporaryDirectory(dir=options.work) as heard:
        program = started_program(action.argv)
        if program:
            path = os.path.join(action.root, program)
            real = os.path.realpath(path)
            if real == path:
                real = path + ".real"
                os.rename(path, real)
            sandbox.write_listener(path, heard, real)
        command = sandbox.python_command(options.gate, action.tool)
        code, stderr, outputs, _ = action.run([sys.executable, "-I", "-B", "-c", WATCH] + command[3:])
        if "exit" in action.record and (code, outputs) != (action.record["exit"], action.expected()):
            raise ValueError("%s: Python does not repeat the farm: %r %r" % (digest, code, stderr[-500:]))
        opened = {ast.literal_eval(line[7:].decode()) for line in stderr.splitlines() if line.startswith(b"opened ")}
        files = {}
        for name in sorted(opened):
            path = os.path.join(action.root, name)
            if not name.startswith("/") and os.path.isfile(path) and not name.endswith((".py", ".pyc")) and name not in outputs:
                with open(path, "rb") as handle:
                    files[name] = handle.read()
        programs = []
        for name in sorted(os.listdir(heard)):
            with open(os.path.join(heard, name), encoding="utf-8") as handle:
                programs.append(ast.literal_eval(handle.read()))
        programs.sort(key=lambda found: found["argv"])
        scripts = [word for word in action.argv if word.endswith("/cscan.py")]
        argv = ["{CSCAN}" if word in scripts else word for word in action.argv]
        return {"tool": action.tool, "name": "%s %s" % (action.record["identity"], digest[:12]), "argv": argv, "files": files,
                "programs": programs, "directories": sorted(os.path.dirname(name) for name in outputs)}


def started_program(argv):
    if "--nm" in argv:
        return argv[argv.index("--nm") + 1]
    return argv[argv.index("--") + 1] if "--" in argv else None


def harvest(options):
    for tool in HARVEST:
        picked = chosen(options, tool) if not options.every else [digest for digest, _ in scanner_actions(options.store, tool)]
        with concurrent.futures.ProcessPoolExecutor(options.jobs) as pool:
            cases = list(pool.map(case_of, [options] * len(picked), picked))
            cases = list(pool.map(sandbox.record, cases, [options.gate] * len(cases)))
        if cases:
            path = os.path.join(options.out, "%s-%s.json.xz" % (options.every or "action", tool))
            store.write(path, cases)
            print("%s: %d cases, %d bytes" % (path, len(cases), os.path.getsize(path)))
    return 0


def times(pairs):
    walls = sorted(wall for wall, _ in pairs)
    return "median %.0f ms, largest %.0f ms" % (walls[len(walls) // 2] * 1000, walls[-1] * 1000)


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("compare", "harvest"))
    parser.add_argument("--store", required=True)
    parser.add_argument("--work", required=True)
    parser.add_argument("--scanner", type=os.path.abspath)
    parser.add_argument("--gate", type=os.path.abspath)
    parser.add_argument("--only")
    parser.add_argument("--out")
    parser.add_argument("--every", metavar="NAME", help="harvest every action, into NAME-<tool>.json.xz")
    parser.add_argument("--jobs", type=int, default=6)
    options = parser.parse_args(argv)
    os.makedirs(options.work, exist_ok=True)
    return compare(options) if options.action == "compare" else harvest(options)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
