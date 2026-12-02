#!/usr/bin/env python3
"""Cases of the generators and mutation tools, recorded from the Python programs and replayed against the C ones.

    python3 -I tests/tool_cases.py record GATE_DIR [TOOL...]        # run the Python programs, write tests/tool_cases/
    python3 -I tests/tool_cases.py run --bin DIR [TOOL...]          # replay against DIR/<tool> (tools/cc_build.sh)
    python3 -I tests/tool_cases.py run TOOL=PATH...                 # the same, each program named (Buck2)

GATE_DIR is a checkout of c-rigor-gate at the frozen commit of docs/parity.md. `record` takes the cases of
`tool_written.py` (written here) and of `tool_harvest.py` (every call the gate's own unit tests make). A case holds the
arguments, the input files, and what Python did: exit code, stdout, stderr and every file that appeared or changed. An
uncaught Python exception is a traceback on stderr: only its last line is kept, and the C program prints that line.
"""

import ast
import base64
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
CASES = os.path.join(HERE, "tool_cases")
SCRIPTS = {"bin2c": "gate/rigor_lib/bin2c.py", "enum2c": "gate/rigor_lib/enum2c.py",
           "mutate_gen": "mutate/gen.py", "pem2c": "third_party/tls_peer/embed_pki.py", "rename_map": "third_party/tls_peer/rename.py",
           "mutate_tool": "mutate/tool.py", "po2c": "gate/rigor_lib/po2c.py", "sim_merge": "gate/rigor_lib/sim_merge.py"}
CSCAN = "@CSCAN@"   # in a case: the path of the gate's cscan.py, which Python loads and C does not read
KILLED = (-9, 137)
SCRATCH_NAME = re.compile(r"/[^ ]*/mutant-[A-Za-z0-9_]+")   # a random name of a scratch directory
PYTHON = "3.12.14"
# Every program is started with an open descriptor and an ignored signal, which it must not hand on to what it runs.
START = ["/bin/sh", "-c", "trap '' PIPE; exec 5</dev/null; exec \"$@\"", "sh"]


def pack(data):
    """Bytes as JSON: text when they are short UTF-8, else base64 of their zlib stream."""
    if data is None:
        return None
    try:
        if len(data) < 600:
            return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    return {"zlib": base64.b64encode(zlib.compress(data, 9)).decode("ascii")}


def unpack(value):
    if value is None:
        return None
    return value.encode("utf-8") if isinstance(value, str) else zlib.decompress(base64.b64decode(value["zlib"]))


def populate(work, files):
    """Write the case's files; a name with a final `/` is a directory, a dict value `{"link": ...}` a symbolic link."""
    for name, value in sorted(files.items()):
        path = os.path.join(work, name)
        os.makedirs(path if name.endswith("/") else os.path.dirname(path), exist_ok=True)
        if name.endswith("/"):
            continue
        if isinstance(value, dict) and "link" in value:
            os.symlink(value["link"], path)
            continue
        data = unpack(value)
        with open(path, "wb") as handle:
            handle.write(data)
        if data.startswith(b"#!"):
            os.chmod(path, 0o755)


def snapshot(work):
    found = {}
    for top, directories, names in os.walk(work):
        for name in names:
            path = os.path.join(top, name)
            if os.path.isfile(path):
                with open(path, "rb") as handle:
                    found[os.path.relpath(path, work)] = handle.read()
    return found


def native(argument):
    return argument.encode("utf-8", "surrogateescape")


def last_line(stderr):
    """The lines of a refusal, or the last line of a traceback."""
    text = stderr.decode("utf-8", "surrogateescape")
    if "Traceback (most recent call last):\n" in text:
        return text.rstrip("\n").split("\n")[-1] + "\n"
    return text


def with_cscan(args, path):
    return [path if word == CSCAN else word for word in args]


def observe(command, case, cscan="no-such-cscan.py"):
    """Run COMMAND + the case's arguments in a fresh directory: what it did, as the case file stores it."""
    work = tempfile.mkdtemp(prefix="tool-case-")
    scratch = tempfile.mkdtemp(prefix="tool-scratch-")
    try:
        populate(work, case["files"])
        before = snapshot(work)
        environment = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "TMPDIR": scratch, "PWD": work}
        done = subprocess.run([native(word) for word in START + command + with_cscan(case["args"], cscan)], cwd=work, env=environment,
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=600)
        if done.returncode in KILLED:
            raise SystemExit("%s was killed: a resource limit is no result" % case["name"])
        after = snapshot(work)
        changed = {name: pack(data) for name, data in after.items() if before.get(name) != data}
        return {"exit": done.returncode, "stdout": done.stdout.decode("utf-8", "surrogateescape"),
                "stderr": SCRATCH_NAME.sub("@SCRATCH@/mutant-@", last_line(done.stderr)), "written": changed, "scratch": sorted(os.listdir(scratch))}
    finally:
        shutil.rmtree(work)
        shutil.rmtree(scratch)


def stored(tool):
    path = os.path.join(CASES, tool + ".json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="ascii") as handle:
        return json.load(handle)


def real_cases(tool):
    """The cases that are inputs of real build actions of the gate: they stay, with what Python does recorded again."""
    return [{key: case[key] for key in ("args", "files", "name")} for case in stored(tool) if case["name"].startswith("real-")]


def key_of(case):
    """What makes two cases the same: not their packed text, which depends on the version of zlib."""
    files = {name: value if isinstance(value, dict) and "link" in value else unpack(value) for name, value in case["files"].items()}
    return repr((case["args"], sorted(files.items())))


def unrecorded(tool, cases):
    """The names of the cases of `tool_written.py` that the case file of TOOL does not hold."""
    import tool_written
    recorded = {key_of(case) for case in cases}
    return [case["name"] for case in tool_written.cases(tool) if key_of(case) not in recorded]


def original(gate, tool, case):
    """The Python program of a case. `collect-perf` is a text in the gate's rules, which takes its two files without options."""
    if tool != "mutate_tool" or case["args"][:1] != ["collect-perf"]:
        return [sys.executable, "-I", "-B", os.path.join(gate, SCRIPTS[tool])]
    with open(os.path.join(gate, "rules/mutate.bzl"), encoding="utf-8") as handle:
        text = ast.literal_eval(re.search(r'^_PERF_COLLECT = (""".*?""")$', handle.read(), re.MULTILINE | re.DOTALL).group(1))
    return [sys.executable, "-I", "-B", "-c", "import sys\nsys.argv = ['', sys.argv[3], sys.argv[5]]\n" + text]


def record(gate, tools):
    import tool_harvest
    import tool_written
    if platform.python_version() != PYTHON:
        raise SystemExit("record with CPython %s, not %s" % (PYTHON, platform.python_version()))
    gate = os.path.abspath(gate)
    os.makedirs(CASES, exist_ok=True)
    for tool in tools:
        kept, seen = [], set()
        for case in real_cases(tool) + tool_written.cases(tool) + tool_harvest.cases(tool, gate):
            if key_of(case) in seen:
                continue
            seen.add(key_of(case))
            kept.append(dict(case, expected=observe(original(gate, tool, case), case, os.path.join(gate, "gate/rigor_lib/cscan.py"))))
        with open(os.path.join(CASES, tool + ".json"), "w", encoding="ascii") as handle:
            handle.write("[\n" + ",\n".join(json.dumps(case, sort_keys=True) for case in kept) + "\n]\n")
        print("%s: %d cases" % (tool, len(kept)))
    return 0


def differences(expected, got):
    return ["%s: expected %.300r, got %.300r" % (key, expected[key], got[key]) for key in sorted(expected) if expected[key] != got[key]]


def run(programs):
    failed = 0
    for tool, program in programs:
        cases, missed = stored(tool), 0
        for case in cases:
            problems = differences(case["expected"], observe([os.path.abspath(program)], case))
            missed += bool(problems)
            for problem in problems:
                print("%s %s: %s" % (tool, case["name"], problem))
        for name in unrecorded(tool, cases):
            missed += 1
            print("%s %s: not recorded" % (tool, name))
        print("%s: %d cases, %d differ" % (tool, len(cases), missed))
        failed += missed
    return 1 if failed else 0


def main(argv):
    if len(argv) >= 2 and argv[0] == "record":
        return record(argv[1], argv[2:] or sorted(SCRIPTS))
    if len(argv) >= 3 and argv[:2] == ["run", "--bin"]:
        return run([(tool, os.path.join(argv[2], tool)) for tool in argv[3:] or sorted(SCRIPTS)])
    if len(argv) >= 2 and argv[0] == "run" and all("=" in word for word in argv[1:]):
        return run([tuple(word.split("=", 1)) for word in argv[1:]])
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
