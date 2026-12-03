"""Which cases reach something that others do not, and random inputs that do. The expected side is the Python gate's. Goes with it.

    python3 -I tests/case_edges.py build BIN                                         # programs that note each edge they take (tests/trace/edges.c). Needs clang
    python3 -I tests/case_edges.py trim BIN LIMIT CASES...                           # take the cases of more than LIMIT bytes out that show nothing which the others do not. Here it counts too how often an edge is taken (1, 2, 3, 4, 8, 16, 32, 128)
    python3 -I tests/case_edges.py random GATE BIN OUT_DIR TARGET FIRST COUNT CASES...   # OUT_DIR/random-TARGET.cases, from COUNT seeds from FIRST on. CASES are there already

What a case shows: the edges of the C programs it takes, and its message without the words of its own command. The edges of the code in CLOCK
do not count: whether a child of `mutate_tool` has ended at the first look, and how long it took, depend on the machine. Of the cases that show something new, the smallest goes first.
TARGET is a program of `tool_fuzz_inputs.py`, or `text`, `nm`, `trees`, `sources` or `objects` (`scan/fuzz.py`), or `probe`.
"""
import glob
import json
import multiprocessing
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path[:0] = [HERE, os.path.join(HERE, "scan")]
import case_form  # noqa: E402  (siblings: python3 -I leaves the script's directory off sys.path)
import case_random  # noqa: E402

CLANG = """#!/bin/sh
case " $* " in
  *" -shared "*) exec clang "$@" ;;
  *" -c "*) exec clang -fsanitize-coverage=trace-pc-guard -fsanitize-coverage-ignorelist='%(dir)s/clock' "$@" -Wframe-larger-than=65536 ;;
  *) exec clang -fsanitize-coverage=trace-pc-guard -fsanitize-coverage-ignorelist='%(dir)s/clock' "$@" -Wframe-larger-than=65536 '%(dir)s/edges.o' ;;
esac
"""
CLOCK = "src:*/mutate/timed_process.c\nfun:test_run_adaptive_limit\n"   # code whose edges depend on when a child ends, not on the input
TWICE = ("mutate_tool",)   # its runs start children, and some edges depend on when they end: a new input counts with what two runs show, the cases there with what one shows
WORKERS = 3
STEPS = (1, 2, 3, 4, 8, 16, 32, 128, 256)
OFTEN = bytes([0] + [1 << step for step in range(8) for _ in range(STEPS[step], STEPS[step + 1])])   # how often an edge was taken, as one of 8 bits
ONCE = bytes([0] + [1] * 255)


def build(directory):
    os.makedirs(directory, exist_ok=True)
    subprocess.run(["clang", "-std=c17", "-D_GNU_SOURCE", "-O2", "-c", os.path.join(HERE, "trace", "edges.c"), "-o", os.path.join(directory, "edges.o")], check=True)
    case_form.write(os.path.join(directory, "clock"), CLOCK)
    case_form.write(os.path.join(directory, "cc"), CLANG % {"dir": directory}, True)
    subprocess.run([os.path.join(HERE, "..", "tools", "cc_build.sh"), "release", directory], check=True, env={**os.environ, "CC": os.path.join(directory, "cc"), "JOBS": str(WORKERS)})
    for path in glob.glob(os.path.join(directory, "*")):
        if os.path.isfile(path) and os.access(path, os.X_OK):
            os.makedirs(path + ".edges", exist_ok=True)


def edges_of(binaries, scratch, often):
    """{case: {program: the edges as the bits of a number}} of what ran with its scratch directory in SCRATCH. OFTEN: with a bit for each step of OFTEN."""
    found = {}
    for path in glob.glob(os.path.join(binaries, "*.edges", "*" + glob.escape(scratch.replace("/", "%")) + "%*")):
        name, program = re.search(r"%tree%([^%]*)%case(?:%[^%]*)*\.([a-z0-9_-]+)\.[0-9]+$", os.path.basename(path)).groups()
        with open(path, "rb") as file:
            bits = int.from_bytes(file.read().translate(OFTEN if often else ONCE), "little")
        os.unlink(path)
        programs = found.setdefault(name, {})
        programs[program] = programs.get(program, 0) | bits
    return found


def message(stderr, run):
    """(The exit code and) the words of a message that are not from its input."""
    given = set(re.findall(r"[A-Za-z]+", run))
    return " ".join(word for word in re.sub(r"'[^']*'|\"[^\"]*\"", "Q", stderr).split() if re.fullmatch(r"[A-Za-z]+[:,.;]?", word) and word.strip(":,.;") not in given)


def read(path):
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8", errors="replace") as file:
        return file.read()


def size_of(directory):
    return sum(os.path.getsize(os.path.join(where, name)) for where, _, names in os.walk(directory) for name in names if not os.path.islink(os.path.join(where, name)))


def shown_by(binaries, cases, tree=None, often=False):
    """[(size, case, edges, message)] of a stream, or of the directory TREE, whose `after` is written."""
    with tempfile.TemporaryDirectory(prefix="shown-") as scratch:
        environment = {**os.environ, "TMPDIR": scratch}
        if tree:
            names = os.listdir(os.path.join(tree, "before"))
            subprocess.run([os.path.join(HERE, "replay"), "accept", binaries, tree, *names], check=True, env=environment, capture_output=True)
        else:
            tree = os.path.join(scratch, "open")
            subprocess.run([os.path.join(HERE, "replay"), binaries, cases], check=False, env=environment, capture_output=True)
            subprocess.run([os.path.join(HERE, "replay"), "open", cases, tree], check=True, env=environment)
        edges = edges_of(binaries, scratch, often)
        found = []
        for name in sorted(os.listdir(os.path.join(tree, "before"))):
            before, after = os.path.join(tree, "before", name), os.path.join(tree, "after", name)
            said = (sorted(edges.get(name, {})) + [read(os.path.join(after, "exit")).strip(), message(read(os.path.join(after, "stderr")), read(os.path.join(before, "run")))])
            found.append((size_of(before), name, edges.get(name, {}), " ".join(said)))
        return found


class Known:
    """What was shown so far."""

    def __init__(self):
        self.edges, self.messages = {}, set()

    def is_new(self, edges, said):
        return (said is not None and said not in self.messages) or any(bits & ~self.edges.get(program, 0) for program, bits in edges.items())

    def add(self, edges, said):
        new = self.is_new(edges, said)
        self.messages.add(said)
        self.messages.discard(None)
        for program, bits in edges.items():
            self.edges[program] = self.edges.get(program, 0) | bits
        return new


def shown_by_all(binaries, streams, often=False):
    with multiprocessing.Pool(WORKERS) as pool:
        return list(zip(streams, pool.starmap(shown_by, [(binaries, stream, None, often) for stream in streams], chunksize=1)))


def trim(binaries, limit, *streams):
    """Cases at or below the limit all stay: the difference between two of them may be in something else than an edge."""
    known, large = Known(), []
    for stream, cases in shown_by_all(binaries, streams, often=False):
        for size, name, edges, said in cases:
            if size > int(limit):
                large.append((size, name, stream, edges, said))
            else:
                known.add(edges, said)
    drop = {}
    for size, name, stream, edges, said in sorted(large, key=lambda case: case[:3]):
        if not known.add(edges, said):
            drop.setdefault(stream, []).append(name)
            print("%s %s goes: %d bytes" % (os.path.basename(stream), name, size))
    for stream, names in drop.items():
        tree = os.path.join(tempfile.mkdtemp(prefix="trim-"), "tree")
        case_form.Collection.replay("open", stream, tree)
        for name in names:
            shutil.rmtree(os.path.join(tree, "before", name))
            shutil.rmtree(os.path.join(tree, "after", name))
        case_form.Collection.replay("close", tree, stream)
        shutil.rmtree(os.path.dirname(tree))
    print("%d of %d large cases stay" % (len(large) - sum(map(len, drop.values())), len(large)))


def chunk_shows(binaries, gate, target_name, seeds, known):
    """What each input of these seeds shows, when it is new."""
    target = case_random.target(target_name, gate)
    with tempfile.TemporaryDirectory(prefix="random-") as scratch:
        tree = os.path.join(scratch, "tree")
        for name, write_case in target.cases(seeds):
            write_case(os.path.join(tree, "before", name))
            case_form.write(os.path.join(tree, "after", name, "run"), "")
            case_form.write(os.path.join(tree, "after", name, "exit"), "")
            shutil.copy(os.path.join(tree, "before", name, "run"), os.path.join(tree, "after", name, "run"))
        shown = shown_by(binaries, None, tree)
        if target_name in TWICE:
            shown = [(size, name, {program: bits & edges.get(program, 0) for program, bits in again.items()}, said if said == said_again else None)
                     for (size, name, edges, said), (_, _, again, said_again) in zip(shown, shown_by(binaries, None, tree))]
        return [(size, name, edges, said) for size, name, edges, said in shown if known.is_new(edges, said)]


def random_cases(gate, binaries, out, target_name, first, count, *streams):
    known = Known()
    for _ in range(2 if target_name in TWICE else 1):
        for _, cases in shown_by_all(binaries, streams):
            for _, _, edges, said in cases:
                known.add(edges, said)
    seeds, step = range(int(first), int(first) + int(count)), case_random.step(target_name)
    with multiprocessing.Pool(WORKERS) as pool:
        chunks = pool.starmap(chunk_shows, [(binaries, gate, target_name, seeds[start:start + step], known) for start in range(0, len(seeds), step)], chunksize=1)
    new = [name for _, name, edges, said in sorted((case for chunk in chunks for case in chunk), key=lambda case: case[:2]) if known.add(edges, said)]
    print("random-%s: seeds %d to %d, %d inputs show something new" % (target_name, seeds[0], seeds[-1], len(new)))
    if new:
        case_random.record(gate, out, target_name, new, binaries)


if __name__ == "__main__":
    {"build": build, "trim": trim, "random": random_cases}[sys.argv[1]](*[os.path.abspath(word) if "/" in word else word for word in sys.argv[2:]])
