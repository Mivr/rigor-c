"""Random inputs as cases of `tests/replay`, for `case_edges.py`. A case has the name SEED-... and is the same for the same seed. Goes with the Python gate.

`objects` needs SCAN_NM, an llvm-nm, and SCAN_OBJECTS, a file with the names of object files. `sources` needs SCAN_SOURCES, the same for C files, and clang.
"""
import functools
import glob
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "scan")]
import case_form  # noqa: E402  (siblings: python3 -I leaves the script's directory off sys.path)
import fuzz  # noqa: E402
import probe  # noqa: E402
import probe_requests  # noqa: E402
import sandbox  # noqa: E402
import tool_cases  # noqa: E402
import tool_fuzz_inputs  # noqa: E402

NM = "bin/llvm-nm"
REAL_NM = """#!/bin/sh
answer=$1 nm=%s
shift 2
count=$#
for word; do  # the last word, the object, is the real one kept beside the answers
  count=$((count - 1))
  [ "$count" != 0 ] || word=../programs/real-${word##*/}
  set -- "$@" "$word"
  shift
done
code=0
"$nm" "$@" > "$answer/stdout" 2> "$answer/stderr" || code=$?
sed -i 's|\\.\\./programs/real-||; s|^[^ ]*/llvm-nm:|llvm-nm:|' "$answer/stdout" "$answer/stderr"
echo "$code" > "$answer/exit"
"""


class Tools:
    """Command lines and files of one program (tool_fuzz_inputs.py)."""
    step = 300

    def __init__(self, tool, gate):
        self.tool, self.gate = tool, gate

    def cases(self, seeds):
        for seed in seeds:
            args, files = tool_fuzz_inputs.make(self.tool, random.Random(seed), self.gate)
            yield "%d" % seed, functools.partial(case_form.write_tool_case, tool=self.tool, case={"args": args, "files": files})


class Scans:
    """The units of scan/fuzz.py. A seed makes 40 of them, which share their headers."""
    step = 4

    def __init__(self, name, gate):
        self.name, self.target = name, fuzz.TARGETS[name](gate)

    def cases(self, seeds):
        for seed in seeds:
            with tempfile.TemporaryDirectory(prefix="round-") as directory:
                directory = os.path.realpath(directory)
                self.target.write(random.Random(seed), directory)
                for index in range(fuzz.UNITS):
                    for tool, argv in self.target.runs([index]):
                        yield "%d-%d-%s" % (seed, index, tool), functools.partial(self.write_case, round_directory=directory, index=index, tool=tool, argv=argv)

    def write_case(self, directory, round_directory, index, tool, argv):
        files = {}
        for path in glob.glob(os.path.join(round_directory, "**"), recursive=True):
            name = os.path.relpath(path, round_directory)
            if os.path.isfile(path) and (not name[0].isdigit() or name.startswith("%d." % index) or name == argv[argv.index("--out") - 1]) and not name.startswith("p/s"):
                with open(path, "rb") as file:
                    files[name] = file.read().replace(round_directory.encode(), sandbox.ROOT_MARK)
        named = [word for word in argv if word.startswith("p/s")]
        files.update({name: open(os.path.join(round_directory, name), "rb").read() for name in named})
        files.update({word: open(os.path.join(round_directory, word), "rb").read() for word in argv if word[0:1].isdigit() and word.endswith(".i")})
        objects = {name: files.pop(name) for name in list(files) if name.endswith(".o") and self.name == "objects"}
        argv = [NM if word == os.environ.get("SCAN_NM") else "unread" if before == "--cscan" else word for before, word in zip([""] + argv, argv)]
        case_form.write_scan_case(directory, {"tool": tool, "argv": argv, "files": files, "executables": ["nm"], "directories": [os.path.dirname(argv[argv.index("--out") + 1])]})
        for name, data in objects.items():
            case_form.write(os.path.join(directory, "programs", "real-" + name), data)
        if objects:
            with open(case_form.STAND_IN, "rb") as file:
                case_form.write(os.path.join(directory, "case", NM), file.read(), True)
            case_form.write(os.path.join(directory, "programs", "real"), REAL_NM % os.environ["SCAN_NM"], True)


class Probes:
    """Requests to single functions, one in a case (scan/probe_requests.py). A seed makes 8."""
    step = 40

    def __init__(self, _, gate):
        self.gate = gate

    def requests(self, seeds):
        for seed in seeds:
            for index, request in enumerate(probe_requests.generated(random.Random(seed), 8)):
                yield "%d-%d" % (seed, index), request

    def cases(self, seeds):
        for name, request in self.requests(seeds):
            yield name, functools.partial(case_form.write_probe_case, lines=[json.dumps(request, sort_keys=True, separators=(",", ":"))])


def kind(name):
    return Probes if name == "probe" else Scans if name in fuzz.TARGETS else Tools


def step(name):
    return kind(name).step


@functools.lru_cache
def target(name, gate):
    return kind(name)(name, gate)


MALFORMED = "TypeError: a value of the AST has the wrong type\n"
MIXED_ORDER = re.compile(r"TypeError: '<' not supported between instances of '\w+' and '\w+'\n")
NOTES = {"mutate_gen": ("refuses an AST that clang never prints", lambda python, c: c == MALFORMED),
         "sim_merge": ("orders mixed types as they come first, where Python sorts a set in hash order", lambda python, c: MIXED_ORDER.fullmatch(python) and MIXED_ORDER.fullmatch(c)),
         "trees": ("refuses a syntax tree that clang never writes", lambda python, c: c == fuzz.STRICTER or python.startswith(fuzz.SHAPE_ERRORS))}
NOTES["sources"] = NOTES["trees"]
DIGITS = "Exceeds the limit (4300 digits) for integer string conversion; use sys.set_int_max_str_digits() to increase the limit\n"
NOTES["nm"] = ("refuses a size of more than 4300 digits when it reads it, where Python fails when it writes the facts", lambda python, c: (python, c) == ("ValueError: " + DIGITS, "cscan: " + DIGITS))


def read(path):
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8", errors="replace") as file:
        return file.read()


def noted(name, collection, binaries):
    """Where the C programs differ in a way that README.md or scan/README.md lists, the case expects what they do, with a `note`."""
    tree = os.path.join(collection.scratch, "c")
    shutil.copytree(collection.tree, tree, symlinks=True)
    collection.replay("accept", binaries, tree, *collection.names)
    for case in collection.names:
        python, c = (os.path.join(top, "after", case) for top in (collection.tree, tree))
        random_order = name == "sim_merge" and MIXED_ORDER.fullmatch(read(os.path.join(python, "stderr")))   # it may differ in the next run of Python
        if not random_order and not differs(python, c):
            continue
        why, matches = NOTES.get(name, ("", lambda python, c: False))
        if read(os.path.join(c, "exit")).strip() != "1" or not matches(read(os.path.join(python, "stderr")), read(os.path.join(c, "stderr"))):
            raise SystemExit("%s %s: the C programs differ from Python, and no README says so" % (name, case))
        for side in (os.path.join(collection.tree, "before", case), c):
            case_form.write(os.path.join(side, "note"), "The C %s (%s). Python said: %s" % (why, "scan/README.md" if kind(name) is Scans else "README.md", read(os.path.join(python, "stderr"))))
        shutil.rmtree(python)
        shutil.copytree(c, python, symlinks=True)
    shutil.rmtree(tree)


def differs(one, other):
    return bool(subprocess.run(["diff", "-r", "--no-dereference", one, other], capture_output=True, check=False).returncode)


def record(gate, out, name, chosen, binaries):
    """Have the Python gate say what is right for the cases CHOSEN."""
    made, seeds = target(name, gate), sorted({int(case.split("-")[0]) for case in chosen})
    if name == "probe":
        requests = [request for case, request in made.requests(seeds) if case in chosen]
        case_form.close_probes(out, "random-probe", requests, probe.python_answers(probe.load_cscan(gate), requests))
        return
    collection = case_form.Collection(gate, None)
    for case, write_case in made.cases(seeds):
        if case in chosen:
            write_case(collection.new(case))
    collection.record()
    noted(name, collection, binaries)
    collection.close(out, "random-" + name)
    assert tool_cases.PYTHON == sys.version.split()[0]
