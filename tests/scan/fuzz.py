#!/usr/bin/env python3
"""Differential fuzzing of rigor-scan against the Python fact scanners of a gate checkout.

    python3 -I tests/scan/fuzz.py text --gate CHECKOUT --scanner BIN [--rounds N] [--seed N] [--jobs N]
    python3 -I tests/scan/fuzz.py nm   --gate CHECKOUT --scanner BIN ...

`text` mutates the preprocessed texts of the recorded cases and generates C-like ones, and compares the whole facts file
of `cscan` and of `facts_modes`. `nm` mutates the symbol listings two scanners read. `trees` and `sources` (fuzz_trees.py) are
for `structure_scan`; `sources` reads the list of C files SCAN_SOURCES and runs clang. `objects` (fuzz_objects.py) changes real object
files (the list SCAN_OBJECTS) and has the real SCAN_NM read them. A difference is kept in --keep DIR.
"""

import argparse
import concurrent.futures
import contextlib
import glob
import io
import os
import random
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import fuzz_objects  # noqa: E402
import fuzz_trees  # noqa: E402
import probe  # noqa: E402
import store  # noqa: E402

UNITS = 40
SYSTEM = "buck-out/v2/art/toolchains/0123456789abcdef/__sysroot__/tree/usr/include"
VENDOR = "buck-out/v2/art/gate/third_party/mbedtls/__h__/0123456789abcdef/buck-headers/mbedtls/ssl.h"
GATE = "buck-out/v2/gen/gate/0123456789abcdef/rt/__require__/buck-headers/rt/platform.h"
FILES = ["a.c", "core/core.h", SYSTEM + "/stdint.h", SYSTEM + "/bits/x.h", VENDOR, GATE, "<built-in>", "<command line>",
         "buck-out/v2/gen/root/0123456789abcdef/core/__core__/buck-headers/core/core.h"]
OUT = "buck-out/v2/gen/root/0123456789abcdef/p/__facts__/facts.json"
WORDS = """
int char void static extern const typedef struct union enum return if else for while do switch case default sizeof inline
register restrict _Noreturn typeof __attribute__ __asm__ asm _Pragma __builtin_memcpy __atomic_load alloca rigor_require x y z p q
f g h memcpy uint16_t T U ; ; ; , , ( ( ( ) ) ) { { } } [ ] = = * * & & -> . : ? + - < > ! ~ | ^ % / ## # <% %> <: :> %: 0 1 'a' "s"
1.5e+3 L"w" u8"x" \\ == += << >>= && || ++ ...
""".split()
DIRECTIVES = ["#define x 1", "#define T(a) (a)", "#define U a;b", "#undef x", "#undef q", "#pragma once", "#define uint16_t y", "#define",
              "%:pragma weak f", "#define memcpy", "#define RIGOR_RT_PLATFORM_H", "#define if", "#define _X 2", "#define MBEDTLS_Z", "#pragmax"]


def line_of(source):
    chance = source.random()
    if chance < 0.12:
        flags = source.choice(["", "", " 1", " 2", " 1 3", " 2 3 4", " 3", " 12", " 2 1"])
        return '# %d "%s"%s' % (source.choice([1, 2, 5, 30, 0]), source.choice(FILES), flags)
    if chance < 0.2:
        return source.choice(DIRECTIVES)
    return " ".join(source.choice(WORDS) for _ in range(source.randrange(1, 14)))


def generated(source):
    return "\n".join(['# 1 "a.c"'] + [line_of(source) for _ in range(source.randrange(1, 40))]).encode()


def mutated(source, seeds, separators=(b"\n",)):
    """A seed with a few lines or bytes changed."""
    data = source.choice(seeds)
    for _ in range(source.randrange(1, 6)):
        separator = source.choice(separators)
        parts = data.split(separator)
        at, other = source.randrange(len(parts)), source.choice(source.choice(seeds).split(separator))
        kind = source.randrange(7)
        if kind == 0:
            parts.insert(at, other)
        elif kind == 1:
            del parts[at]
        elif kind == 2:
            parts[at:at] = parts[at:at + source.randrange(1, 4)]
        elif kind == 3:
            parts[at] = other
        elif kind == 4:
            words = parts[at].split(b" ")
            words[source.randrange(len(words))] = source.choice(WORDS).encode()
            parts[at] = b" ".join(words)
        else:
            line = bytearray(parts[at] or b" ")
            line[source.randrange(len(line))] = source.choice(b"\x00\xff\xc3\xe2(){};\"'\\#\n\r\t" + bytes([source.randrange(256)]))
            parts[at] = bytes(line)
        data = separator.join(parts)
    return data


def text_seeds():
    found = []
    for path in glob.glob(os.path.join(HERE, "data", "*.json.xz")):
        for case in store.read(path) if "probe" not in path else []:
            found += [data for name, data in case["files"].items() if name.endswith(".i") and len(data) < 200000]
    return sorted(set(found))


class Text:
    """Mutated preprocessed texts, all units of one cscan run and of one facts_modes run."""

    def __init__(self, gate):
        self.cscan = probe.load_cscan(gate)
        self.cscan.read_symbols = lambda nm, path: ([], [], [], [])
        self.cscan.read_data = lambda nm, path: []
        sys.path.insert(0, os.path.join(gate, "gate"))
        import rigor_lib.facts_modes as modes
        modes._cscan = lambda path=None: self.cscan
        self.modes = modes
        self.seeds = text_seeds()
        self.platform = open(os.path.join(gate, "rt/platform.h"), "rb").read()

    def write(self, source, directory):
        for path, data in ((SYSTEM + "/stdint.h", b"typedef int T; int memcpy(int x);\n"), (SYSTEM + "/bits/x.h", b"#define q(a) a##y\n"),
                           (VENDOR, b"struct z { int y; };\n"), ("rt/platform.h", self.platform), ("prefixes", b"mbedtls_\n"), ("a.o", b"")):
            os.makedirs(os.path.join(directory, os.path.dirname(path)), exist_ok=True)
            with open(os.path.join(directory, path), "wb") as handle:
                handle.write(data)
        os.makedirs(os.path.join(directory, os.path.dirname(OUT)))
        for index in range(UNITS):
            with open(os.path.join(directory, "%d.i" % index), "wb") as handle:
                handle.write(generated(source) if source.random() < 0.5 else mutated(source, self.seeds))

    @staticmethod
    def common(units):
        return ["--label", "//p:p", "--system-root", SYSTEM, "--vendor-marker", "/art/gate/third_party/", "--gate-cell", "gate",
                "--product-cell", "root", "--product-root", ".", "--out", OUT] + units

    def runs(self, indexes):
        facts, calls, inert = [], [], []
        for index in indexes:
            facts += ["--unit", "%03d" % index, "%d.i" % index, "a.o"]
            calls += ["--unit", "%03d" % index, "%d.i" % index]
            inert += ["--inert", "%03d" % index, "%d.i" % ((index + 1) % UNITS)] if index % 3 == 0 else []
        yield "cscan", ["--kind", "c_library", "--nm", "/bin/true", "--gate-header", "rt/platform.h", "--reserved-prefixes",
                        "prefixes"] + self.common(facts) + inert
        yield "facts_modes", ["scan", "--cscan", "x"] + self.common(calls)

    def python(self, tool, argv):
        return self.cscan.main(argv) if tool == "cscan" else self.modes.scan_main(argv[1:])


NM_STUB = b'#!/bin/sh\nfor last; do :; done\ncase "$*" in\n-g*posix*) exec cat "$last.posix" ;;\n-g*) exec cat "$last.global" ;;\n*) exec cat "$last.sysv" ;;\nesac\n'
POSIX = b"core_f T 0 10\ncore_w W 0 4\nputs U\nshared D 0 8\ntable D 0 8\nodd V 0 1\nifunc i 0 3\nc C 4 4\nmissing w\n"
SYSV = (b"\n\nSymbols from a.o:\n\nName                  Value   Class        Type         Size             Line  Section\n"
        b"shared              |0000000000000000|   D  |            OBJECT|0000000000000008|     |.data\n"
        b"table               |0000000000000000|   D  |            OBJECT|0000000000000008|     |.data.rel.ro.local\n"
        b"local               |0000000000000000|   b  |            OBJECT|00000000000000ff|     |.bss.local\n"
        b"thread              |0000000000000000|   B  |               TLS|0000000000000010|     |.tbss\n"
        b"common              |0000000000000004|   C  |            OBJECT|0000000000000004|     |*COM*\n"
        b"core_f              |0000000000000000|   T  |              FUNC|0000000000000010|     |.text\n"
        b"text                |0000000000000000|   r  |            OBJECT|0x1_0|     |.rodata.str\n")
NM_EXTRA = [b"a b", b"-5", b"0x", b"+ff", b"_1", b"1__0", "\u0661\u0662".encode(), "\u00a0".encode(), b"\x1c", b"\x0b", b"\xff", b"\r", b"f" * 40,
            b"f" * 5000, "\u01c5".encode(), "\u00aa".encode(), "\u2028".encode(), b"TLS", b"OBJECT", b"|", b"d", b"D", b""]


class Listing:
    """Mutated `llvm-nm` listings, read by cscan and tp_facts: what an object's symbol names can make of them."""

    def __init__(self, gate):
        sys.path.insert(0, os.path.join(gate, "gate"))
        self.cscan = probe.load_cscan(gate)
        self.cscan.subprocess = self
        self.PIPE = subprocess.PIPE
        namespace = {"__name__": "tp_facts"}
        with open(os.path.join(gate, "third_party/tp_facts.py"), encoding="utf-8") as handle:
            exec(compile(handle.read(), "tp_facts.py", "exec"), namespace)   # the frozen gate's own file
        namespace["load_cscan"], namespace["subprocess"] = lambda path: self.cscan, self
        self.library = namespace["main"]

    def run(self, argv, **_):
        """`subprocess.run` of the stub, without a process."""
        suffix = ".posix" if "--format=posix" in argv else ".global" if "-g" in argv else ".sysv"
        with open(argv[-1] + suffix, "rb") as handle:
            text = handle.read().decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        return subprocess.CompletedProcess(argv, 0, text, "")

    def listing(self, source, seed):
        data = mutated(source, [seed], (b"\n", b"|", b" ")) if source.random() < 0.9 else seed
        for _ in range(source.randrange(3)):
            at = source.randrange(len(data) + 1)
            data = data[:at] + source.choice(NM_EXTRA) + data[at:]
        if source.random() < 0.3:
            cells = data.split(b"|")
            cells[source.randrange(len(cells))] = source.choice(NM_EXTRA)
            data = b"|".join(cells)
        return data

    def write(self, source, directory):
        os.makedirs(os.path.join(directory, os.path.dirname(OUT)))
        with open(os.path.join(directory, "nm"), "wb") as handle:
            handle.write(NM_STUB)
        os.chmod(os.path.join(directory, "nm"), 0o755)
        for index in range(UNITS):
            for suffix, seed in ((".posix", POSIX), (".global", SYSV), (".sysv", SYSV)):
                with open(os.path.join(directory, "%d.o%s" % (index, suffix)), "wb") as handle:
                    handle.write(self.listing(source, seed))
        with open(os.path.join(directory, "a.i"), "wb") as handle:
            handle.write(b"")

    def runs(self, indexes):
        facts = [word for i in indexes for word in ("--unit", "%03d" % i, "a.i", "%d.o" % i)]
        library = [word for i in indexes for word in ("--unit", "%03d" % i, "%d.o" % i)]
        yield "cscan", ["--kind", "c_library", "--nm", "./nm"] + Text.common(facts)
        yield "tp_facts", ["--label", "//p:p", "--cscan", "x", "--nm", "./nm", "--gate-cell", "gate", "--out", OUT] + library

    def python(self, tool, argv):
        return self.cscan.main(argv) if tool == "cscan" else self.library(argv)


def outcome(run):
    """(exit code, error line, output) of a run in the current directory."""
    if os.path.exists(OUT):
        os.unlink(OUT)
    code, error = run()
    if not os.path.exists(OUT):
        return code, error, None
    with open(OUT, "rb") as handle:
        return code, error, handle.read()


def python_run(target, tool, argv):
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            return target.python(tool, argv), ""
    except SystemExit as error:
        return 1, "%s\n" % error.code
    except Exception as error:  # a traceback of the script: exit 1 and this line last
        return 1, "%s: %s\n" % (type(error).__name__, error)


def scanner_run(scanner, tool, argv):
    done = subprocess.run([scanner, tool] + argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120, check=False)
    return done.returncode, done.stderr.decode("utf-8", "replace")


TARGETS = {"text": Text, "nm": Listing, "trees": fuzz_trees.Trees, "sources": fuzz_trees.Sources,
           "objects": fuzz_objects.Objects}
SHAPE_ERRORS = ("TypeError: ", "AttributeError: ", "IndexError: ", "KeyError: ")
STRICTER = "TypeError: a place without a line\n"   # clang writes no such place; Python fails only when it sorts two of them
STATE = {}


def one_round(options, seed):
    """Compare one directory of units; a refused run is tried again unit by unit. Returns (runs, refused, differing)."""
    if options.target not in STATE:
        STATE[options.target] = TARGETS[options.target](os.path.realpath(options.gate))
    target, source = STATE[options.target], random.Random(seed)
    counts = [0, 0, 0]
    directory = os.path.realpath(tempfile.mkdtemp(prefix="fuzz-"))
    target.write(source, directory)
    os.chdir(directory)

    def compare(indexes):
        for tool, argv in target.runs(indexes):
            wanted = outcome(lambda: python_run(target, tool, argv))
            got = outcome(lambda: scanner_run(options.scanner, tool, argv))
            if wanted[0] != 0 and len(indexes) > 1:
                yield tool
            elif wanted != got and not (got[0] == 1 and got[2] is None and (got[1] == STRICTER or wanted[1].startswith(SHAPE_ERRORS))):
                counts[2] += 1
                print("seed %d units %s %s: python %.300r %.300r, c %.300r %.300r" % ((seed, indexes, tool) + wanted[:2] + got[:2]), flush=True)
            counts[0] += len(indexes) if wanted[0] == 0 else len(indexes) == 1
            counts[1] += wanted[0] != 0 and len(indexes) == 1
    if getattr(target, "separate", False) or list(compare(list(range(UNITS)))):
        for index in range(UNITS):
            list(compare([index]))
    os.chdir("/")
    if counts[2] and options.keep:
        shutil.copytree(directory, os.path.join(options.keep, "%s-%d" % (options.target, seed)), dirs_exist_ok=True)
    shutil.rmtree(directory)
    return counts


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("target", choices=sorted(TARGETS))
    parser.add_argument("--gate", required=True)
    parser.add_argument("--scanner", required=True)
    parser.add_argument("--rounds", type=int, default=100)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--keep")
    options = parser.parse_args(argv)
    options.scanner = os.path.realpath(options.scanner)
    seeds = range(options.seed, options.seed + options.rounds)
    with concurrent.futures.ProcessPoolExecutor(options.jobs) as pool:
        counts = list(pool.map(one_round, [options] * len(seeds), seeds))
    runs, refused, bad = (sum(count[i] for count in counts) for i in range(3))
    print("fuzz %s: %d unit runs, %d refused by Python, %d differing" % (options.target, runs, refused, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
