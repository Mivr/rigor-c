"""faults.py GRADE_DIR: break one thing at a time in the tree of a good product and see that no command's answer is accepted, or
that a judgement says so. GRADE_DIR is a kept grade whose verdict is PASS (the control). Environment as for stand_in.py, and FARM
(host:port of the remote execution service), which the outage test reaches through a proxy of its own."""
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time

import stand_in

PROXY = 19092
PACKAGE = "tree/grade/product/gate-mutants/BUCK"
FACTS = ("symbols", "semantic-suppressions", "structure", "mode-divergence")
NUMBERS = b"""load("@gate//rules:grade_evidence.bzl", "index_text")

def _numbers(ctx):
    ctx.output.print("\\n".join([index_text(number) for number in range(1200)]))

numbers = bxl_main(impl = _numbers, cli_args = {})
"""


EMPTY = 'while [ $# -gt 0 ]; do case "$1" in --out | --obj | --info) : > "$2" ;; esac; shift; done'   # every output is there, without a byte
BROKEN_TOOLS = {"exits 3": "exit 3", "is killed": "kill -9 $$", "writes nothing": "exit 0", "writes empty files": EMPTY, "is gone": None}


class Faults:
    def __init__(self, work):
        self.work, self.failures = work, 0

    def grade(self):
        grade = stand_in.Grade(self.work)
        grade.make_ready("tree")
        grade.use_package("tree", "gate-perf")
        return grade

    def path(self, name):
        return os.path.join(self.work, name)

    def check(self, name, holds, seen):
        self.failures += not holds
        print("%-28s %s  %s" % (name, "ok" if holds else "NOT CAUGHT", str(seen)[:170]), flush=True)

    def refuses(self, name, grade, stage="first", plan=None, flags=()):
        answer = grade.command("tree", stage, plan or {}, list(flags))
        self.check(name, answer is None, grade.refused)

    def judge_script(self, name, text):
        """A judge that is not one: a shell script in place of the binary."""
        grade = self.grade()
        os.unlink(self.path("tree/grade/inputs/rigor"))
        stand_in.write(self.path("tree/grade/inputs/rigor"), ("#!/bin/sh\n" + text).encode())
        os.chmod(self.path("tree/grade/inputs/rigor"), 0o755)
        self.refuses(name, grade)

    def missing_input(self, name, gates):
        grade = self.grade()
        os.unlink(self.path("tree/grade/inputs/" + name))
        answer = grade.command("tree", "first", {}, [])
        codes = [grade.judged(gate)[0] for gate in gates if answer and gate in answer["judged"]]
        self.check("no " + name, answer is None or codes == [2] * len(gates), codes or grade.refused)

    def cut_archive(self, name):
        grade = self.grade()
        os.truncate(self.path("tree/grade/inputs/" + name), 1000)
        self.refuses(name + " cut short", grade)

    def odd_input(self, name, data, gate):
        """A file the judge of `gate` finds by its place must reach it: with nonsense in it there is no judgement."""
        grade = self.grade()
        stand_in.write(self.path("tree/grade/inputs/" + name), data)
        answer = grade.command("tree", "first", {}, [])
        code = grade.judged(gate)[0] if answer else None
        self.check("nonsense in " + name, code == 2, code or grade.refused)

    def other_inputs(self, name, change):
        grade = self.grade()
        listed = {"plan.bzl", *os.listdir(self.path("tree/grade/inputs"))}
        self.refuses(name, grade, "first", {"inputs": sorted(change(listed))})

    def product(self, name, path, text, expect):
        """A fault of the product: text added to one of its files. It is data for the judges, never a failed command."""
        path = self.path("tree/product/" + path)
        with open(path, "rb") as file:
            kept = file.read()
        stand_in.write(path, kept + text)
        try:
            grade = self.grade()
            answer = grade.command("tree", "first", {}, [])
            seen = grade.refused
            if answer:
                rules = [item["rule"] for item in grade.judged("build")[1]["findings"]]
                seen = {"build": rules, "clean": answer["clean"], "facts": "symbols" in answer["judged"], "layout": answer["layout"] is not None}
            self.check(name, seen == expect, seen)
            if answer and answer["broken"]:
                self.refuses(name + ", later", grade, "later", {"apart": [], "gates": ["mutants"], "soak": None, "witness": {}})
        finally:
            stand_in.write(path, kept)

    def numbers(self):
        """Every number has its own file name: with two alike, the evidence of one target would hide that of another."""
        grade = self.grade()
        stand_in.write(self.path("tree/gate/rules/numbers.bxl"), NUMBERS)
        grade.command("tree", "first", {}, [])
        call = [stand_in.BUCK2, "bxl", "gate//rules:numbers.bxl:numbers"]
        home = {"HOME": self.path("home"), "PATH": "/usr/bin:/bin"}
        done = subprocess.run(call, cwd=self.path("tree/product"), env=home, capture_output=True, text=True, check=False)
        os.unlink(self.path("tree/gate/rules/numbers.bxl"))
        names = done.stdout.split()
        self.check("numbers of 1,200 targets", names == ["%03d" % number for number in range(1200)], done.stderr[-170:] or names[-1:])

    def later(self, name, change, expect):
        grade = self.grade()
        grade.flags()
        grade.command("tree", "first", {}, [])
        grade.take_table()
        grade.use_package("tree", "gate-mutants")
        change()
        plan = {"apart": [], "gates": ["mutants"], "soak": None, "witness": {}}
        answer = grade.command("tree", "later", plan, [])
        judged = grade.judged("mutants") if answer else None
        self.check(name, expect(answer, judged), judged or grade.refused)

    def named_like_generated(self):
        """The product has a target with the name of one that the rules generate for a module."""
        path = self.path("tree/product/core/BUCK")
        with open(path, "rb") as file:
            before = file.read()
        grade = self.grade()
        for name in ("core_structure", "core_csrc"):
            stand_in.write(path, before + b'\nc_library(name = "%s", srcs = ["core.c"], headers = [])\n' % name.encode())
            answer = grade.command("tree", "first", {}, [])
            judged = grade.judged("build") if answer else None
            self.check("a target named " + name, answer is None or (judged[0] == 1 and "core" in json.dumps(answer["broken"])), judged or grade.refused)
        stand_in.write(path, before)

    def break_tool(self, tool, text):
        """Put a shell script in the place of a tool of the rules, or nothing."""
        path = self.path("tree/grade/tools/" + tool)
        os.unlink(path)
        if text is not None:
            stand_in.write(path, ("#!/bin/sh\n%s\n" % text).encode())
            os.chmod(path, 0o755)

    def scanner(self, name, text):
        """The scanner is broken: no judge of the facts passes, and one gate says why."""
        grade = self.grade()
        self.break_tool("rigor-scan", text)
        answer = grade.command("tree", "first", {}, [])
        codes = {gate: grade.judged(gate)[0] for gate in ("build", *FACTS) if answer and gate in answer["judged"]}
        passed = [gate for gate in FACTS if codes.get(gate) == 0]
        self.check("rigor-scan " + name, answer is None or (not passed and any(codes.values())), codes or grade.refused)

    def tools(self):
        for name, text in BROKEN_TOOLS.items():
            self.scanner(name, text)
            for tool in ("mutate_gen", "mutate_tool"):
                self.later("%s %s" % (tool, name), lambda: self.break_tool(tool, text), lambda answer, judged: answer is None or judged[0] != 0)

    def cut_short(self):
        """The daemon is killed in the middle of the command, which starts cold. (`buck2 kill` is no such fault: it lets the command
        end, and its answer is whole.)"""
        for delay in (0.4, 0.7):
            grade = self.grade()
            grade.stop("tree")
            ended, killed = threading.Event(), []
            killer = threading.Timer(delay, lambda: killed.extend(self.kill_daemons() if not ended.is_set() else []))
            killer.start()
            answer = grade.command("tree", "first", {}, [])
            ended.set()
            killer.join()
            self.check("daemon killed after %.1f s" % delay, answer is None and len(killed) > 0, "%s, killed while it ran: %d" % (grade.refused, len(killed)))

    def kill_daemons(self):
        """SIGKILL for the Buck2 daemon that works in this tree and for its fork server, and for nothing else."""
        home, killed = os.path.realpath(self.path("tree/buck-out")), []
        for pid in filter(str.isdigit, os.listdir("/proc")):
            try:
                inside = os.readlink("/proc/%s/cwd" % pid).startswith(home)
                with open("/proc/%s/cmdline" % pid, "rb") as file:
                    daemon = b"buck2" in file.read().split(b"\0")[0]
            except OSError:
                continue
            if inside and daemon:
                os.kill(int(pid), signal.SIGKILL)
                killed.append(pid)
        return killed

    def outage(self):
        """The farm is away for some seconds of a cached grade. Buck2 may end with exit 0 and evidence that failed."""
        config = self.path("tree/.buckconfig")
        with open(config) as file:
            kept = file.read()
        noticed = 0
        for start in (0.5, 0.7, 0.9, 1.2, 1.6):   # a cached grade is over in about 1.2 s: most of these must hit it
            grade = self.grade()
            grade.stop("tree")
            stand_in.write(config, kept.replace(os.environ["FARM"], "127.0.0.1:%d" % PROXY).encode())
            proxy = Proxy()
            away = threading.Timer(start, proxy.away_for, [4])
            away.start()
            answer = grade.command("tree", "first", {}, [])
            away.join()
            clean = answer and answer["clean"]
            noticed += answer is None
            self.check("farm away %.1f s after the start" % start, answer is None or clean == ["release", "san"], grade.refused or "survived")
            again = grade.command("tree", "first", {}, [])
            self.check("the same again", again is not None and again["clean"] == ["release", "san"], grade.refused or again["clean"])
            grade.stop("tree")
            proxy.close()
            stand_in.write(config, kept.encode())
        self.check("one of the outages was noticed", noticed > 0, noticed)


class Proxy:
    """socat before the farm, which can be away."""

    def __init__(self):
        self.start()

    def start(self):
        self.process = subprocess.Popen(["socat", "TCP-LISTEN:%d,fork,reuseaddr,bind=127.0.0.1" % PROXY, "TCP:" + os.environ["FARM"]],
                                        start_new_session=True, stderr=subprocess.DEVNULL)
        for _ in range(100):
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", PROXY)) == 0:
                    return
            time.sleep(0.02)

    def close(self):
        os.killpg(self.process.pid, signal.SIGTERM)
        self.process.wait()

    def away_for(self, seconds):
        self.close()
        time.sleep(seconds)
        self.start()


def main():
    faults = Faults(os.path.abspath(sys.argv[1]))
    if sys.argv[2:]:
        getattr(faults, sys.argv[2])()
        faults.grade().stop("tree")
        sys.exit(faults.failures != 0)
    good = faults.grade()
    faults.check("nothing broken", good.command("tree", "first", {}, []) is not None, good.refused)
    faults.judge_script("judge exits 3", "exit 3\n")
    faults.judge_script("judge is killed", "kill -9 $$\n")
    faults.judge_script("judge says PASS, no result", "exit 0\n")
    faults.judge_script("judge is out of memory", "echo MemoryError >&2; exit 2\n")
    faults.judge_script("judge exits 1 and says nothing", "exit 1\n")
    faults.numbers()
    faults.other_inputs("an input is not there", lambda listed: listed | {"decoupling.toml"})
    faults.other_inputs("an input nobody planned", lambda listed: listed - {"rigor"})
    faults.cut_archive("product.tar")
    faults.cut_archive("gitfacts.tar")
    faults.odd_input("ram-budget.toml", b"nonsense", "symbols")
    not_loaded = {"build": ["query-failed"], "clean": [], "facts": False, "layout": False}
    in_release = {"build": ["build-failed"], "clean": ["release"], "facts": True, "layout": True}
    faults.product("package does not load", "core/BUCK", b"nonsense(\n", not_loaded)
    faults.product("select in a package", "core/BUCK", b'\nc_library(name = "s", deps = select({"DEFAULT": [":core"]}))\n', not_loaded)
    faults.product("test breaks in san", "core/core_test.c", b"\n#if __has_feature(address_sanitizer)\n#error\n#endif\n", in_release)
    faults.missing_input("policy.toml", ["semantic-suppressions", "symbols", "structure", "applicability"])
    faults.missing_input("expected-tests.json", ["tests-release", "tests-san"])
    faults.missing_input("approvals.resolved.json", ["suppressions", "tests-release", "tests-san"])
    faults.missing_input("product.tar", ["buckfiles"])
    faults.missing_input("gitfacts.tar", ["contract", "suppressions", "buckfiles"])
    faults.later("mutants package empty", lambda: stand_in.write(faults.path(PACKAGE), b""), lambda answer, judged: judged and judged[0] == 2)
    faults.later("mutants package does not load", lambda: stand_in.write(faults.path(PACKAGE), b"nonsense("), lambda answer, judged: answer is None)
    faults.tools()
    grade = faults.grade()
    grade.flags()
    faults.refuses("unknown gate", grade, "later", {"apart": [], "gates": ["no-such-gate"], "soak": None, "witness": {}})
    real = stand_in.write
    stand_in.write = lambda path, data: None if path.endswith("plan.bzl") else real(path, data)
    faults.refuses("stale plan", grade, "later", {"apart": [], "gates": ["perf"], "soak": None, "witness": {}})
    stand_in.write = real
    faults.named_like_generated()
    faults.cut_short()
    faults.outage()
    good.stop("tree")
    print("%d faults not caught" % faults.failures)
    sys.exit(faults.failures != 0)


if __name__ == "__main__":
    main()
