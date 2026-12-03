#!/usr/bin/env python3
"""Records the cases of the commands of `rigor` other than `judge` from the Python gate, as streams for `tests/replay`
(tests/cases/command/GROUP.cases). `tools/test.sh` replays them against rigor-c, without Python.

    python3 -I tests/command_cases.py record GATE_DIR --rigor OUT_DIR [GROUP...]

A case is a function that makes a scratch world (`tests/command_world.py`: files, throwaway keys, git repositories) and returns
the command lines to run in it. The world becomes the directory `case` of a replay case, and the command lines its `run`
(tests/command/steps says how they run). What git does not keep is made again by the first lines of the `run`: the `.git`
directories (kept as `.git-saved`), empty directories, pipes, modes, hard links, links into the case and files that name it.
The Python gate then runs each case through tests/replay, with as much time as it needs, and what it leaves is the expectation.
Where rigor-c (the programs of OUT_DIR) differs only in the usage texts that differ on purpose, its answer is taken, with a `note`.

What only rigor-c meets (a world's `worsen`: a PATH of planted programs, a repository that hides its changes) is not given to
Python: the case runs rigor-c with it, expects what Python does without it, and says so in its `note`.
"""

import multiprocessing
import os
import random
import re
import shutil
import stat
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
import command_approvals  # noqa: E402  (a sibling module: python3 -I leaves the script's directory off sys.path)
import command_baselines  # noqa: E402
import command_bundles  # noqa: E402
import command_checks  # noqa: E402
import command_frozen  # noqa: E402
import command_gitfacts  # noqa: E402
import command_mutants  # noqa: E402
import command_random  # noqa: E402
import command_random_checks  # noqa: E402
import command_random_gitfacts  # noqa: E402
import command_random_verdict  # noqa: E402
import command_ratchet  # noqa: E402
import command_verdict  # noqa: E402
import command_verify  # noqa: E402
import command_world  # noqa: E402
from command_world import PROBE, World  # noqa: E402

WORKERS = min(3, os.cpu_count() or 1)
REPLAY = os.path.join(HERE, "replay")
CASES = os.path.join(HERE, "cases", "command")
GROUPS = {"approvals": command_approvals.CASES, "baselines": command_baselines.CASES, "ratchet": command_ratchet.CASES,
          "verdict": command_verdict.CASES, "verify": command_verify.CASES, "gitfacts": command_gitfacts.CASES,
          "frozen": command_frozen.CASES,
          "bundles": command_bundles.CASES, "mutants": command_mutants.CASES}
# The cases of the checks in five files, so that tests/replay runs them side by side: by the judge whose cases they take.
CHECKS = {"sim": ("judged-sim",), "oracle": ("judged-oracle",), "policy": ("judged-appl", "judged-policy", "judged-third", "judged-struct"),
          "facts": ("judged-facts", "judged-symbols", "judged-semantic", "judged-modes", "judged-buckfiles")}
for part, starts in CHECKS.items():
    GROUPS["checks-" + part] = {name: case for name, case in command_checks.CASES.items() if name.startswith(starts)}
GROUPS["checks"] = {name: case for name, case in command_checks.CASES.items() if not name.startswith(sum(CHECKS.values(), ()))}
# The random worlds of tests/command_fuzz.py that are recorded, {group: [seed]}: of the worlds of the seeds 1000 to 1299 of each group,
# one by one the world that reaches the most edges of rigor-c (clang's trace-pc-guard) and messages of Python (stderr with numbers, hex,
# quoted text and long words made alike) that no recorded case and no world chosen before reaches, until none adds any. The PR says more.
RANDOM = {
    "approvals-make": [1000, 1013, 1014, 1020, 1023, 1034, 1041, 1042, 1055, 1074, 1082, 1085, 1105, 1123, 1125, 1126, 1187, 1222],
    "approvals-resolve": [1014, 1038, 1074],
    "baselines": [1000, 1001, 1002, 1006, 1010, 1013, 1014, 1026, 1036, 1040, 1046, 1053, 1068, 1074, 1097, 1121, 1173, 1198, 1227, 1252, 1257,
        1264, 1266],
    "buckfiles": [1015, 1017, 1024, 1025, 1037, 1040, 1083, 1119],
    "bundles": [1000, 1004, 1006, 1009, 1027, 1030, 1039, 1045, 1049, 1050, 1051, 1055, 1057, 1063, 1070, 1074, 1080, 1097, 1100, 1103, 1105,
        1108, 1110, 1113, 1118, 1120, 1128, 1140, 1141, 1148, 1152, 1159, 1183, 1189, 1197, 1198, 1199, 1208, 1213, 1217, 1218, 1238, 1247,
        1248, 1253, 1262, 1263, 1277, 1283],
    "facts": [1001, 1002, 1004, 1015, 1021, 1032, 1043, 1050, 1053, 1054, 1055, 1066, 1073, 1076, 1090, 1097, 1110, 1120, 1177, 1179, 1188,
        1197, 1240, 1241, 1263, 1284, 1286],
    "frozen": [1006, 1008, 1013, 1016, 1018, 1022, 1026, 1027, 1034, 1039, 1042, 1116, 1135, 1137, 1195, 1210, 1220, 1245, 1252, 1257, 1268,
        1270, 1275],
    "frozen-answers": [1002, 1003, 1024, 1028, 1033, 1079, 1088, 1097, 1098, 1133, 1148, 1149, 1153, 1157, 1172, 1182, 1187, 1189, 1192, 1196,
        1202, 1203, 1204, 1207, 1222, 1231, 1233, 1248, 1266, 1290, 1291, 1298],
    "fuzz": [1016, 1025, 1039, 1044, 1049, 1050, 1059, 1071, 1090, 1094, 1103, 1133, 1151, 1174, 1180, 1196, 1204, 1210, 1216, 1221, 1256, 1281,
        1291],
    "gitfacts": [1000],
    "gitfacts-answers": [1017, 1028, 1041, 1056, 1061, 1063, 1074, 1083, 1111, 1125, 1135, 1153, 1204, 1206, 1210, 1260, 1270],
    "guards": [1002, 1003, 1006, 1011, 1012, 1013, 1021, 1024, 1040],
    "modes": [1002, 1004, 1005, 1007, 1011, 1012, 1016, 1020, 1021, 1022, 1025, 1027, 1028, 1030, 1049, 1053, 1054, 1056, 1057, 1064, 1076,
        1077, 1078, 1084, 1085, 1090, 1094, 1101, 1103, 1107, 1111, 1118, 1124, 1130, 1134, 1135, 1136, 1142, 1145, 1155, 1167, 1172, 1173,
        1174, 1175, 1179, 1180, 1183, 1196, 1203, 1204, 1211, 1226, 1248, 1251, 1258, 1260, 1269, 1284, 1286, 1287, 1291],
    "mutants": [1005, 1011, 1021, 1027, 1054, 1077, 1078, 1080, 1088, 1105, 1110, 1121, 1180, 1210, 1218, 1238, 1249, 1253, 1255, 1299],
    "oracle": [1001, 1003, 1004, 1018, 1026, 1032, 1039, 1044, 1051, 1064, 1076, 1086, 1089, 1091, 1100, 1103, 1108, 1110, 1117, 1125, 1128,
        1130, 1133, 1146, 1189, 1195, 1217, 1222, 1240, 1247, 1253],
    "policy-check": [1016, 1035, 1050, 1051, 1052, 1076, 1138, 1142, 1177, 1180, 1205, 1222, 1225, 1228, 1251, 1294],
    "ratchet": [1009, 1013, 1026, 1039, 1040, 1058, 1081, 1088, 1101, 1143, 1155, 1159, 1167, 1225, 1240, 1252],
    "sim": [1003, 1016, 1021, 1024, 1033, 1037, 1050, 1066, 1097, 1130, 1174, 1218, 1222, 1232, 1238, 1253, 1260, 1274, 1276, 1293],
    "structure": [1018, 1039, 1064, 1069, 1082, 1083, 1084, 1094, 1173, 1179, 1183, 1199, 1205, 1213, 1253, 1268],
    "suppressions": [1009, 1057],
    "symbols": [1035, 1074, 1103, 1157, 1161, 1179, 1249, 1250, 1299],
    "verdict": [1003, 1004, 1010, 1014, 1021, 1029, 1059, 1066, 1068, 1069, 1088, 1093, 1102, 1103, 1114, 1135, 1138, 1143, 1146, 1149, 1157,
        1161, 1166, 1167, 1168, 1188, 1207, 1219, 1231, 1235, 1244],
    "verdict-grade": [1008, 1010, 1023, 1029, 1032, 1035, 1036, 1049, 1052, 1054, 1057, 1069, 1081, 1085, 1086, 1092, 1101, 1124, 1153, 1154,
        1166, 1173, 1175, 1199, 1206, 1210, 1211, 1213, 1223, 1230, 1251, 1278, 1287, 1295],
    "verify": [1015, 1195, 1211, 1231, 1264],
}
MAKERS = {**command_random.GROUPS, **command_random_verdict.GROUPS, **command_random_gitfacts.GROUPS, **command_random_checks.GROUPS}


def random_world(group, seed):
    return lambda world: MAKERS[group](world, random.Random(seed))


FAMILIES = {"approvals": ("approvals", "baselines", "ratchet", "verdict", "verify"), "gitfacts": ("frozen", "gitfacts"), "bundles": ("bundles", "mutants")}


def family(group):
    return next((name for name, starts in FAMILIES.items() if group.startswith(starts)), "checks")


for group, seeds in RANDOM.items():
    GROUPS.setdefault("random-" + family(group), {}).update({"%s-%d" % (group, seed): random_world(group, seed) for seed in seeds})
SAFE = re.compile(rb"[A-Za-z0-9_./:=@%+,-]+")
USAGE_NOTE = ("rigor-c prints its own usage: `rigor` lists the commands that exist here, and `approvals resolve`, `ratchet`, `suppressions` "
              "and `mutants` have no --signer-roles and no --ledger (README). The rest is what the Python gate at 64b6e93 answered.\n")
NOTE = ("Only rigor-c runs with what the run gives it here (a PATH of planted programs, or a repository that hides its changes). "
        "The expectation is what the Python gate at 64b6e93 answered without it, as the old tests/command_cases.py compared.\n")


def quoted(data):
    """DATA (bytes) as one word of bash."""
    if SAFE.fullmatch(data):
        return data.decode()
    if all(32 <= byte < 127 for byte in data):
        return "'" + data.decode().replace("'", "'\\''") + "'"
    return "$'" + "".join(chr(byte) if 32 <= byte < 127 and byte not in b"'\\" else "\\x%02x" % byte for byte in data) + "'"


def word(world, value):
    """A word of a command line, with "$CASE" for the world's directory."""
    data = os.fsencode(str(value)) if not isinstance(value, bytes) else value
    pieces = data.split(os.fsencode(world.root))
    return '"$CASE"'.join(quoted(piece) if piece else "" for piece in pieces) if len(pieces) > 1 else quoted(data)


def settings(world, environment):
    """The words of `r` before the program for an environment of World.run."""
    default = {"LC_ALL": "C", "COLUMNS": "80", "PATH": world.at("bin") + ":" + command_world.SYSTEM_PATH}
    words = ["-" + name for name in default if name not in environment]
    for name, value in sorted(environment.items()):
        if default.get(name) != value:
            words.append(word(world, name + "=" + value))
    return words


def environment_of(world, worsened):
    path = world.at("bin") + ":" + world.path if world.path is not None else None
    environment = {"LC_ALL": "C", "COLUMNS": "80", **({"PATH": path} if path is not None else {}), **world.environment}
    if worsened and world.worsen is not None:
        world.worsen(environment)
    return {name: value for name, value in environment.items() if value is not None}


def run_lines(world, commands, worsened):
    """The lines of the `run` that start the commands, for Python or (worsened) for rigor-c."""
    lines = []
    if world.installed:
        lines.append('mkdir -p gate/programs && cp "$BIN/rigor" gate/programs/rigor')
    for number, argv in enumerate(commands, 1):
        argv = argv() if callable(argv) else argv
        if argv[0] == PROBE:
            assert not world.installed
            program, argv = '"$BIN/command-probe"', argv[1:]
        else:
            program = '"$CASE"/gate/programs/rigor' if world.installed else '"$BIN/rigor"'
        limit = ["+fsize=%d" % world.file_limit] if world.file_limit is not None else []
        given = settings(world, environment_of(world, worsened))
        lines.append(" ".join(["r", str(number)] + limit + given + [program] + [word(world, item) for item in argv]))
    return lines


class Snapshot:
    """The world as the directory `case`, and the first lines of the `run` that make what git does not keep."""

    def __init__(self, world, target):
        self.world, self.target = world, target
        self.root = os.fsencode(world.root)
        self.moves, self.made, self.lines, self.modes, self.filled, self.inodes = [], [], [], [], [], {}

    def name(self, path):
        return word(self.world, os.path.relpath(path, self.root))

    def take(self):
        os.makedirs(self.target)
        self.walk(self.root, os.fsencode(self.target))
        filled = ["fill " + " ".join(self.filled)] if self.filled else []
        made = ["mkdir -p " + " ".join(self.made)] if self.made else []
        return self.moves + made + self.lines + filled + self.modes

    def walk(self, directory, target):
        entries = sorted(os.listdir(directory))
        for name in entries:
            path, there = os.path.join(directory, name), os.path.join(target, name)
            if directory == self.root and name == b"calls.log":
                continue
            if name == b".git":
                self.git(path, os.path.join(target, b".git-saved"))
            else:
                self.entry(path, there)

    def entry(self, path, there):
        status = os.lstat(path)
        if stat.S_ISLNK(status.st_mode):
            self.link(path, there)
        elif stat.S_ISDIR(status.st_mode):
            os.mkdir(there)
            os.chmod(path, status.st_mode | stat.S_IRWXU)
            self.walk(path, there)
            os.chmod(path, stat.S_IMODE(status.st_mode))
            if not any(files for _, _, files in os.walk(there)):
                self.made.append(self.name(path))
            self.mode(path, status, 0o755)
        elif stat.S_ISFIFO(status.st_mode):
            self.fifo(path)
            self.mode(path, status, 0o644)
        elif stat.S_ISREG(status.st_mode):
            self.file(path, there, status)
        else:
            raise AssertionError("cannot keep %r" % path)

    def fifo(self, path):
        try:
            path.decode("utf-8")
            self.lines.append("mkfifo " + self.name(path))
        except UnicodeDecodeError:
            self.lines.append("mkfifo .fifo && mv .fifo " + self.name(path))

    def link(self, path, there):
        target = os.readlink(path)
        if self.root in target:
            self.lines.append("ln -s %s %s" % (word(self.world, target), self.name(path)))
        else:
            os.symlink(target, there)

    def file(self, path, there, status):
        if status.st_nlink > 1 and (status.st_dev, status.st_ino) in self.inodes:
            self.lines.append("ln -f %s %s" % (self.name(self.inodes[status.st_dev, status.st_ino]), self.name(path)))
            return
        self.inodes[status.st_dev, status.st_ino] = path
        os.chmod(path, status.st_mode | stat.S_IRUSR)
        with open(path, "rb") as handle:
            data = handle.read()
        os.chmod(path, stat.S_IMODE(status.st_mode))
        if len(data) > 65536 and data == data[:1] * len(data):
            self.lines.append("head -c %d /dev/zero | tr '\\0' '\\%03o' > %s" % (len(data), data[0], self.name(path)))
            self.mode(path, status, 0o644)
            return
        if self.root in data:
            data = data.replace(self.root, b"@CASE@")
            self.filled.append(self.name(path))
        with open(there, "wb") as handle:
            handle.write(data)
        os.chmod(there, 0o755 if status.st_mode & stat.S_IXUSR else 0o644)
        self.mode(path, status, 0o755 if status.st_mode & stat.S_IXUSR else 0o644)

    def mode(self, path, status, kept):
        if stat.S_IMODE(status.st_mode) != kept:
            self.modes.append("chmod %o %s" % (stat.S_IMODE(status.st_mode), self.name(path)))

    def git(self, path, there):
        """A repository, which git does not keep in a tree: `.git-saved`, and `mv` to `.git` in the run."""
        shutil.copytree(path, there, symlinks=True, ignore=lambda directory, names: names if directory.endswith(b"/hooks") else [])
        for directory, folders, names in os.walk(there):
            if not folders and not names:
                self.made.append(self.name(os.path.join(path, os.path.relpath(directory, there))))
            for name in names:
                file = os.path.join(directory, name)
                if not os.path.islink(file):
                    os.chmod(file, 0o644)
                    with open(file, "rb") as handle:
                        data = handle.read()
                    if self.root in data:
                        with open(file, "wb") as handle:
                            handle.write(data.replace(self.root, b"@CASE@"))
                        self.filled.append(self.name(os.path.join(path, os.path.relpath(file, there))))
        self.moves.append("mv %s %s" % (self.name(os.path.join(os.path.dirname(path), b".git-saved")), self.name(path)))


def run_text(world_lines, lines):
    return "\n".join([". ../steps"] + world_lines + lines + ["end", ""])


def write_case(directory, name, case, steps):
    """Before and after of one case in DIRECTORY; the run of rigor-c, and of Python when it differs."""
    scratch = tempfile.mkdtemp(prefix="command-")
    os.chmod(scratch, 0o755)
    try:
        world = World(scratch, "stand-in")
        commands = case(world)
        if os.path.exists(world.at("calls.log")):
            os.unlink(world.at("calls.log"))
        python = run_lines(world, commands, False)
        python_world = Snapshot(world, os.path.join(directory, "python", name, "case")).take() if world.worsen is not None else None
        rigor = run_lines(world, commands, True)
        before = os.path.join(directory, "before", name)
        lines = Snapshot(world, os.path.join(before, "case")).take()
        write(os.path.join(before, "run"), run_text(lines, rigor))
        shutil.copy(steps, os.path.join(before, "steps"))
        if python_world is not None or python != rigor:
            other = os.path.join(directory, "python", name)
            if python_world is None:
                shutil.copytree(os.path.join(before, "case"), os.path.join(other, "case"), symlinks=True)
                python_world = lines
            write(os.path.join(other, "run"), run_text(python_world, python))
            shutil.copy(steps, os.path.join(other, "steps"))
            return name
        return None
    finally:
        for place, names, files in os.walk(scratch):
            for item in names + files:
                if not os.path.islink(os.path.join(place, item)):
                    os.chmod(os.path.join(place, item), 0o700)
        shutil.rmtree(scratch, ignore_errors=True)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def programs(gate_dir, target):
    """The Python gate as tests/replay finds programs: `rigor` and `command-probe`, with SIGCHLD at its default."""
    python, gate = os.path.realpath(sys.executable), os.path.join(os.path.abspath(gate_dir), "gate")
    start = "exec /usr/bin/env -u PWD --default-signal=CHLD %s -I -B" % python
    write(os.path.join(target, "rigor"), "#!/bin/sh\ncase $0 in\n*/gate/programs/rigor)\n  gate=${0%%/programs/rigor}\n"
          "  [ -e \"$gate/rigor\" ] || /bin/cp -r %s/rigor %s/rigor_lib \"$gate/\"\n  %s \"$gate/rigor\" \"$@\" ;;\n*) %s %s/rigor \"$@\" ;;\nesac\n"
          % (gate, gate, start, start, gate))
    write(os.path.join(target, "command-probe"), "#!/bin/sh\n%s %s %s \"$@\"\n" % (start, os.path.join(HERE, "command", "probe.py"), gate))
    for name in ("rigor", "command-probe"):
        os.chmod(os.path.join(target, name), 0o755)


def replay(*words):
    """tests/replay, with as much time for each case as Python needs."""
    script = os.path.join(os.environ.get("TMPDIR", "/tmp"), "replay-%d" % os.getpid())
    with open(REPLAY, encoding="utf-8") as handle:
        text = handle.read().replace('play "$name" 2 >', 'play "$name" 120 >')
    write(script, text)
    try:
        if subprocess.run(["bash", script] + list(words), stdout=subprocess.DEVNULL).returncode != 0:
            raise RuntimeError("tests/replay %s failed" % words[0])
    finally:
        os.unlink(script)


def tree(directory):
    """{relative path: bytes, or the target of a link}"""
    found = {}
    for place, _, names in os.walk(directory):
        for name in names:
            path = os.path.join(place, name)
            if os.path.islink(path):
                found[os.path.relpath(path, directory)] = os.readlink(path)
            elif os.path.isfile(path):
                with open(path, "rb") as handle:
                    found[os.path.relpath(path, directory)] = handle.read()
    return found


def usage_only(python, rigor):
    """Whether the answers differ only in the usage texts that differ on purpose."""
    expected, got = tree(python), tree(rigor)
    if set(expected) != set(got):
        return False
    for name in expected:
        if expected[name] != got[name]:
            if not re.fullmatch(r"work/[0-9]+\.(err|out)", name):
                return False
            shown = [command_world.OWN_USAGE.sub("@USAGE@\n", text.decode("utf-8", "surrogateescape")) for text in (expected[name], got[name])]
            if shown[0] != shown[1]:
                return False
    return True


def take_usage(directory, bin_dir, names):
    """The cases whose answer differs from rigor-c's only in the usage get the answer of rigor-c, and a note."""
    other = directory + ".rigor"
    subprocess.run(["cp", "-a", directory, other], check=True)
    replay("accept", bin_dir, other, *names)
    taken = []
    for name in names:
        python, rigor = os.path.join(directory, "after", name), os.path.join(other, "after", name)
        if tree(python) != tree(rigor) and usage_only(python, rigor):
            shutil.rmtree(python)
            subprocess.run(["cp", "-a", rigor, python], check=True)
            for side in (os.path.join(directory, "before", name), python):
                write(os.path.join(side, "note"), USAGE_NOTE)
            taken.append(name)
    shutil.rmtree(other)
    return taken


def record_group(job):
    gate_dir, group, scratch, rigor_dir = job
    directory = os.path.join(scratch, group)
    bin_dir = os.path.join(scratch, "bin")
    steps = os.path.join(HERE, "command", "steps")
    noted = [name for name, case in sorted(GROUPS[group].items()) if write_case(directory, name, case, steps)]
    names = sorted(GROUPS[group])
    for name in names:
        write(os.path.join(directory, "after", name, "run"), "")
        write(os.path.join(directory, "after", name, "exit"), "")
    held = os.path.join(directory, "rigor")
    for name in noted:
        python, before = os.path.join(directory, "python", name), os.path.join(directory, "before", name)
        os.renames(before, os.path.join(held, name))
        os.rename(python, before)
    replay("accept", bin_dir, directory, *names)
    said = [os.path.join(directory, "after", name, "stderr") for name in names]
    loud = [path for path in said if os.path.exists(path) and os.path.getsize(path)]
    if loud:
        raise AssertionError("a run of the case said something: %s" % " ".join(loud))
    for name in noted:
        before = os.path.join(directory, "before", name)
        shutil.rmtree(before)
        os.rename(os.path.join(held, name), before)
        after = os.path.join(directory, "after", name)
        shutil.copy(os.path.join(before, "run"), os.path.join(after, "run"))
        for side in (before, after):
            write(os.path.join(side, "note"), NOTE)
    usage = take_usage(directory, rigor_dir, [name for name in names if name not in noted])
    os.makedirs(CASES, exist_ok=True)
    replay("close", directory, os.path.join(CASES, group + ".cases"))
    return group, len(names), noted, usage


def record(gate_dir, rigor_dir, wanted):
    command_world.SYSTEM_PATH = "/usr/bin:/bin"
    scratch = tempfile.mkdtemp(prefix="record-")
    try:
        programs(gate_dir, os.path.join(scratch, "bin"))
        jobs = [(gate_dir, group, scratch, os.path.abspath(rigor_dir)) for group in sorted(GROUPS) if GROUPS[group] and (not wanted or group in wanted)]
        with multiprocessing.Pool(WORKERS) as pool:
            for group, count, noted, usage in pool.imap_unordered(record_group, jobs):
                print("%s: %d cases; only rigor-c meets: %s; its own usage: %s" % (group, count, " ".join(noted) or "none", " ".join(usage) or "none"))
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return 0


def observe(program, case, signer):
    """What the case did with `program`: its runs, the files afterwards and the recorded calls (for tests/command_fuzz.py)."""
    scratch = tempfile.mkdtemp(prefix="command-")
    try:
        world = World(scratch, signer)
        commands = case(world)
        if os.path.exists(world.at("calls.log")):
            os.unlink(world.at("calls.log"))
        runs = [world.run(program, argv() if callable(argv) else argv) for argv in commands]
        return {"runs": runs, "calls": world.calls(), "files": world.files()}
    finally:
        for directory, names, _ in os.walk(scratch):
            for name in names:
                if not os.path.islink(os.path.join(directory, name)):
                    os.chmod(os.path.join(directory, name), 0o700)
        shutil.rmtree(scratch, ignore_errors=True)


def parts(value, where=""):
    """(place, leaf) of every leaf of an outcome, so that only what differs is shown."""
    if isinstance(value, (dict, list)) and value:
        for key, child in value.items() if isinstance(value, dict) else enumerate(value):
            yield from parts(child, "%s/%s" % (where, key))
    else:
        yield where, value


def show_difference(name, expected, got):
    print("FAIL %s" % name, file=sys.stderr)
    wanted, found = dict(parts(expected)), dict(parts(got))
    for where in sorted(set(wanted) | set(found)):
        if wanted.get(where, "absent") != found.get(where, "absent"):
            print("  %s\n    got      %r\n    expected %r" % (where, found.get(where, "absent"), wanted.get(where, "absent")), file=sys.stderr)


def main(argv):
    if argv[:1] == ["record"] and argv[2:3] == ["--rigor"] and len(argv) > 3:
        return record(argv[1], argv[3], argv[4:])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
