"""One recorded run of a fact scanner: its arguments, input files and the programs it starts, and what it must do.

A case is a dictionary:
  tool      cscan, facts_modes, facts_inert, tp_facts or structure_scan
  argv      the arguments of the Python script (`{ROOT}` stands for the sandbox directory
            and `{CSCAN}` for the path of cscan.py, which only the Python scanners load)
  files     {path below the sandbox: bytes}
  executables [paths of files that are programs of their own]
  programs  [{argv, code, stdout, stderr, writes: {path: bytes}, overlay}] the programs it may start, in any order
  exit, stderr, outputs: {path: bytes}   the expected result (`record` fills them in from the Python scanner)

The programs are played by this file itself (`play`): nothing of a toolchain is needed to run a case.
"""

import ast
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile

SCRIPTS = {"cscan": "gate/rigor_lib/cscan.py", "facts_modes": "gate/rigor_lib/facts_modes.py",
           "facts_inert": "gate/rigor_lib/facts_inert.py", "tp_facts": "third_party/tp_facts.py",
           "structure_scan": "gate/rigor_lib/structure_scan.py"}
PROGRAMS = ".programs"
ROOT_MARK = b"{ROOT}"
TIMEOUT = 300
PATH = os.environ.get("PATH") or "/usr/local/bin:/usr/bin:/bin"
PYTHON = sys.executable or shutil.which("python3", path=PATH)
SCRATCH = re.compile(rb"/inert-\w+")
SCRATCH_MARK = "{SCRATCH}"
ANY_OVERLAY = "any"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def overlay_digest(overlay):
    """What an inert run puts before the compiler: the overlay and every copy it names, without the scratch directory."""
    scratch = os.path.dirname(overlay)
    with open(overlay, "rb") as handle:
        text = handle.read()
    found = [text.replace(scratch.encode(), SCRATCH_MARK.encode())]
    for root in json.loads(text)["roots"]:
        with open(root["external-contents"], "rb") as handle:
            found.append(handle.read())
    return digest(b"\0".join(found).replace(os.getcwd().encode(), ROOT_MARK))


def stable_argv(argv):
    """The command of a started program without its scratch directory, and the overlay it names (or None)."""
    if "-ivfsoverlay" not in argv:
        return argv, None
    at = argv.index("-ivfsoverlay") + 1
    return argv[:at] + [SCRATCH_MARK] + argv[at + 1:], argv[at]


def play(directory, argv):
    """Be the program `argv`: answer as recorded, or fail with a status no recorded program has."""
    with open(os.path.join(directory, "programs.json"), encoding="utf-8") as handle:
        programs = json.load(handle)
    wanted, overlay = stable_argv(argv)
    for program in programs:
        if program["argv"][1:] == wanted[1:] and (overlay is None or program["overlay"] in (ANY_OVERLAY, overlay_digest(overlay))):
            for path, name in program["writes"].items():
                shutil.copyfile(os.path.join(directory, name), path)
            for stream, descriptor in (("stderr", 2), ("stdout", 1)):
                with open(os.path.join(directory, program[stream]), "rb") as handle:
                    write_all(descriptor, handle.read())
            return program["code"]
    sys.stderr.write("no recorded program: %r\n" % (wanted,))
    return 99


def listen(directory, real, argv):
    """Run the program `real` as `argv` and keep what it answers: the other half of `play`."""
    done = subprocess.run([argv[0] if real.endswith(".real") else real] + argv[1:], executable=real, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    stable, overlay = stable_argv(argv)
    written = {}
    if "-o" in argv and os.path.exists(argv[argv.index("-o") + 1]):
        with open(argv[argv.index("-o") + 1], "rb") as handle:
            written[argv[argv.index("-o") + 1]] = handle.read()
    answer = {"argv": stable, "overlay": overlay and overlay_digest(overlay), "code": done.returncode, "stdout": done.stdout,
              "stderr": done.stderr, "writes": written}
    with open(tempfile.mktemp(dir=directory), "xb") as handle:
        handle.write(repr(answer).encode())
    write_all(2, done.stderr)
    write_all(1, done.stdout)
    return done.returncode


def write_listener(path, directory, real):
    """Put a program at `path` that is `real`, and is listened to."""
    script = "#!%s -IS\nimport sys\nsys.path.insert(0, %r)\nimport sandbox\nsys.exit(sandbox.listen(%r, %r, sys.argv))\n" % (
        PYTHON, os.path.dirname(os.path.abspath(__file__)), directory, real)
    if os.path.lexists(path):
        os.unlink(path)
    write_file(path, script.encode(), stat.S_IRWXU)


def heard(directory):
    """What the programs listened to answered, in the order of their arguments."""
    found = []
    for name in os.listdir(directory):
        with open(os.path.join(directory, name), encoding="utf-8") as handle:
            found.append(ast.literal_eval(handle.read()))
    return sorted(found, key=lambda program: program["argv"])


def started_program(argv):
    """The program the arguments of a scanner have it start, or None."""
    if "--nm" in argv:
        return argv[argv.index("--nm") + 1]
    return argv[argv.index("--") + 1] if argv[-1] != "--" and "--" in argv else None


def write_all(descriptor, data):
    view = memoryview(data)
    while view:
        view = view[os.write(descriptor, view):]


def write_file(path, data, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    os.chmod(path, mode)


def write_programs(root, programs):
    """The recorded answers below `.programs`, and one player at every path the case starts a program by."""
    directory = os.path.join(root, PROGRAMS)
    os.makedirs(directory)
    listed = []

    def keep(data):
        name = digest(data)
        write_file(os.path.join(directory, name), data.replace(ROOT_MARK, root.encode()))
        return name
    for program in programs:
        listed.append({"argv": [a.replace(ROOT_MARK.decode(), root) for a in program["argv"]], "code": program["code"],
                       "stdout": keep(program["stdout"]), "stderr": keep(program["stderr"]),
                       "overlay": program.get("overlay"),
                       "writes": {path: keep(data) for path, data in program.get("writes", {}).items()}})
    write_file(os.path.join(directory, "programs.json"), json.dumps(listed).encode())
    player = "#!%s -IS\nimport sys\nsys.path.insert(0, %r)\nimport sandbox\nsys.exit(sandbox.play(%r, sys.argv))\n" % (
        PYTHON, os.path.dirname(os.path.abspath(__file__)), directory)
    for name in {program["argv"][0] for program in listed}:
        write_file(os.path.join(root, name), player.encode(), stat.S_IRWXU)


class Sandbox:
    """A fresh project root with the files of a case."""

    def __init__(self, case, scratch=None):
        self.case = case
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="scan-", dir=scratch))

    def __enter__(self):
        for path, data in self.case["files"].items():
            mode = stat.S_IRWXU if path in self.case.get("executables", ()) else 0o644
            write_file(os.path.join(self.root, path), data.replace(ROOT_MARK, self.root.encode()), mode)
        for path in self.case.get("directories", ()):
            os.makedirs(os.path.join(self.root, path), exist_ok=True)
        write_programs(self.root, self.case.get("programs", []))
        os.makedirs(os.path.join(self.root, ".tmp"))
        return self

    def __exit__(self, *_):
        shutil.rmtree(self.root, ignore_errors=True)

    def mark(self, data):
        return data.replace(self.root.encode(), ROOT_MARK)

    def run(self, command, cscan, timeout=TIMEOUT):
        """{exit, stderr, outputs} of `command` with the arguments of the case."""
        before = self.listing()
        argv = [a.replace(ROOT_MARK.decode(), self.root).replace("{CSCAN}", cscan) for a in self.case["argv"]]
        env = {"PATH": PATH, "TMPDIR": os.path.join(self.root, ".tmp"), "LC_ALL": "C.UTF-8",
               "ASAN_OPTIONS": "detect_leaks=1"}
        done = subprocess.run(command + argv, cwd=self.root, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              timeout=timeout, check=False)
        outputs = {path: self.mark(data) for path, data in self.listing().items() if before.get(path) != data}
        left = os.listdir(os.path.join(self.root, ".tmp"))
        if left:
            outputs[".tmp"] = repr(sorted(left)).encode()
        return {"exit": done.returncode, "stderr": last_error(SCRATCH.sub(b"/inert-*", self.mark(done.stderr))), "outputs": outputs}

    def listing(self):
        found = {}
        for directory, names, files in os.walk(self.root):
            if directory == self.root:
                names[:] = [name for name in names if name not in (PROGRAMS, ".tmp")]
            for name in files:
                path = os.path.join(directory, name)
                with open(path, "rb") as handle:
                    found[os.path.relpath(path, self.root)] = handle.read()
        return found


def last_error(stderr):
    """The error line a caller can rely on: the last line of a traceback or of argparse's usage, else all of it."""
    if stderr.startswith((b"Traceback ", b"Exception in thread", b"usage: ")) and b"usage: facts_modes.py" not in stderr:
        return b"".join(stderr.rstrip(b"\n").split(b"\n")[-1:]) + b"\n"
    return stderr


def python_command(gate, tool, python=PYTHON):
    return [python, "-I", "-B", os.path.join(gate, SCRIPTS[tool])]


def record(case, gate, scratch=None, timeout=TIMEOUT):
    """The case with what the Python scanner of the checkout `gate` does."""
    with Sandbox(case, scratch) as box:
        return dict(case, **box.run(python_command(gate, case["tool"]), os.path.join(gate, SCRIPTS["cscan"]), timeout))


def check(case, scanner, scratch=None, timeout=TIMEOUT):
    """The problems of the C scanner with one case: [] when it does what Python did."""
    with Sandbox(case, scratch) as box:
        got = box.run([scanner, case["tool"]], "cscan.py", timeout)
    return ["%s: expected %r, got %r" % (key, shorten(case[key], got[key]), shorten(got[key], case[key]))
            for key in ("exit", "stderr", "outputs") if case[key] != got[key]]


def shorten(value, other):
    """A value for a message: of two long texts, the place where they part."""
    if isinstance(value, dict):
        return {k: shorten(v, other.get(k, b"")) for k, v in value.items() if v != other.get(k)}
    if not isinstance(value, bytes) or not isinstance(other, bytes) or len(value) < 400:
        return value
    at = next((i for i, (a, b) in enumerate(zip(value, other)) if a != b), min(len(value), len(other)))
    return value[max(0, at - 150):at + 150]
