#!/usr/bin/env python3
"""Collect scanner cases from the gate's own unit tests.

    python3 -I tests/scan/harvest.py --gate CHECKOUT --out DIR [TEST_MODULE ...]

Runs the tests of the checkout in this process and notes every run of a scanner script (its arguments and the files of
its directory) and every text a test hands to the fact scanner's `Collector` (made into a `cscan` run with an empty
object). Each case is then recorded from the Python scanner (`sandbox`) and written to OUT/unit-<tool>.json.xz.
"""

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import sandbox  # noqa: E402
import store  # noqa: E402
import trees  # noqa: E402

MODULES = """
test_cscan test_cscan_builtins test_directive_lexer test_facts test_facts_exports test_facts_modes test_gate_guards
test_gate_origin test_guarded_features test_guards test_libc_calls test_lifetime test_macro_pasted_names
test_macro_rename_before test_macro_shadowing test_macro_shape test_mode_headers test_mutable_data test_product_cell
test_product_root test_require test_stack_escape test_structure_conv_origin test_structure_scan test_structure_scan_casts
test_structure_scan_chars test_structure_scan_effects test_structure_scan_intcasts test_structure_scan_names
test_structure_scan_types test_structure_scan_unions test_structure_types test_structure_vendor test_structure_wrapper
test_unicode_directives test_vendor_path
""".split()
OUT = "buck-out/v2/gen/root/0123456789abcdef/p/__facts__/facts.json"
EMPTY_NM = b"#!/bin/sh\nexit 0\n"
LARGEST = 1 << 20


def files_below(directory):
    """{path: bytes}, [executables] and [directories] of a small tree; None when it is a whole checkout."""
    found, executables, directories, size = {}, [], [], 0
    for root, names, files in os.walk(directory):
        directories += [os.path.relpath(os.path.join(root, name), directory) for name in names]
        for name in files:
            path = os.path.join(root, name)
            with open(path, "rb") as handle:
                data = handle.read()
            size += len(data)
            if size > LARGEST:
                return None
            shown = os.path.relpath(path, directory)
            found[shown] = data
            if os.access(path, os.X_OK):
                executables.append(shown)
    return found, sorted(executables), sorted(directories)


def marked_case(case, root):
    """The case with the directory it was noted in written as `{ROOT}`."""
    root = os.path.realpath(root)
    case["argv"] = [a.replace(root, "{ROOT}") for a in case["argv"]]
    case["files"] = {path: data.replace(root.encode(), b"{ROOT}") for path, data in case["files"].items()}
    return case


class Harvest:
    def __init__(self, gate):
        self.gate = gate
        self.cases = {}
        self.skipped = []
        self.test = "?"
        self.inside = False

    def add(self, case):
        key = sandbox.digest(repr((case["tool"], case["argv"], sorted(case["files"].items()))).encode())
        self.cases.setdefault(key, dict(case, name="%s.%d" % (self.test, len(self.cases))))

    def script(self, argv, directory):
        """A run of a scanner script, or None for any other command."""
        names = {os.path.join(self.gate, path): tool for tool, path in sandbox.SCRIPTS.items()}
        for at, argument in enumerate(argv):
            if str(argument) in names and (at == 0 or argv[at - 1] != "--cscan"):
                self.note_script(names[str(argument)], [str(a) for a in argv[at + 1:]], directory)
                return

    def note_script(self, tool, argv, directory):
        directory = directory or os.path.dirname(argv[argv.index("--nm") + 1])
        noted = files_below(directory)
        if noted is None:
            self.skipped.append((self.test, tool, argv[:4]))
            return
        files, executables, directories = noted
        cscan = os.path.join(self.gate, sandbox.SCRIPTS["cscan"])
        argv = [self.of_gate(files, a.replace(cscan, "{CSCAN}")) for a in argv]
        self.add(marked_case({"tool": tool, "argv": argv, "files": files, "executables": executables,
                              "directories": directories}, directory))

    def of_gate(self, files, argument):
        """An argument that names a file of the checkout names a copy of it in the sandbox."""
        if not argument.startswith(self.gate + "/") or not os.path.isfile(argument):
            return argument
        shown = "gate-files/" + os.path.relpath(argument, self.gate)
        with open(argument, "rb") as handle:
            files[shown] = handle.read()
        return shown

    def text(self, collector, text):
        """A text given to a collector, as a run of cscan that reads it as its only unit."""
        base = collector.output_root.base or ""
        argv = ["--label", "//p:p", "--kind", "c_library", "--nm", "./nm", "--gate-cell", "gate",
                "--product-cell", collector.product_cell, "--product-root", collector.noted_root, "--out", OUT]
        for option, values in (("--system-root", [root[:-1] for root in collector.roots]),
                               ("--vendor-marker", collector.vendor), ("--gate-marker", collector.gate_markers)):
            argv += [word for value in values for word in (option, value)]
        files = {"a.i": text.encode("utf-8", "surrogateescape"), "a.o": b"", "nm": EMPTY_NM}
        for paths in collector.gate_guards.values():
            for path in paths:
                self.take(files, path, base)
                argv += ["--gate-header", path]
        for _, path in collector.entered:
            self.take(files, path, base)
        if collector.prefixes:
            files["prefixes"] = "".join(p + "\n" for p in collector.prefixes).encode()
            argv += ["--reserved-prefixes", "prefixes"]
        argv += ["--unit", "a.c.o", "a.i", "a.o"]
        case = {"tool": "cscan", "argv": argv, "files": files, "executables": ["nm"],
                "directories": [os.path.dirname(OUT)]}
        self.add(marked_case(case, base) if base else case)

    def take(self, files, path, base):
        """Put the file at `path` among the files; the tests write a gate header `gate/rt/platform.h` for `rt/platform.h`."""
        shown = os.path.relpath(path, base) if base and os.path.isabs(path) else os.path.normpath(path)
        for real in (path, os.path.join(self.gate, shown.partition("/")[2])):
            if not shown.startswith("..") and os.path.isfile(real):
                with open(real, "rb") as handle:
                    files[shown] = handle.read()
                return


    def structure(self, files, make):
        """A call of the structure scanner with a `Files`, as a run of the script in a copy of its project root."""
        base = files.output_root.base
        options = ["--product-cell", files.product_cell, "--product-root", files.noted_root]
        for option, values in (("--system-root", [root[:-1] for root in files.roots]), ("--vendor-marker", files.vendor),
                               ("--gate-marker", files.gate)):
            options += [word for value in values for word in (option, value)]
        noted = files_below(base)
        if noted is None:
            self.skipped.append((self.test, "structure_scan", base))
            return
        case = make(noted[0], options)
        case["directories"] = sorted(set(case["directories"] + noted[2]))
        self.add(marked_case(case, base))


def watch_structure(harvest):
    """Note the calls of the structure scanner's functions, and the types the tests ask about."""
    from rigor_lib import structure_scan as scan

    plain_init, plain_unit, plain_declared = scan.Files.__init__, scan.unit_facts, scan.check_declared
    plain_types, plain_function, plain_held = scan.Types.__init__, scan.Types.function, scan.Types.function_types

    def init(self, *args, **kwargs):
        plain_init(self, *args, **kwargs)
        self.noted_root = kwargs["product_root"]

    def unit(label, src, ast, include_text, files):
        dump = json.dumps(ast).encode()
        harvest.structure(files, lambda found, options: trees.unit_case(dump, src, include_text, found, options))
        harvest.inside = True
        try:
            return plain_unit(label, src, ast, include_text, files)
        finally:
            harvest.inside = False

    def declared(paths, files):
        cells = ["--product-cell", files.product_cell, "--product-root", files.noted_root]
        harvest.structure(files, lambda found, options: trees.declared_case(paths, found, cells))
        return plain_declared(paths, files)

    def types(self, root):
        plain_types(self, root)
        self.noted = [] if harvest.inside else root.get("inner", [])

    def ask(self, text):
        if not harvest.inside and self.noted:
            tree = trees.type_tree(self.noted, [text])
            harvest.add(trees.unit_case(tree, "p/a.c", "", {"p/a.c": b"int a;\n"}))

    def function(self, text, pointer):
        ask(self, text)
        return plain_function(self, text, pointer)

    def held(self, text, deep):
        ask(self, text)
        return plain_held(self, text, deep)
    scan.Files.__init__, scan.unit_facts, scan.check_declared = init, unit, declared
    scan.Types.__init__, scan.Types.function, scan.Types.function_types = types, function, held


def watch(harvest):
    """Note the runs and texts of the tests as they make them."""
    from rigor_lib import cscan

    plain_run, plain_init, plain_scan = subprocess.run, cscan.Collector.__init__, cscan.Collector.scan

    def run(argv, *args, **kwargs):
        if isinstance(argv, (list, tuple)):
            harvest.script(list(argv), kwargs.get("cwd"))
        return plain_run(argv, *args, **kwargs)

    def init(self, *args, **kwargs):
        plain_init(self, *args, **kwargs)
        self.noted_root = kwargs["product_root"]

    def scan(self, text):
        try:
            return plain_scan(self, text)
        finally:
            harvest.text(self, text)
    subprocess.run, cscan.Collector.__init__, cscan.Collector.scan = run, init, scan


HOST_HEADERS = re.compile(rb'^# \d+ "(/usr/include/[^"]+)"', re.M)


def hermetic(case, gate):
    """The recorded case with the answers of the program it starts instead of the program, and with the headers of this
    machine as files of its own; None when it needs something else of this machine."""
    if b"/usr/lib/" in case["stderr"]:
        return None
    program = sandbox.started_program(case["argv"])
    if program is not None and not program.startswith("buck-out"):
        case = listened(case, gate, program)
    headers = {path for data in case["files"].values() for path in HOST_HEADERS.findall(data)}
    if not headers:
        return case
    case = replaced(case, "/usr/include", "{ROOT}/usr/include")
    for path in headers:
        with open(path, "rb") as handle:
            case["files"][path[1:].decode()] = handle.read()
    for answer in case.get("programs", []):
        answer["overlay"] = sandbox.ANY_OVERLAY
    return listened(case, gate, case["programs"][0]["argv"][0]) if case.get("programs") else sandbox.record(case, gate)


def listened(case, gate, program):
    """The case with what its program answers (a program of this machine, a script of the case or recorded answers)."""
    with sandbox.Sandbox(case) as box, tempfile.TemporaryDirectory() as answers:
        path = os.path.normpath(os.path.join(box.root, program.replace("{ROOT}", box.root))) if "/" in program else ""
        inside = path.startswith(box.root)
        real = path + ".real" if inside else shutil.which(program)
        name = os.path.relpath(path, box.root) if inside else "program"
        if real is None or (inside and not os.path.exists(path)):
            return case
        if inside:
            os.rename(path, real)
        sandbox.write_listener(os.path.join(box.root, name), answers, real)
        box.case = dict(case, argv=["./" + name if word == program else word for word in case["argv"]])
        got = box.run(sandbox.python_command(gate, case["tool"]), os.path.join(gate, sandbox.SCRIPTS["cscan"]))
        programs = [replaced(found, box.root, "{ROOT}") for found in sandbox.heard(answers)]
        files = {key: data for key, data in case["files"].items() if key != name}
        made = dict(box.case, files=files, programs=programs, executables=[], **got)
    return sandbox.record(made, gate)


def replaced(value, old, new):
    """`value` with `old` written as `new` in every text of it."""
    if isinstance(value, dict):
        return {replaced(key, old, new): replaced(item, old, new) for key, item in value.items()}
    if isinstance(value, list):
        return [replaced(item, old, new) for item in value]
    if isinstance(value, bytes):
        return value.replace(old.encode(), new.encode())
    return value.replace(old, new) if isinstance(value, str) else value


class Result(unittest.TextTestResult):
    harvest = None

    def startTest(self, test):
        self.harvest.test = test.id().split("tests.", 1)[-1]
        super().startTest(test)


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--gate", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("modules", nargs="*")
    options = parser.parse_args(argv)
    gate = os.path.realpath(options.gate)
    sys.path.insert(0, os.path.join(gate, "gate"))
    os.chdir(os.path.join(gate, "gate"))
    Result.harvest = harvest = Harvest(gate)
    watch(harvest)
    watch_structure(harvest)
    suite = unittest.defaultTestLoader.loadTestsFromNames(["tests." + name for name in options.modules or MODULES])
    unittest.TextTestRunner(verbosity=0, resultclass=Result).run(suite)
    with concurrent.futures.ProcessPoolExecutor(6) as pool:
        cases = list(pool.map(sandbox.record, harvest.cases.values(), [gate] * len(harvest.cases)))
        cases = [case for case in pool.map(hermetic, cases, [gate] * len(cases)) if case is not None]
    os.makedirs(options.out, exist_ok=True)
    for tool in sandbox.SCRIPTS:
        of_tool = [case for case in cases if case["tool"] == tool]
        if of_tool:
            store.write(os.path.join(options.out, "unit-%s.json.xz" % tool), of_tool)
        print("%s: %d cases" % (tool, len(of_tool)))
    for skipped in harvest.skipped:
        print("skipped: %r" % (skipped,))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
