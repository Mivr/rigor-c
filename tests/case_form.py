"""Cases of the programs that run as build actions, in the form of `tests/replay` (tests/cases/README.md). Goes with the Python gate.

    python3 -I tests/case_form.py tools GATE OLD_DIR OUT_DIR    # the recordings of tool_cases.py: the files TOOL.json of OLD_DIR
    python3 -I tests/case_form.py scans GATE OLD_DIR OUT_DIR STORE...    # those of harvest.py, actions.py and written.py (scan/store.py), with the environment and argument files of STORE
    python3 -I tests/case_form.py probes GATE OLD_FILE OUT_DIR    # those of probe.py record

OLD_DIR and OLD_FILE were tests/tool_cases, tests/scan/data and tests/scan/probes/probe.json.xz at 33ffa655.

The inputs are the old ones. The expected side is what the Python gate says to them now, through `tests/replay`, and it must be what was recorded.
"""
import glob
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path[:0] = [HERE, os.path.join(HERE, "scan")]
import probe  # noqa: E402  (siblings: python3 -I leaves the script's directory off sys.path)
import sandbox  # noqa: E402
import store  # noqa: E402
import tool_cases  # noqa: E402

STAND_IN = os.path.join(HERE, "cases", "stand_in")
ENVIRONMENT = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8", "TMPDIR": "@WORK@/tmp"}
IGNORED, OPENED = "trap '' PIPE", "exec 5< /dev/null"   # what a program must not hand on to those it starts
FARM = "trap '' XFSZ"   # a worker of the farm ignores this signal, and gives an action no variable but BUCK_SCRATCH_PATH


def word(value):
    """VALUE as a word of shell, with @CASE@ and @WORK@ as the directories of the run."""
    def quoted(text):
        if not re.search(r"[^ -~]", text):
            return shlex.quote(text) if text else ""
        return "$'%s'" % "".join(chr(byte) if 32 <= byte < 127 and byte not in b"'\\" else "\\%03o" % byte for byte in text.encode("utf-8", "surrogateescape"))
    parts = re.split("(@CASE@|@WORK@)", value)
    return "".join('"$%s"' % part.strip("@") if part in ("@CASE@", "@WORK@") else quoted(part) for part in parts) or "''"


def run_text(program, arguments, environment, directories=(), marked=(), before=()):
    """The `run` of a case: what git does not keep, the command as it is started, and what it leaves in its scratch directory."""
    lines = ['mkdir "$WORK/tmp"'] + ["mkdir -p " + word(name) for name in sorted(directories)]
    lines += ['sed -i "s|@CASE@|$CASE|g" ' + word(name) for name in sorted(marked)]
    settings = ["%s=%s" % (name, word(value)) for name, value in environment.items()]
    command = " ".join(["env -i"] + settings + ['"$BIN/%s"' % program] + [word(argument) for argument in arguments])
    return "\n".join(lines + list(before) + [command, "code=$?", 'ls -A "$WORK/tmp" >&2', 'exit "$code"']) + "\n"


def write(path, data, executable=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as file:
        file.write(data if isinstance(data, bytes) else data.encode("utf-8", "surrogateescape"))
    if executable:
        os.chmod(path, 0o755)


class Collection:
    """A directory of cases, which becomes one stream."""

    def __init__(self, gate, scratch):
        self.scratch = tempfile.mkdtemp(prefix="cases-", dir=scratch)
        self.tree = os.path.join(self.scratch, "tree")
        self.programs = os.path.join(self.scratch, "python")
        self.names = []
        subprocess.run([sys.executable, "-I", os.path.join(HERE, "python_bin.py"), gate, self.programs], check=True)

    def add(self, name, run):
        """A new case with this `run`: its directory."""
        write(os.path.join(self.new(name), "run"), run)
        return os.path.join(self.tree, "before", name)

    def new(self, name):
        """The directory of a new case."""
        assert re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name) and name not in self.names, name
        self.names.append(name)
        return os.path.join(self.tree, "before", name)

    def learn(self):
        """Have the Python gate run the cases that have a `programs/real`, and keep the answers it got as inputs."""
        names = [name for name in self.names if os.path.exists(os.path.join(self.tree, "before", name, "programs", "real"))]
        if not names:
            return
        for name in names:
            write(os.path.join(self.tree, "before", name, "cpu"), "600 the real toolchain answers\n")
        self.accept(names)
        for name in names:
            programs = os.path.join(self.tree, "before", name, "programs")
            shutil.rmtree(programs)
            shutil.copytree(os.path.join(self.tree, "after", name, "programs"), programs)
            for left in glob.glob(os.path.join(programs, "real*")):
                os.unlink(left)
            os.unlink(os.path.join(self.tree, "before", name, "cpu"))
        shutil.rmtree(os.path.join(self.tree, "after"))

    def record(self):
        """The Python gate says what is right. A case in which it needs more than the replay's 2 s of the processor gets more, with the reason."""
        self.learn()
        self.accept(self.names)
        for seconds in (10, 60, 300):
            slow = [name for name in self.names if self.after(name, "exit") == b"137\n"]
            if not slow:
                return
            for name in slow:
                for side in ("before", "after"):
                    write(os.path.join(self.tree, side, name, "cpu"), "%d the Python gate needs more than 2 s for this input\n" % seconds)
            self.accept(slow)

    def accept(self, names):
        shutil.copytree(os.path.join(self.tree, "before"), os.path.join(self.tree, "after"), symlinks=True)
        for name in self.names:
            write(os.path.join(self.tree, "after", name, "exit"), "not run\n")
        self.replay("accept", self.programs, self.tree, *names)

    @staticmethod
    def replay(*words):
        done = subprocess.run([os.path.join(HERE, "replay"), *words], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
        if done.returncode:
            raise SystemExit("replay %s: %s" % (words[0], done.stdout[-2000:].decode("utf-8", "replace")))

    def after(self, name, path):
        """The bytes of a file after the run, or None."""
        full = os.path.join(self.tree, "after", name, path)
        if not os.path.isfile(full):
            return None
        with open(full, "rb") as file:
            return file.read()

    def files(self, side, name):
        """{path: bytes} of the directory `case`."""
        top = os.path.join(self.tree, side, name, "case")
        return {os.path.relpath(os.path.join(directory, file), top): self.after(name, os.path.relpath(os.path.join(directory, file), os.path.join(self.tree, "after", name)))
                if side == "after" else open(os.path.join(directory, file), "rb").read()
                for directory, _, files in os.walk(top) for file in files if not os.path.islink(os.path.join(directory, file))}

    def close(self, out, name):
        os.makedirs(out, exist_ok=True)
        self.replay("close", self.tree, os.path.join(out, name + ".cases"))
        shutil.rmtree(self.scratch)
        print("%s: %d cases" % (name, len(self.names)))


def plain(name):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-.")


class Names:
    """Names that a case can have, each once."""

    def __init__(self):
        self.seen = set()

    def new(self, name):
        name, count = plain(name) or "empty", 1
        while name + ("-%d" % count if count > 1 else "") in self.seen:
            count += 1
        name += "-%d" % count if count > 1 else ""
        self.seen.add(name)
        return name


def same(name, what, recorded, now):
    if recorded != now:
        raise SystemExit("%s: the Python gate does not repeat its recorded %s:\n%.2000r\n%.2000r" % (name, what, recorded, now))


def write_tool_case(directory, tool, case):
    directories = {path.rstrip("/") for path in case["files"] if path.endswith("/")}
    arguments = ["unread" if argument == tool_cases.CSCAN else argument for argument in case["args"]]
    write(os.path.join(directory, "run"), run_text(tool, arguments, ENVIRONMENT, directories, before=(IGNORED, OPENED)))
    tool_cases.populate(os.path.join(directory, "case"), {path: value for path, value in case["files"].items() if not path.endswith("/")})


def check_tool_case(collection, name, case):
    """What was recorded then is what Python says now: the exit code, stdout, stderr and every file that is new or changed."""
    wanted = case["expected"]
    texts = [(collection.after(name, stream) or b"").decode("utf-8", "surrogateescape") for stream in ("stdout", "stderr")]
    before, after = collection.files("before", name), collection.files("after", name)
    written = {path: data for path, data in after.items() if before.get(path) != data}
    same(name, "exit", wanted["exit"], int(collection.after(name, "exit")))
    same(name, "stdout", wanted["stdout"], texts[0])
    same(name, "stderr", wanted["stderr"].replace("@SCRATCH@/mutant-@", "@WORK@/tmp/mutant-XXXXXX"), texts[1])
    same(name, "files", {path: tool_cases.unpack(value) for path, value in wanted["written"].items()}, written)


def tools(gate, old, out):
    for tool in sorted(tool_cases.SCRIPTS):
        with open(os.path.join(old, tool + ".json"), encoding="ascii") as file:
            cases = json.load(file)
        collection, names = Collection(gate, None), Names()
        named = [(names.new(case["name"]), case) for case in cases]
        for name, case in named:
            write_tool_case(collection.new(name), tool, case)
        collection.record()
        for name, case in named:
            check_tool_case(collection, name, case)
        collection.close(out, tool)


REAL = """#!%s -IB
import sys
sys.path[:0] = [%r, %r]
import case_form
case_form.answer(*sys.argv[1:])
"""


def mark(data):
    return data.replace(sandbox.ROOT_MARK, b"@CASE@")


def answer(directory, program, *words):
    """The `programs/real` of a recorded scanner case: the answer that was recorded, found as sandbox.play finds it."""
    with open("../programs/real.json", encoding="ascii") as file:
        programs = json.load(file)
    wanted, overlay = sandbox.stable_argv([program, *words])
    for known in programs:
        if [part.replace("{ROOT}", os.getcwd()) for part in known["argv"][1:]] == wanted[1:] and (
                overlay is None or known["overlay"] in (sandbox.ANY_OVERLAY, sandbox.overlay_digest(overlay))):
            for name, text in known["files"].items():
                write(os.path.join(directory, name), text.encode("latin-1"))
            return


def recorded_answers(programs, action):
    found = []
    for known in programs:
        files = {"exit": b"%d\n" % known["code"], **{stream: mark(known[stream]) for stream in ("stdout", "stderr") if known[stream]}}
        files.update({"wrote": mark(data) for data in known["writes"].values()})
        found.append({"argv": known["argv"], "overlay": sandbox.ANY_OVERLAY if action else known["overlay"], "files": {name: data.decode("latin-1") for name, data in files.items()}})
    return found


class Store:
    """Captured build actions (scan/actions.py): the environment and the argument files of one."""

    def __init__(self, directories):
        self.paths = {name[:12]: os.path.join(top, "actions", name) for top in directories for name in os.listdir(os.path.join(top, "actions"))}

    def action(self, name):
        with open(self.paths[name], encoding="utf-8") as file:
            return json.load(file)

    def blob(self, name, path):
        _, digest, size, *_ = self.action(name)["inputs"][os.path.normpath(path)]
        top = os.path.dirname(os.path.dirname(self.paths[name]))
        return open(os.path.join(top, "blobs", digest[:2], digest), "rb").read() if size else b""

    def check(self, name, after):
        """The case wrote what the farm wrote. The farm keeps nothing of an action that failed."""
        empty = hashlib.sha256(b"").hexdigest()
        if "exit" in self.action(name):
            same(name, "outputs", {path: entry[0] or empty for path, entry in self.action(name)["outputs"].items()},
                 {path: hashlib.sha256(after.get(path, b"missing")).hexdigest() for path in self.action(name)["outputs"]})


def place(directory, files, executables=()):
    """Write {path: bytes} below the `case` of DIRECTORY: the paths in which @CASE@ stands for the run's directory, and the directories they go through."""
    marked, through = [], set()
    for path, data in files.items():
        plain_path = os.path.normpath(path)
        if plain_path != path:
            through.add(path[:path.rindex("/..")])
        write(os.path.join(directory, "case", plain_path), mark(data), path in executables)
        if sandbox.ROOT_MARK in data:
            marked.append(plain_path)
    return marked, through


def write_scan_case(directory, case, action=None):
    """A run of rigor-scan. ACTION is (store, digest) for a captured build action: it runs as a worker of the farm starts it."""
    arguments = [{"{CSCAN}": "unread"}.get(argument, argument).replace("{ROOT}", "@CASE@") for argument in case["argv"]]
    environment, before, files = ENVIRONMENT, (), dict(case["files"])
    if action:
        environment, before = {**action[0].action(action[1])["env"], "TMPDIR": "@WORK@/tmp"}, (FARM,)
        files.update({argument[1:]: action[0].blob(action[1], argument[1:]) for argument in case["argv"] if argument.startswith("@")})
    marked, through = place(directory, files, case.get("executables", ()))
    if case.get("programs"):
        for program in {known["argv"][0].replace("{ROOT}/", "") for known in case["programs"]}:
            write(os.path.join(directory, "case", program), open(STAND_IN, "rb").read(), True)
        write(os.path.join(directory, "programs", "real.json"), json.dumps(recorded_answers(case["programs"], action)))
        write(os.path.join(directory, "programs", "real"), REAL % (sys.executable, HERE, os.path.join(HERE, "scan")), True)
    wanted = {path for path in through | set(case.get("directories", ())) if "{ROOT}" not in path}
    missing = {path for path in wanted if not os.path.isdir(os.path.join(directory, "case", path)) and not any(other.startswith(path + "/") for other in wanted)}
    write(os.path.join(directory, "run"), run_text("rigor-scan", [case["tool"]] + arguments, environment, missing, marked, before))


def check_scan_case(collection, name, case):
    """As for the tools. Of a refusal by argparse and of a traceback only the last line was recorded."""
    def unmark(data):
        return data.replace(b"@WORK@/tmp/inert-XXXXXX", b"{ROOT}/.tmp/inert-*").replace(b"@CASE@", sandbox.ROOT_MARK)
    before, after = collection.files("before", name), collection.files("after", name)
    same(name, "stderr", case["stderr"], unmark(sandbox.SCRATCH.sub(b"/inert-*", sandbox.last_error(collection.after(name, "stderr") or b""))))
    same(name, "exit", case["exit"], int(collection.after(name, "exit")))
    same(name, "files", case["outputs"], {path: unmark(data) for path, data in after.items() if before.get(path) != data})


def scans(gate, old, out, *stores):
    captured = Store(stores)
    for path in sorted(glob.glob(os.path.join(old, "*.json.xz"))):
        kind = os.path.basename(path)[:-len(".json.xz")]
        collection, names = Collection(gate, None), Names()
        named = [(names.new(case["name"].split(" ")[-1] if kind.startswith(("action", "refused")) else case["name"]), case) for case in store.read(path)]
        for name, case in named:
            write_scan_case(collection.new(name), case, (captured, name) if kind.startswith(("action", "refused")) else None)
        collection.record()
        for name, case in named:
            if kind.startswith("action"):
                captured.check(name, collection.files("after", name))
            if b"no recorded program" not in case["stderr"]:   # the old stand-in failed in all captured actions of facts_inert
                check_scan_case(collection, name, case)
        collection.close(out, kind)


def probes(gate, old, out):
    """Requests to single modules (scan/probe.c), one in each line, and the answers of the Python functions (scan/probe.py), one in each line."""
    requests, expected = store.read(old)
    answers = probe.python_answers(probe.load_cscan(gate), requests)
    same("probe", "answers", expected, json.loads(json.dumps(answers)))
    close_probes(out, "probe", requests, expected)


def close_probes(out, name, requests, expected):
    """A stream with a case for each kind of request."""
    tree = tempfile.mkdtemp(prefix="cases-")
    for kind in sorted({request["probe"] for request in requests}):
        lines = [[json.dumps(value, sort_keys=True, separators=(",", ":")) for value in pair]
                 for pair in zip(requests, expected) if pair[0]["probe"] == kind]
        for side in ("before", "after"):
            write_probe_case(os.path.join(tree, side, kind), [request for request, _ in lines])
        write(os.path.join(tree, "after", kind, "exit"), "0\n")
        write(os.path.join(tree, "after", kind, "stdout"), "".join(answer + "\n" for _, answer in lines))
    Collection.replay("close", tree, os.path.join(out, name + ".cases"))
    shutil.rmtree(tree)


def write_probe_case(directory, lines):
    write(os.path.join(directory, "run"), '"$BIN/scan-probe" requests.json\n')
    write(os.path.join(directory, "case", "requests.json"), "[\n" + ",\n".join(lines) + "\n]\n")


if __name__ == "__main__":
    {"tools": tools, "scans": scans, "probes": probes}[sys.argv[1]](*map(os.path.abspath, sys.argv[2:]))
