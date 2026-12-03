"""The scratch world a command case runs in: files, throwaway keys, signatures, a small git repository, and the programs
the commands start. `tests/command_cases.py` records and replays the cases, `tests/command_fuzz.py` makes random ones.

Keys are made for each run and never leave the scratch directory. They come from the real `ssh-keygen` (`signer="real"`)
or from a stand-in program of the same command line (`signer="stand-in"`), which also writes down how it was called: the
arguments, the environment and the sha256 of its standard input. The farm's workers have no passwd entry, so the real
program refuses to run there.
"""

import base64
import hashlib
import json
import os
import re
import resource
import shlex
import shutil
import signal
import stat
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROBE = "@probe"
PROBE_PROGRAM = None   # `command-probe` beside `rigor` by default
# The environment of a farm action has no PATH.
SYSTEM_PATH = os.environ.get("PATH", "/usr/bin:/bin")
# PATHs that lead only to planted programs: rigor-c searches the default instead.
DEFAULT_PATH = "/usr/bin:/bin"
NO_PATHS = (None, "", ":", ".", "near", "::near/:.")

STAND_IN = r'''#!%(python)s -IS
import base64, hashlib, json, os, sys
LOG = %(log)r
def public(text):
    return "ssh-ed25519 " + base64.b64encode(hashlib.sha256(text).digest()).decode()
def read(path):
    with open(path, "rb") as handle:
        return handle.read()
args = sys.argv[1:]
data = sys.stdin.buffer.read()
with open(LOG, "a") as log:
    log.write(json.dumps([["ssh-keygen"] + args, sorted([k, v] for k, v in os.environ.items() if k not in ("PATH", "LC_CTYPE")),
                          hashlib.sha256(data).hexdigest()]) + "\n")
action = args[1]
named = dict(zip(args[2::2], args[3::2]))
rest = args[-1] if len(args) %% 2 else None
def signature(path):
    lines = read(path).decode("latin-1").split("\n")
    if len(lines) != 5 or lines[0] != "STAND-IN SIGNATURE" or lines[4]:
        sys.exit(255)
    return lines[1:4]
def listed(path):
    for line in read(path).decode("latin-1").split("\n"):
        fields = line.split()
        if fields and not fields[0].startswith("#") and len(fields) >= 3:
            at = 2 if fields[1].startswith("namespaces=") else 1
            spaces = fields[1][len('namespaces="'):-1].split(",") if at == 2 else None
            yield fields[0], spaces, " ".join(fields[at:at + 2])
try:
    if action == "sign":
        secret = read(named["-f"])
        if not secret.startswith(b"STAND-IN KEY "):
            sys.exit(255)
        signed = data if rest is None else read(rest)
        text = "\n".join(["STAND-IN SIGNATURE", public(secret), named["-n"], hashlib.sha256(signed).hexdigest(), ""])
        if rest is None:
            sys.stdout.write(text)
        else:
            with open(rest + ".sig", "w") as out:
                out.write(text)
        sys.exit(0)
    key, space, digest = signature(named["-s"])
    if action == "check-novalidate":
        sys.exit(0 if space == named["-n"] and digest == hashlib.sha256(data).hexdigest() else 255)
    owners = [(name, spaces) for name, spaces, text in listed(named["-f"]) if text == key]
    if action == "find-principals":
        sys.stdout.write("".join(name + "\n" for name, _ in owners[:1]))
        sys.exit(0 if owners else 255)
    good = any(name == named["-I"] and (spaces is None or space in spaces) for name, spaces in owners) and space == named["-n"] and digest == hashlib.sha256(data).hexdigest()
    sys.exit(0 if good else 255)
except (OSError, KeyError, IndexError):
    sys.exit(255)
'''

GIT_WRAPPER = r'''#!%(python)s -IS
import json, os, sys
with open(%(log)r, "a") as log:
    log.write(json.dumps([["git"] + sys.argv[1:], sorted([k, v] for k, v in os.environ.items() if k not in ("PATH", "LC_CTYPE"))]) + "\n")
os.environ.pop("LC_CTYPE", None)
os.execv(%(git)r, ["git"] + sys.argv[1:])
'''

GIT_ENVIRONMENT = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "Test",
                   "GIT_AUTHOR_EMAIL": "test@example.invalid", "GIT_COMMITTER_NAME": "Test",
                   "GIT_COMMITTER_EMAIL": "test@example.invalid", "GIT_AUTHOR_DATE": "1700000000 +0000",
                   "GIT_COMMITTER_DATE": "1700000000 +0000", "LC_ALL": "C"}
NAMESPACES = ("c-rigor-gate", "c-rigor-gate-human", "c-rigor-gate-verdict", "git", "other")
# git's advice, worded differently by each version.
GIT_HINTS = re.compile(r"(hint:[^\n]*\n)+")
# The usage texts that differ on purpose: the command lists, and the commands that take approvals without the two options
# of the mechanisms no gate uses (`--signer-roles`, `--ledger`).
OWN_USAGE = re.compile(r"usage: rigor ((approvals )?\[-h\](\n +| )\{[a-z,-]+\}(\n +| )\.\.\.|(approvals resolve|ratchet|suppressions|mutants) \[-h\].*(\n .*)+)\n")


def ssh_keygen_works(scratch):
    """Whether the real program can make a key here (it needs a passwd entry for the user)."""
    if shutil.which("ssh-keygen") is None:
        return False
    key = os.path.join(scratch, "probe-key")
    return subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], capture_output=True).returncode == 0


# What rigor-c gives git beyond the Python gate, on purpose: with `diff.relative` and `core.worktree` a repository hides changes,
# and one that says it is a partial clone has git run the command of its configuration to fetch what is missing.
OWN_WORDS = ("--no-relative",)
OWN_SETTINGS = (["GIT_NO_LAZY_FETCH", "1"],)

# How every call of git starts.
GIT_START = ("GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GIT_GRAFT_FILE=/dev/null GIT_NO_REPLACE_OBJECTS=1 GIT_TERMINAL_PROMPT=0 LC_ALL=C "
             "git --literal-pathspecs -c core.fsmonitor=false -c core.hooksPath=/dev/null -C ")


def shown_call(words, settings, *data):
    """A recorded call as one line of a shell, with the sha256 of its standard input."""
    settings = [name + "=" + shlex.quote(value) for name, value in settings if [name, value] not in OWN_SETTINGS]
    line = " ".join(settings + [shlex.join(word for word in words if word not in OWN_WORDS)] + ["< " + digest for digest in data])
    return "@GIT@ " + line[len(GIT_START):] if line.startswith(GIT_START) else line


class World:
    """One scratch directory. Paths are relative to it."""

    def __init__(self, root, signer):
        os.umask(0o022)
        self.root = os.path.realpath(root)
        self.signer = signer
        self.keys = {}
        self.requests = 0
        self.installed = False
        self.logs_git = False
        self.hidden = ["bin", "keys", "calls.log", "gate/rigor", "gate/rigor_lib", "gate/programs"]
        self.path = SYSTEM_PATH
        self.environment = {}
        self.worsen = None   # what only rigor-c meets (a function of its environment): it must answer as Python does without it
        self.file_limit = None
        os.makedirs(self.at("bin"))
        os.makedirs(self.at("keys"))
        if signer == "stand-in":
            self.program("ssh-keygen", STAND_IN % {"python": self.python(), "log": self.at("calls.log")})

    @staticmethod
    def python():
        return os.path.realpath(shutil.which("python3"))

    def at(self, name):
        return os.path.join(self.root, name)

    def program(self, name, text):
        path = self.at(os.path.join("bin", name))
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.chmod(path, 0o755)

    def watch_git(self):
        """Write down every git call too."""
        if self.signer == "stand-in":
            self.program("git", GIT_WRAPPER % {"python": self.python(), "log": self.at("calls.log"), "git": shutil.which("git")})

    def write(self, name, data=b""):
        path = os.path.join(os.fsencode(self.root), os.fsencode(name))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data.encode("utf-8") if isinstance(data, str) else data)
        return self.at(name)

    def read(self, name):
        with open(self.at(name), "rb") as handle:
            return handle.read()

    def missing(self, name):
        return not os.path.lexists(self.at(name))

    def mkdir(self, name):
        os.makedirs(self.at(name), exist_ok=True)
        return self.at(name)

    def link(self, name, target):
        os.makedirs(os.path.dirname(self.at(name)), exist_ok=True)
        os.symlink(target, self.at(name))
        return self.at(name)

    # ------------------------------------------------------------------------------------------------ keys

    def key(self, name):
        """The path of the private key `name`, made on first use."""
        path = self.at("keys/" + name)
        if name in self.keys:
            return path
        if self.signer == "real":
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", name, "-f", path], check=True, capture_output=True)
            with open(path + ".pub", encoding="utf-8") as handle:
                self.keys[name] = " ".join(handle.read().split()[:2])
        else:
            secret = b"STAND-IN KEY " + name.encode("utf-8") + b"\n"
            self.write("keys/" + name, secret)
            self.keys[name] = "ssh-ed25519 " + base64.b64encode(hashlib.sha256(secret).digest()).decode()
        return path

    def signer_line(self, principal, key, options='namespaces="c-rigor-gate"'):
        self.key(key)
        return "%s%s %s\n" % (principal, " " + options if options else "", self.keys[key])

    def sign(self, name, key, namespace="c-rigor-gate", suffix=".sig"):
        """Write `<name><suffix>`, the signature of the file `name`."""
        path = self.key(key)
        data = self.read(name)
        program = self.at("bin/ssh-keygen") if self.signer == "stand-in" else "ssh-keygen"
        done = subprocess.run([program, "-Y", "sign", "-n", namespace, "-f", path], input=data, capture_output=True, check=True,
                              env={"PATH": SYSTEM_PATH})
        return self.write(name + suffix, done.stdout)

    def describe_signature(self, path):
        """Which key of this world made the signature at `path`, over what: the bytes differ from run to run."""
        with open(path, "rb") as handle:
            text = handle.read()
        other = "another signature" if text.startswith((b"STAND-IN SIGNATURE", b"-----BEGIN SSH SIGNATURE")) else None
        data_path = re.sub(r"(\.human)?\.sig$", "", path)
        data = open(data_path, "rb").read() if os.path.isfile(data_path) and os.access(data_path, os.R_OK) else b""
        if self.signer == "stand-in":
            fields = text.decode("latin-1").split("\n")
            names = [name for name, public in self.keys.items() if len(fields) == 5 and fields[1] == public]
            right = len(fields) == 5 and fields[3] == hashlib.sha256(data).hexdigest()
            return "signature of %s in %s" % (names[0], fields[2]) if names and right else other
        listing = os.path.join(self.root, "keys", "every-signer")
        with open(listing, "w", encoding="utf-8") as handle:
            handle.write("".join("%s %s\n" % item for item in self.keys.items()))
        for name in self.keys:
            for space in NAMESPACES:
                done = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", listing, "-I", name, "-n", space, "-s", path],
                                      input=data, capture_output=True)
                if done.returncode == 0:
                    return "signature of %s in %s" % (name, space)
        return other

    # ------------------------------------------------------------------------------------------------- git

    def git(self, *args, input_bytes=None, repo="repo"):
        done = subprocess.run(["git", "-C", self.at(repo)] + list(args), env=dict(GIT_ENVIRONMENT, PATH=SYSTEM_PATH),
                              input=input_bytes, capture_output=True)
        if done.returncode != 0:
            raise AssertionError("git %s: %s" % (args, done.stderr))
        return done.stdout.decode("utf-8", "replace").strip()

    def commit(self, message, repo="repo"):
        self.git("add", "-A", repo=repo)
        self.git("commit", "-q", "--allow-empty", "-m", message, repo=repo)
        return self.git("rev-parse", "HEAD", repo=repo)

    def start_repo(self, repo="repo"):
        self.mkdir(repo)
        self.git("init", "-q", "-b", "main", repo=repo)

    # --------------------------------------------------------------------------------------------- running

    def install(self, program):
        """Put the program in this world's `gate/`, so its default signers files are the ones beside it."""
        installed = program[:-1] + [self.at("gate/rigor" if len(program) > 1 else "gate/programs/rigor")]
        if os.path.exists(installed[-1]):
            return installed
        os.makedirs(os.path.dirname(installed[-1]), exist_ok=True)
        source = program[-1]
        shutil.copy(source, installed[-1])
        library = os.path.join(os.path.dirname(source), "rigor_lib")
        if len(program) > 1:
            shutil.copytree(library, self.at("gate/rigor_lib"), dirs_exist_ok=True)
        return installed

    def probe(self, name, request):
        """The command line that calls a function without a command of its own (`tests/command/probe.c`)."""
        self.requests += 1
        return [PROBE, name, "--request", self.write("request-%d.json" % self.requests, json.dumps(request))]

    def run(self, program, argv, cwd=None):
        if argv[0] == PROBE:
            program, argv = probe_program(program), argv[1:]
        command = self.install(program) if self.installed else program
        path = self.at("bin") + ":" + self.path if self.path is not None else None
        environment = {"LC_ALL": "C", "COLUMNS": "80", **({"PATH": path} if path is not None else {}), **self.environment}
        if self.worsen is not None and len(program) == 1:
            self.worsen(environment)
        environment = {name: value for name, value in environment.items() if value is not None}
        done = subprocess.run(command + [os.fsencode(str(item)) for item in argv], cwd=cwd or self.root, env=environment,
                              capture_output=True, stdin=subprocess.DEVNULL, preexec_fn=lambda: self.prepare(program))
        return {"exit": done.returncode, "stdout": self.clean(done.stdout), "stderr": OWN_USAGE.sub("@USAGE@\n", self.clean(done.stderr))}

    def planted(self, argv, unsafe):
        """ARGV once for each PATH in `unsafe`, with programs of the names rigor starts in the current directory and below it.
        Only rigor-c gets that PATH (None: none at all), and must answer as Python does with the PATH of this world."""
        for directory in ("", "near/"):
            for name in ("git", "ssh-keygen"):
                self.write(directory + name, "#!/bin/sh\necho %s >> '%s'\necho x\n" % (name, self.at("planted.log")))
                os.chmod(self.at(directory + name), 0o755)

        def run_with(path):
            self.worsen = lambda environment: environment.update(PATH=path)
            return argv
        return [lambda path=path: run_with(path) for path in unsafe]

    def prepare(self, program):
        """What the started process does first. A caller may leave SIGCHLD ignored: then nobody learns the exit code of
        `ssh-keygen`, and Python takes it for 0, so a signature over other bytes counts. rigor-c is always started like that,
        and must answer as Python does without it."""
        if len(program) == 1:
            signal.signal(signal.SIGCHLD, signal.SIG_IGN)
        if self.file_limit is not None:
            resource.setrlimit(resource.RLIMIT_FSIZE, (self.file_limit, self.file_limit))

    def clean(self, raw):
        text = raw.decode("utf-8", "backslashreplace").replace(self.root, "@WORK@")
        for name, public in self.keys.items():
            text = text.replace(public.split()[1], "@KEY %s@" % name)
        text = GIT_HINTS.sub("@HINTS@", text)
        return re.sub(r"\.rigor-[A-Za-z0-9_]{6,8}", ".rigor-XXXXXX", text)

    def calls(self):
        if not os.path.exists(self.at("calls.log")):
            return []
        with open(self.at("calls.log"), encoding="utf-8") as handle:
            return [shown_call(*json.loads(line.replace(self.root, "@WORK@"))) for line in handle]

    def files(self):
        """{relative path: what is there} of everything the commands could have written."""
        found = {}
        for directory, names, files in os.walk(os.fsencode(self.root)):
            shown = os.path.relpath(directory, os.fsencode(self.root)).decode("utf-8", "backslashreplace")
            has_programs = b"programs" in names and self.is_hidden(shown, b"programs")
            names[:] = sorted(n for n in names if not self.is_hidden(shown, n) and n != b".git")
            if not names and not files and not has_programs:
                found[shown + "/"] = "empty"
            for name in files + [n for n in names if os.path.islink(os.path.join(directory, n))]:
                if not self.is_hidden(shown, name):
                    entry = re.sub(r"\.rigor-[A-Za-z0-9_]{6,8}$", ".rigor-XXXXXX", name.decode("utf-8", "backslashreplace"))
                    found[os.path.normpath(os.path.join(shown, entry))] = self.describe(os.path.join(directory, name))
        return found

    def is_hidden(self, directory, name):
        return os.path.normpath(os.path.join(directory, name.decode("utf-8", "backslashreplace"))) in self.hidden

    def describe(self, path):
        status = os.lstat(path)
        if stat.S_ISLNK(status.st_mode):
            return "link to " + self.clean(os.readlink(path))
        if not stat.S_ISREG(status.st_mode):
            return "special"
        mode = "%o " % stat.S_IMODE(status.st_mode)
        if path.endswith(b".sig"):
            signed = self.describe_signature(os.fsdecode(path))
            if signed is not None:
                return mode + signed
        if not os.access(path, os.R_OK):
            return mode + "unreadable"
        with open(path, "rb") as handle:
            data = handle.read()
        shown = self.clean(data)
        return mode + (shown if len(shown) <= 4000 else "sha256 " + hashlib.sha256(shown.encode("utf-8", "backslashreplace")).hexdigest())


def probe_program(program):
    if len(program) > 1:
        return program[:-1] + [os.path.join(HERE, "command", "probe.py"), os.path.dirname(program[-1])]
    return [PROBE_PROGRAM or os.path.join(os.path.dirname(program[0]), "command-probe")]


def python_program(gate_dir):
    return [sys.executable, "-I", "-B", os.path.join(os.path.abspath(gate_dir), "rigor")]
