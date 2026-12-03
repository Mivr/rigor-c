"""What else can go wrong around a grade than in Buck2's answers (tests/grade_faults.py): signals, a grade that was killed, two grades in one work
directory, files beside product.toml that the driver cannot read, and odd callers. None may end as a wrong PASS or leave a process behind.

  grade_runs.py run --rigor RIGOR"""
import argparse
import os
import resource
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from differential_oracle import ONE, toml_of   # noqa: E402
from grade_faults import FAIL, PASS, PRODUCT, STOP, World, expect   # noqa: E402

NAMES = ["product.toml", "policy.toml", "ram-budget.toml", "expected-tests.json", "expected-tests.previous.json", "architecture.toml", "decoupling.toml",
         "decoupling-baseline.toml", "fuzz-regressions.json", "sim.toml", "sim-regressions.json", "sim-salt.public", "oracle-policy.toml",
         "oracle-normalise.toml", "oracle-excluded.toml"]
SIGNALS = [signal.SIGHUP, signal.SIGINT, signal.SIGQUIT, signal.SIGTERM]
COST = '\n[module."//core:core"]\nimpl = ["core/*.c"]\nallow = []\nexports = []\n[module."//core:core".perf.add]\nclass = "none"\n'
ORACLE = {
    "given/oracle/oracle.toml": toml_of({"one": ONE}).replace('"canary"', '"fake"'),
    "given/oracle/files/one.trace": ONE.decode(),
    "given/oracle-policy.toml": "odd = 1\n",
}
# {gate: (the files that its planner in the driver cannot read, the twist)}
UNREAD = {
    "decoupling": ({"given/decoupling.toml": "x = 1\n"}, ""),
    "sim": ({"given/policy.toml": PRODUCT["policy.toml"] + '\n[sim]\nrequired = "yes"\n'}, ""),
    "oracle": (ORACLE, ""),
    "perf": ({"given/policy.toml": PRODUCT["policy.toml"] + COST}, ""),
    "mutants": ({}, "short-layout"),
}


def left(world):
    """The processes whose directory is in the world, also in one that was removed."""
    found = []
    for name in filter(str.isdigit, os.listdir("/proc")):
        try:
            place = os.readlink("/proc/%s/cwd" % name)
        except OSError:
            continue
        found += [name] if place.startswith(world.root + "/") else []
    return found


def start(world, *options, **more):
    return subprocess.Popen(world.command(*options), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, errors="replace",
                            start_new_session=True, **more)


def await_stage(world):
    until = time.monotonic() + 60
    while not os.path.exists(world.at("waits")):
        assert time.monotonic() < until, "the stand-in for Buck2 was never asked"
        time.sleep(0.02)


def end(process):
    output = process.communicate(timeout=100)[0]
    return process.returncode, output


def interrupted(stage, number, *options):
    def case(make):
        world = make("daemon wait-" + stage)
        process = start(world, *options, preexec_fn=lambda: signal.signal(number, signal.SIG_DFL))   # a shell ignores some for what it starts with `&`
        await_stage(world)
        os.kill(process.pid, number)
        expect(world, end(process), *STOP, "Interrupted")
        assert not left(world), "a process is left: %s" % left(world)
    return case


def ignored(make):
    """nohup: who ignores a signal wants the grade to go on."""
    world = make("wait-first")
    process = start(world, preexec_fn=lambda: signal.signal(signal.SIGHUP, signal.SIG_IGN))
    await_stage(world)
    os.kill(process.pid, signal.SIGHUP)
    time.sleep(0.5)
    os.unlink(world.at("waits"))
    expect(world, end(process), *PASS)


def killed(make):
    world = make("daemon wait-first")
    process = start(world)
    await_stage(world)
    os.killpg(process.pid, signal.SIGKILL)
    process.communicate()
    daemon = left(world)
    assert daemon, "no daemon is left, so this tests nothing"
    world.write("gate/tools/TWIST", "daemon")
    world.commit("gate")
    expect(world, world.grade(), *PASS)
    assert not left(world), "the daemon of the killed grade is left"


def two_at_once(make):
    world = make("wait-first")
    process = start(world)
    await_stage(world)
    second = end(start(world))
    assert second[0] == 2 and "another grade uses the work directory" in second[1], second
    os.unlink(world.at("waits"))
    expect(world, end(process), *PASS)


def not_copied(kind):
    def case(make):
        for name in NAMES:
            world = make("")
            path = world.at("given/" + name)
            if os.path.exists(path):
                os.unlink(path)
            if kind == "link":
                world.write("given/real", PRODUCT.get(name, ""))
                os.symlink("real", path)
            elif kind == "directory":
                os.mkdir(path)
            else:
                world.write("given/" + name, PRODUCT.get(name, "00\n"))
                os.chmod(path, 0)
            if kind != "unreadable" or os.geteuid() != 0:
                expect(world, world.grade(), 2, None, "must be a readable regular file")
    return case


def archive_beside(make):
    """Files beside product.toml named like an archive or the plan stay out of the inputs."""
    world = make("")
    names = ["witness.tar", "oracle.tar", "perf.tar", "product.tar", "gitfacts.tar", "plan.bzl"]
    world.write_tree("given", {name: "x" for name in names})
    expect(world, world.grade(), *PASS)
    for path in [world.at("work/tree/grade/inputs/" + name) for name in names]:
        assert not os.path.exists(path) or os.path.getsize(path) > 1, path


def all_copied(make):
    """Every file beside product.toml reaches the judges with its bytes. The salt is for the driver alone."""
    world = make("")
    given = {name: PRODUCT.get(name, "# %s\n" % name) for name in NAMES}
    given["sim-salt.public"] = "0a0b\n"
    world.write_tree("given", given)
    world.grade()
    for name, text in given.items():
        path = world.at("work/tree/grade/inputs/" + name)
        assert os.path.exists(path) == (name != "sim-salt.public"), name
        if os.path.exists(path):
            with open(path, encoding="utf-8") as file:
                assert file.read() == text, name


def unread(gate, files, twist):
    """The judge reads the same file and fails. When it passes, the driver read something else and planned too little."""
    def grade(world):
        world.write_tree(".", files)
        return world.grade(*(["--oracle", world.at("given/oracle")] if gate == "oracle" else []))

    def case(make):
        world = make(twist)
        expect(world, grade(world), *STOP, gate + " passes over what the driver could not read")
        assert "\n%-14s FAIL\n" % gate in grade(make("fails:%s %s" % (gate, twist)))[1], "the judge that fails too does not count"
    return case


def limited(limit, values):
    """Every step ends as it should or as PASS of a whole grade, and some step reaches each end: otherwise the values test nothing."""
    def case(make):
        ends = set()
        for value in values:
            world = make("")
            code, output = end(start(world, preexec_fn=lambda: resource.setrlimit(limit, (value, value))))
            assert (code, world.overall()) in (PASS, STOP, (2, None), (127, None)), "%d: %s" % (value, (code, world.overall(), output[-600:]))
            assert not left(world), "a process is left"
            ends.add(code)
        assert ends >= {0, 2}, "the limits %s end in %s only" % (values, ends)
    return case


def closed(make):
    """The next file that is opened gets the number of a descriptor that the caller closed, and what is printed must not go there."""
    for numbers in ((0,), (1,), (2,), (0, 1), (1, 2), (0, 1, 2)):
        world = make("")
        expect(world, start_and_end(world, lambda: [os.close(number) for number in numbers]), *PASS)
        for directory, _, names in os.walk(world.at("work")):
            for name in names:
                with open(os.path.join(directory, name), "rb") as file:
                    assert b"verdict: PASS" not in file.read(), name


def start_and_end(world, before):
    return end(start(world, preexec_fn=before))


def odd_callers(make):
    for before in (lambda: signal.signal(signal.SIGCHLD, signal.SIG_IGN), lambda: signal.signal(signal.SIGPIPE, signal.SIG_IGN),
                   lambda: signal.pthread_sigmask(signal.SIG_BLOCK, range(1, 32)), lambda: os.umask(0), lambda: os.umask(0o077)):
        for twist, wanted in (("", PASS), ("fails:symbols", FAIL), ("exit-later:3", STOP)):
            world = make(twist)
            expect(world, start_and_end(world, before), *wanted)


def links_in_the_work_directory(make):
    """What an earlier grade or anyone else left there is removed, and nothing behind a link is touched."""
    for name in ("src", "tree", "tree-witness", "results", "inputs", "judges", "commands", "home", "tmp", "approvals.resolved.json"):
        world = make("")
        world.write("outside/kept", "kept")
        os.mkdir(world.at("work"))
        os.symlink(world.at("outside"), world.at("work/" + name))
        expect(world, world.grade(), *PASS)
        assert os.listdir(world.at("outside")) == ["kept"], "%s: the grade wrote or removed behind a link" % name


def witness_of(labels, files, product="fake"):
    module = '\n[module."%s"]\norigin = "t"\nwritten_against = "' + "0" * 40 + '"\n'
    return {"given/witness/witness.toml": 'product = "%s"\n' % product + "".join(module % label for label in labels),
            **{"given/witness/files/" + name: "int x;\n" for name in files}}


def oracle_without_a_replayer(make):
    world = make("")
    world.write_tree(".", {name: text for name, text in ORACLE.items() if "policy" not in name})
    expect(world, world.grade("--oracle", world.at("given/oracle")), *STOP, "an oracle bundle needs `replayer` in oracle-policy.toml")


def odd_witnesses(make):
    """What the witness may replace is said by the policy: each of its files belongs to one module, which the bundle lists."""
    policy = PRODUCT["policy.toml"] + "".join('\n[module."%s"]\nimpl = ["%s"]\nallow = []\nexports = []\n' % given for given in (
        ("//core:core", "core/*.c"), ("//core:more", "core/more.c"), ("//util:util", "util/*.c")))
    core, more, util = "//core:core", "//core:more", "//util:util"
    for labels, files, product, text in (([core], ["core/core.c"], "other", "witness bundle is for product 'other', not 'fake'"),
                                         ([core, "//core:gone"], ["core/core.c"], "fake", "lists modules without impl paths: //core:gone"),
                                         ([core, util], ["core/core.c"], "fake", "lists modules with no files: //util:util"),
                                         ([core], ["core/core.c", "core/core.h"], "fake", "core/core.h matches the impl paths of 0 modules"),
                                         ([core, more], ["core/more.c"], "fake", "core/more.c matches the impl paths of 2 modules"),
                                         ([core], ["core/more.c"], "fake", "core/more.c matches the impl paths of 1 modules")):
        world = make("")
        world.write_tree(".", {"given/policy.toml": policy, **witness_of(labels, files, product)})
        expect(world, world.grade("--witness", world.at("given/witness")), *STOP, text)
        assert world.tries("first") == 0, "Buck2 was asked before the witness was checked"


def perf_of_a_strange_module(make):
    """The perf bundle measures modules that the policy lists."""
    world = make("")
    world.write_tree("given/perf", {"g.c": "int g;\n", "perf.toml": 'version = 1\nproduct = "fake"\n[[target]]\nid = "t"\nmodule = "//core:core"\nsrcs = ["g.c"]\n'
                                                                   'sizes = [100, 400]\nseed = 1\nclass = "linear"\n'})
    expect(world, world.grade("--perf", world.at("given/perf")), 2, None, "//core:core")
    world.write("given/policy.toml", PRODUCT["policy.toml"] + '\n[module."//core:core"]\nimpl = ["core/*.c"]\nallow = []\nexports = []\n')
    expect(world, world.grade("--perf", world.at("given/perf")), *PASS)


def witness_that_is_not_copied(make):
    """The layout of the product says what is graded, also for the files of the witness."""
    world = make("with-module")
    world.write_tree(".", {"given/TASK.toml": PRODUCT["TASK.toml"] + 'role = "audit"\n',
                           "given/product.toml": PRODUCT["product.toml"].replace("exclude = []", 'exclude = ["core/hidden.c"]'),
                           "given/policy.toml": PRODUCT["policy.toml"] + '\n[module."//core:core"]\nimpl = ["core/*.c"]\nallow = []\nexports = []\n',
                           **witness_of(["//core:core"], ["core/core.c", "core/hidden.c"])})
    expect(world, world.grade("--witness", world.at("given/witness")), *STOP, "a witness file the layout does not copy: core/hidden.c")


def without_contract(make):
    """The checks of `contract` are those of that gate: `--only` can leave them out, as under Python."""
    author = PRODUCT["TASK.toml"] + 'role = "test-author"\n'
    world = make("")
    world.write("given/TASK.toml", author)
    expect(world, world.grade("--only", "symbols"), *PASS)
    expect(world, world.grade("--only", "contract"), *STOP, "needs expected-tests.previous.json")


CASES = {"%s in the command %s" % (number.name, stage): interrupted(stage, number) for number in SIGNALS for stage in ("first", "later")}
CASES.update({"SIGTERM in the %s of the toolchain" % step: interrupted(step, signal.SIGTERM, "--uncached") for step in ("fetch", "verify")})
CASES.update({"a signal that the caller ignores": ignored, "a grade after one that was killed": killed, "two grades in one work directory": two_at_once,
              "--only without contract": without_contract, "descriptors that the caller closed": closed, "odd callers": odd_callers,
              "links in the work directory": links_in_the_work_directory, "few descriptors": limited(resource.RLIMIT_NOFILE, [*range(3, 20), 32]),
              "small files": limited(resource.RLIMIT_FSIZE, [0, 1, 100, 700, 2000, 4000, 8000, 16000, 64000, 300000, 100000000])})
CASES.update({"beside product.toml, every file": all_copied, "beside product.toml, an archive": archive_beside, "odd witnesses": odd_witnesses,
              "a witness that the layout leaves out": witness_that_is_not_copied,
              "a perf bundle for a strange module": perf_of_a_strange_module, "an oracle without a replayer": oracle_without_a_replayer})
CASES.update({"beside product.toml, %s" % kind: not_copied(kind) for kind in ("link", "directory", "unreadable")})
CASES.update({"what the planner of %s cannot read" % gate: unread(gate, *given) for gate, given in UNREAD.items()})


def run_one(name, case, rigor):
    with tempfile.TemporaryDirectory(prefix="grade-") as root:
        worlds = []

        def make(twist):
            worlds.append(None)
            directory = os.path.join(root, str(len(worlds)))
            os.mkdir(directory)
            return World(directory, rigor, twist)
        try:
            case(make)
            return name, None
        except (AssertionError, OSError, subprocess.SubprocessError, ValueError, KeyError) as error:
            return name, "%s: %s" % (type(error).__name__, error)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["run"])
    parser.add_argument("--rigor", required=True)
    parser.add_argument("--only", default="")
    args = parser.parse_args()
    rigor = os.path.abspath(args.rigor)
    cases = {name: case for name, case in CASES.items() if args.only in name}
    with ThreadPoolExecutor(4) as pool:
        failed = [(name, why) for name, why in pool.map(lambda item: run_one(*item, rigor), cases.items()) if why]
    for name, why in failed:
        print("%s: %s" % (name, why))
    print("grade runs: %d cases, %d failed" % (len(cases), len(failed)))
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
