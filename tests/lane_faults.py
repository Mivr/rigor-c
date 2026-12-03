"""Tests of `rigor lane-mutants` with the gate of grade_faults.py and its stand-in for Buck2: what the command prints, and that nothing that is missing or
forged ends as PASS.

  lane_faults.py run --rigor RIGOR"""
import argparse
import functools
import glob
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from grade_faults import PRODUCT, World, add_signers, sign  # noqa: E402  (a sibling module: python3 -I leaves the script's directory off sys.path)
from grade_runs import SIGNALS, await_stage, end, left  # noqa: E402

POLICY = PRODUCT["policy.toml"] + '\n[module."//core:core"]\nimpl = ["core/core.c"]\nallow = []\nexports = []\n'
WALK = '\n[module."//core:core".perf.walk]\nclass = "O(n)"\nsizes = [200, 800]\nseed = 1\n[module."//core:core".perf.walk.srcs]\n"walk.c" = "int x;"\n'


@functools.lru_cache(maxsize=None)
def recorded(case):
    """What a case of the judge `mutants` has as the report and the perf record of its module, or None."""
    with tempfile.TemporaryDirectory(prefix="lane-") as box:
        subprocess.run([os.path.join(HERE, "replay"), "open", os.path.join(HERE, "cases", "judge", "mutants.cases"), os.path.join(box, "open"), case], check=True)
        texts = []
        for directory in ("reports", "perf"):
            files = glob.glob(os.path.join(box, "open", "before", case, "case", directory, "*"))
            texts.append(open(files[-1], "rb").read() if files else None)
    assert texts[0], "%s has no report" % case
    return texts


class Lane(World):
    def __init__(self, root, rigor, twist="", report="mutants-equivalent-o2-only"):
        super().__init__(root, rigor, twist)
        for name, text in zip(("REPORT-core", "PERF-core"), recorded(report)):
            if text is not None:
                with open(self.at("gate/tools/" + name), "wb") as file:
                    file.write(text)
        self.commit("gate")
        self.write("given/policy.toml", POLICY)

    def lane(self, *more, modules=("//core",), work=True):
        places = ["--product", self.at("given/product.toml"), "--repo", self.at("repo"), *(["--work", self.at("work")] if work else [])]
        return [self.at(self.program), "lane-mutants", *modules, *places, *more]

    def measure(self, *more, modules=("//core",), environment=None, work=True):
        done = subprocess.run(self.lane(*more, modules=modules, work=work), capture_output=True, text=True, stdin=subprocess.DEVNULL,
                              env={**os.environ, **(environment or {})})
        return done.returncode, done.stdout + done.stderr


def expect(outcome, code, *texts):
    assert outcome[0] == code, "want exit %d, got %d: %s" % (code, outcome[0], outcome[1][-900:])
    for text in texts:
        assert text in outcome[1], "%r is not in the output: %s" % (text, outcome[1][-900:])
    assert code == 0 or ": PASS" not in outcome[1], outcome[1]


def twisted(twist, code, *texts, uncached=False):
    return lambda make: expect(make(twist).measure(*(["--uncached"] if uncached else [])), code, *texts)


def survivor(make):
    expect(make("", "mutants-run-survived").measure(), 1, "survived       //core:core  core/core.c:", "finding {", "'survived-mutant'", "verdict of //core:core: FAIL")


def unknown_module(make):
    world = make("")
    expect(world.measure(modules=("//core:other",)), 2, "not a mutated module (a library with sources and tests) of the product: //core:other; known: //core:core")
    expect(world.measure(modules=("//core:cor",)), 2, "of the product: //core:cor; known: //core:core")
    expect(world.measure(modules=("//core", "//core:core")), 2, "asked for twice: //core:core")


def uncommitted(make):
    world = make("")
    world.write("repo/core/new.c", "int untracked;\n")
    expect(world.measure(), 0)
    world.write("repo/core/core.c", "int changed;\n")
    expect(world.measure(), 2, "has uncommitted changes to tracked files")
    expect(world.measure("--head", "HEAD"), 0)
    with open(world.at("work/tree/product/core/core.c"), encoding="utf-8") as file:
        assert file.read() == "int core = 1;\n", "something else than the commit was measured"


def default_work(make):
    world = make("")
    expect(world.measure(environment={"TMPDIR": world.at("scratch")}, work=False), 0)
    assert os.path.isdir(world.at("scratch/lane-mutants/repo/tree")), "the work directory is elsewhere"
    assert world.git("repo", "status", "--porcelain") == "", "something was written into the checkout"


def earlier_reports(make):
    world = make("")
    expect(world.measure(), 0)
    world.write("gate/tools/TWIST", "not-built")
    world.commit("gate")
    expect(world.measure(), 1, "modules built 0 of 1")


def repeated_once(make):
    world = make("exit-lane_mutants:2")
    expect(world.measure(), 2, "`lane_mutants` ended with exit 2")
    assert world.tries("lane_mutants") == 2, "the command is repeated once"


def interrupted(stage, number):
    def case(make):
        world = make("daemon wait-" + stage)
        process = subprocess.Popen(world.lane(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, start_new_session=True,
                                   preexec_fn=lambda: signal.signal(number, signal.SIG_DFL))
        await_stage(world)
        os.kill(process.pid, number)
        expect(end(process), 2, "Interrupted")
        assert not left(world), "a process is left: %s" % left(world)
    return case


def labels(make):
    world = make("")
    for given in ("a", ":a", "//a:", "//:", "//a:b:c", "//a b", "//a:b/c", "product//a", "-5", ""):
        expect(world.measure(modules=(given,)), 2, "not a target label of the product: %r\n" % given)
    for given in ("//", "///"):
        expect(world.measure(modules=(given,)), 2, "no package in %r\n" % given)
    for given in ("//core/", "//core//", "//core:core"):
        expect(world.measure(modules=(given,)), 0, "verdict of //core:core: PASS")
    expect(world.measure("--", "//core", modules=()), 0, "verdict of //core:core: PASS")
    expect(world.measure("--", "//core", "//util", modules=()), 2, "of the product: //util:util; known: //core:core")
    expect(world.measure("//other"), 2, "unrecognized arguments: //other")
    expect(world.measure("--", "//other"), 2, "unrecognized arguments: -- //other")
    expect(world.measure(modules=()), 2, "the following arguments are required: MODULE")


def apart(make):
    """An integration test kills nothing in a grade, so it must kill nothing in a lane."""
    world = make("")
    world.write("given/decoupling.toml", '[tests]\nintegration = ["//core:core_test"]\n')
    expect(world.measure(), 2, "not a mutated module (a library with sources and tests) of the product: //core:core; known: none")
    world.write("given/decoupling.toml", '[tests]\nintegration = ["//util:core_test"]\n')
    expect(world.measure(), 0, "verdict of //core:core: PASS")
    world.write("given/decoupling.toml", "[tests\n")
    expect(world.measure(), 2, "decoupling is not valid TOML")


def perf(report, code, *texts):
    """A survivor that makes a function slower is killed by the cost that the policy promises."""
    def case(make):
        world = make("", report)
        expect(world.measure(), 1, "'survived-mutant'")
        world.write("given/policy.toml", POLICY + WALK)
        expect(world.measure(), code, *texts)
        world.write("given/policy.toml", POLICY + WALK.replace("[200, 800]", '"many"'))
        expect(world.measure(), 2, "sizes")
    return case


def two_modules(make):
    """The table is in the order of the labels, and a report counts only for its own module."""
    world = make("two-modules")
    with open(world.at("gate/tools/REPORT-core"), encoding="utf-8") as file:
        core = file.read()
    ident = hashlib.sha256(b"//lib:lib").hexdigest()[:8]
    lib = re.sub("m_core_core_[0-9a-f]{8}", "m_lib_lib_" + ident, core).replace("core/core.c", "lib/lib.c").replace("core__core", "lib__lib")
    world.write("given/policy.toml", POLICY + POLICY[POLICY.index("[module"):].replace("core", "lib"))
    for reports, code, texts in (((core, lib), 0, ["verdict of //lib:lib, //core:core: PASS"]), ((lib, core), 0, ["verdict of //lib:lib, //core:core: PASS"]), ((core, core), 2, []),
                                 ((core, None), 1, ["modules built 1 of 2", "'mutants-build-failed', 'severity': 'error'"])):
        for name, report in zip(("core", "lib"), reports):
            if report is None:
                os.unlink(world.at("gate/tools/REPORT-" + name))
            else:
                world.write("gate/tools/REPORT-" + name, report)
        world.commit("gate")
        outcome = world.measure(modules=("//lib", "//core"))
        expect(outcome, code, *texts)
        if code == 0:
            assert re.search(r"//core:core +core/core\.c:(.|\n)*//core:core: 1 mutants(.|\n)*//lib:lib +lib/lib\.c:(.|\n)*//lib:lib: 1 mutants", outcome[1]), outcome[1]


def approved(make):
    world = make("", "mutants-run-survived")
    add_signers(world)
    identity = re.search(r"'id': '([0-9a-f]{16})'", world.measure()[1]).group(1)
    expect(world.measure("--approvals", world.at("approvals")), 1, "'survived-mutant'")
    sign(world, "equivalent-mutant", identity)
    expect(world.measure(), 1, "'survived-mutant'")
    expect(world.measure("--approvals", world.at("approvals")), 0, "verdict of //core:core: PASS")


def full_output(make):
    world = make("")
    with open("/dev/full", "w", encoding="utf-8") as full:
        done = subprocess.run(world.lane(), stdout=full, stderr=subprocess.PIPE, text=True, stdin=subprocess.DEVNULL)
    assert done.returncode not in (0, 1), "nothing was printed, and exit %d" % done.returncode


def link_in_the_product(make):
    world = make("")
    os.symlink("/etc/passwd", world.at("repo/core/link"))
    world.commit("repo")
    expect(world.measure(), 2, "assembling the tree: [", "core/link")


def dangerous_work(make):
    """The work directory is cleared: `src` and `tree` of a checkout would be gone."""
    world = make("")
    world.write("repo/src/mine.c", "mine")
    world.write("given/src/mine.c", "mine")
    world.write("given/tree/approvals/mine.json", "mine")
    os.symlink(world.at("repo"), world.at("link"))
    inside, holds = "it is inside the checkout: ", "the work directory is cleared, and it holds "
    for work, text in (("repo", holds), ("repo/core", inside), ("repo/none/deeper", inside), ("link", holds), ("link/core", inside), ("link/../repo", holds),
                       (".", holds), ("given", holds + world.at("given/product.toml"))):
        expect(world.measure("--work", world.at(work), "--head", "HEAD", work=False), 2, text)
    for option in ("--approvals", "--allowed-signers"):
        expect(world.measure("--work", world.at("given/tree"), option, world.at("given/tree/approvals"), work=False), 2, holds + world.at("given/tree/approvals"))
    for name in ("repo/src/mine.c", "given/src/mine.c", "given/tree/approvals/mine.json"):
        assert os.path.isfile(world.at(name)), name + " is gone"
    expect(world.measure("--work", world.at("repository"), "--head", "HEAD", work=False), 0, "PASS")


def lying_git(make):
    """The git of the caller says that nothing changed."""
    world = make("")
    world.write("path/git", "#!/bin/sh\ncase \"$*\" in *status*) ;; *) exec /usr/bin/git \"$@\" ;; esac\n")
    os.chmod(world.at("path/git"), 0o755)
    world.write("repo/core/core.c", "int changed;\n")
    expect(world.measure(environment={"PATH": world.at("path") + ":" + os.environ["PATH"]}), 2, "has uncommitted changes to tracked files")


def moved_gate(make):
    expect(make("").measure(environment={"RIGOR_GATE_COMMIT": "0" * 40}), 2, "this program is built from " + "0" * 40)


def no_verdict(make):
    """A lane leaves nothing that looks like a verdict, and nothing that a grade in the same directory takes."""
    world = make("", "mutants-run-survived")
    expect(world.measure(), 1)
    files = {os.path.relpath(os.path.join(place, name), world.at("work")) for place, _, names in os.walk(world.at("work")) for name in names}
    assert os.listdir(world.at("work/results")) == [] and not [name for name in files if "verdict" in os.path.basename(name)], sorted(files)
    code, said = world.grade()
    assert (code, world.overall()) == (0, "PASS"), said
    with open(world.at("verdict.json"), "rb") as file:
        after = file.read()
    shutil.rmtree(world.at("work"))
    world.grade()
    with open(world.at("verdict.json"), "rb") as file:
        assert stable(file.read()) == stable(after), "the grade after a lane has another verdict"
    assert not os.path.exists(world.at("work/mutants-reports")), "the grade kept the reports of the lane"


def stable(verdict):
    core = json.loads(verdict)["core"]
    return json.dumps(core, sort_keys=True)


def broken_approvals(make):
    expect(make("").measure("--approvals", "/nonexistent"), 2, "approvals path is not a directory")


def twisted_file(name, text, code, *texts):
    def case(make):
        world = make("")
        world.write(name, text)
        expect(world.measure(), code, *texts)
    return case


CASES = {
    "nothing wrong": twisted("", 0, "killed-assert  //core:core  core/core.c:", " mutants, ",
                             "mutant actions: 0 executed, 1 from the cache; modules built 1 of 1", "verdict of //core:core: PASS"),
    "a module that does not build": twisted("not-built", 1, "not built: core.c:1: no", "'mutants-build-failed'", "modules built 0 of 1"),
    "a module of which Buck2 says nothing": twisted("no-module", 2, "Buck2 says nothing of //core:core"),
    "a report outside the outputs": twisted("elsewhere", 2, "not in an output of Buck2"),
    "a report above the outputs": twisted("above", 2, "not in an output of Buck2"),
    "a product that does not load": twisted("broken", 2, "the product does not load: product//core: no rule"),
    "no word on what does not load": twisted("no-broken", 2, "Buck2 does not say what of the product does not load"),
    "no layout": twisted("no-layout", 2, "Buck2 answered without a layout"),
    "an odd layout": twisted("odd-layout", 2, "Buck2 answered without a layout"),
    "an answer to another plan": twisted("stale-plan-lane", 2, "read another plan"),
    "a cut event log": twisted("cut-log", 2, "cut short"),
    "the farm fails": twisted("farm-failed", 2, "lost the farm"),
    "a toolchain tree that differs": twisted("differs:jdk_verified", 2, "re-check failed after the toolchain gate", uncached=True),
    "a verified toolchain": twisted("", 0, "PASS", uncached=True),
    "a product file changed": twisted("product-changed", 2, "wrote into the product's directory"),
    "a process that stays": twisted("daemon-stays", 2, "still running in"),
    "a module the policy does not list": twisted_file("given/policy.toml", PRODUCT["policy.toml"], 2, "known: none"),
    "a survivor": survivor,
    "an unknown module": unknown_module,
    "uncommitted changes": uncommitted,
    "the work directory when none is given": default_work,
    "reports of an earlier run": earlier_reports,
    "repeated once": repeated_once,
    "approvals that cannot be read": broken_approvals,
    "the labels of the modules": labels,
    "tests that are set apart": apart,
    "a survivor that costs more": perf("mutants-perf-killed", 0, "verdict of //core:core: PASS"),
    "a survivor that costs the same": perf("mutants-perf-alive", 1, "'survived-mutant'", ": FAIL"),
    "a survivor without measured costs": perf("mutants-run-survived", 1, "'perf-build-failed'", ": FAIL"),
    "two modules": two_modules,
    "a mutant that the owner approved": approved,
    "an output that cannot be written": full_output,
    "a link in the product": link_in_the_product,
    "a work directory that holds what is not the lane's": dangerous_work,
    "a git of the caller": lying_git,
    "a gate with another commit": moved_gate,
    "a grade after a lane": no_verdict,
}
CASES.update({"%s in the command %s" % (number.name, stage): interrupted(stage, number) for number in SIGNALS for stage in ("lane_layout", "lane_mutants")})


def run_one(name, rigor):
    with tempfile.TemporaryDirectory(prefix="lane-") as root:
        try:
            CASES[name](lambda *given: Lane(root, rigor, *given))
            return None
        except (AssertionError, OSError, subprocess.SubprocessError) as error:
            return "%s: %s" % (type(error).__name__, error)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["run"])
    parser.add_argument("--rigor", required=True)
    args = parser.parse_args()
    failed = {name: why for name in CASES if (why := run_one(name, os.path.abspath(args.rigor)))}
    for name, why in failed.items():
        print("%s: %s" % (name, why))
    print("lane faults: %d cases, %d failed" % (len(CASES), len(failed)))
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
