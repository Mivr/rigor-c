"""Fault tests of `rigor grade`: whatever is missing, stale or forged between the driver and Buck2 must never end as PASS (docs/driver.md).
They need no farm: the gate of each case is a small repository whose tools/buck2 is tests/grade/fake_buck2.py, which plays the fault.

  grade_faults.py run --rigor RIGOR"""
import argparse
import filecmp
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zlib
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ORDER = ["clone", "contract", "suppressions", "assemble", "toolchain", "buckfiles", "semantic-suppressions", "symbols", "layering", "decoupling", "build",
         "structure", "mode-divergence", "applicability", "tests-release", "tests-san", "tests-msan", "tests-tsan", "tests-stub", "fuzz", "sim", "oracle",
         "perf", "mutants", "witness-tests", "mutants-witness"]
GATE = {
    ".buckconfig": "[rbe]\n  worker_image_digest = sha256:%s\n[buck2_re_client]\n  engine_address = grpc://none\n[http]\n  read_timeout_ms = 1\n" % ("a" * 64),
    ".buckroot": "",
    "gate/order.txt": "".join(gate + "\n" for gate in ORDER),
    "gate/allowed_signers": "",
    "gate/human_signers": "",
    "toolchains/BUCK": "".join('fetched_tree(\n    name = "%s",\n    urls = ["x"],\n    sha256 = "%s",\n)\n' % (name, digit * 64)
                               for name, digit in (("llvm", "1"), ("sysroot", "2"))),
    "tools/buck2.version": "3" * 64 + "\n",
    "tools/buck2": '#!/usr/bin/env bash\nexec python3 -I "$(dirname "$0")/fake_buck2.py" "$@"\n',
    "third_party/ALLOWED_LABELS": "",
    "third_party/ALLOWED_TEST_LABELS": "",
    "third_party/RESERVED_PREFIXES": "",
}
GATE.update({"toolchains/%s.manifest" % name: name + "\n" for name in ("llvm", "sysroot", "ndk", "android_build_tools", "android_platform", "jdk")})
PRODUCT = {
    "product.toml": 'name = "fake"\n\n[layout]\ninclude = ["core/**"]\nexclude = []\n',
    "policy.toml": '[global]\ndeny = []\ntrusted = []\n',
    "expected-tests.json": '{"ids": ["core/add"]}',
    "TASK.toml": 'id = "task"\nallowed = ["core/**"]\n',
}
with open(os.path.join(HERE, "..", "gate", "files", "native", "tools.bzl"), encoding="utf-8") as rules:
    PROGRAMS = ["rigor", *re.findall(r'^    "([^"]+)": "//native/', rules.read(), re.MULTILINE)]
IDENTITY = ["-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false", "-c", "init.defaultBranch=main"]
PASS, FAIL, STOP = (0, "PASS"), (1, "FAIL"), (2, "FAIL")
LATE = (2, None)   # found at the end: there is no verdict yet, and none is written
CASES = {
    "nothing wrong": ("", PASS, ""),
    "a program failed": ("program-failed", PASS, ""),
    "nothing of the caller's environment": ("sealed", PASS, ""),
    "a judge fails": ("fails:symbols", FAIL, ""),
    "a judge that may be absent did not run": ("not-judged:symbols", FAIL, "symbols        NOT_RUN"),
    "a judge of the first command did not run": ("not-judged:build", STOP, "Buck2 did not judge build"),
    "a judge of the second command did not run": ("not-judged:mutants", FAIL, "mutants        NOT_RUN"),
    "the witness judge did not run": ("not-judged:witness-tests", STOP, "Buck2 did not judge witness-tests"),
    "a judge stopped": ("internal:symbols", STOP, "InternalError: grading stopped by an internal error: no"),
    "the exit code says FAIL, the result PASS": ("wrong-code:symbols", STOP, "disagrees with itself"),
    "the exit code says that the judge stopped, the result PASS": ("stop-code:symbols", STOP, "disagrees with itself"),
    "an unknown exit code": ("odd-code:symbols", STOP, "disagrees with itself"),
    "a result of another gate": ("wrong-gate:symbols", STOP, "disagrees with itself"),
    "a status that is not that of the findings": ("wrong-status:symbols", STOP, "disagrees with itself"),
    "a PASS with an error among its findings": ("hidden-error:symbols", STOP, "disagrees with itself"),
    "a result with an unknown member": ("extra-member:symbols", STOP, "has not the members of a result"),
    "a result that is not JSON": ("broken-result:symbols", STOP, ""),
    "a judgement without an exit code": ("no-exit:symbols", STOP, "No such file"),
    "a judgement without files": ("no-result-file:symbols", STOP, "No such file"),
    "a judgement with an exit code and no result": ("only-exit:symbols", STOP, "has no result"),
    "a judgement outside the outputs": ("elsewhere:symbols", STOP, "is not in an output of Buck2"),
    "a judgement in the product": ("in-product:symbols", STOP, "is not in an output of Buck2"),
    "metadata of the judge and of the driver": ("met-metadata:structure", STOP, "both have the metadata exit_code"),
    "metadata that is not an object": ("odd-driver", STOP, "odd metadata for structure"),
    "the first command fails": ("exit-first:3", STOP, "`first` ended with exit 3: the farm is away"),
    "the second command fails": ("exit-later:3", STOP, "`later` ended with exit 3: the farm is away"),
    "an answer to another plan": ("stale-plan", STOP, "read another plan"),
    "an answer that is not an object": ("odd-answer", STOP, "did not answer with a JSON object"),
    "a layout that is not one": ("odd-layout", STOP, "odd layout"),
    "a target does not load": ("broken-target", STOP, "buck2 uquery failed: a select in deps"),
    "a target does not load, and the layout gates need no build": ("broken-target fails:buckfiles", FAIL, "mutants        NOT_RUN"),
    "a package does not load, and everything else passes": ("broken-package", FAIL, "mutants        NOT_RUN"),
    "no layout of a product that loads": ("no-layout", STOP, "buck2 uquery failed: no layout"),
    "an answer that does not say what is broken": ("no-broken", STOP, "what of the product does not load"),
    "no event log": ("no-log", STOP, "No such file"),
    "no event log of the second try": ("log-of-first-try", STOP, "No such file"),
    "a cut event log": ("cut-log", STOP, "cut short"),
    "an event log without its end": ("no-result", STOP, "it is not whole"),
    "an event log that goes on after its end": ("after-result", STOP, "something after the result"),
    "an event log without its start": ("no-header", STOP, "no header"),
    "an event log of another command": ("other-command", STOP, "the command did not end well"),
    "a command with errors": ("errors", STOP, "the command did not end well"),
    "an unknown span": ("unknown-span", STOP, "the end of a span of an unknown kind"),
    "an unknown event": ("unknown-event", STOP, "an event of an unknown kind"),
    "an unknown entry": ("unknown-entry", STOP, "an entry of an unknown kind"),
    "a span without an end": ("open-span", STOP, "it is not whole"),
    "an end without a span": ("end-without-start", STOP, "more spans end than start"),
    "the farm fails": ("farm-failed", STOP, "lost the farm"),
    "an action failed and ran no command": ("no-command", STOP, "lost the farm"),
    "an action that ended well and left an output out": ("no-output", STOP, "lost the farm"),
    "an output that cannot be fetched": ("not-fetched", STOP, "lost the farm: cannot fetch buck-out/x"),
    "an input archive changed after the driver wrote it": ("archive-changed", STOP, "the plan's archives are not the files"),
    "a product file changed": ("product-changed", LATE, "wrote into the product's directory"),
    "a product file written again with its bytes": ("product-rewritten", LATE, "wrote into the product's directory"),
    "a file added to the product": ("product-grew", LATE, "wrote into the product's directory"),
    "a directory added to the product": ("product-directory", LATE, "wrote into the product's directory"),
    "a directory of the product is a link now": ("product-moved", LATE, "wrote into the product's directory"),
    "a product file removed": ("product-shrank", LATE, "wrote into the product's directory"),
    "a process that stays": ("daemon-stays", LATE, "still running in"),
}


WITNESS = {
    "witness.toml": 'product = "fake"\n\n[module."//core:core"]\norigin = "t"\nwritten_against = "%s"\n' % ("0" * 40),
    "files/core/core.c": "int core = 2;\n",
}
AGENT, HUMAN = "c-rigor-gate", "c-rigor-gate-human"


class World:
    """One gate, one product repository and one work directory."""

    def __init__(self, root, rigor, twist=""):
        self.root, self.twist = root, twist
        self.write_tree("gate", GATE)
        shutil.copy(os.path.join(HERE, "grade", "fake_buck2.py"), self.at("gate/tools/fake_buck2.py"))
        self.write("gate/tools/TWIST", twist)
        self.base = self.head = self.commit("gate")
        self.program = "gate/gate/programs/rigor"
        os.mkdir(self.at("gate/gate/programs"))
        for name in PROGRAMS:
            self.write("gate/gate/programs/" + name, "the program " + name)
        shutil.copy(rigor, self.at("gate/gate/programs/rigor"))
        self.write_tree("given", PRODUCT)
        self.write("repo/core/core.c", "int core;\n")
        self.base = self.commit("repo")
        self.write("repo/core/core.c", "int core = 1;\n")
        self.head = self.commit("repo")

    def at(self, name):
        return os.path.join(self.root, name)

    def write(self, name, text):
        os.makedirs(os.path.dirname(self.at(name)), exist_ok=True)
        with open(self.at(name), "w", encoding="utf-8") as file:
            file.write(text)

    def write_tree(self, directory, files):
        for name, text in files.items():
            self.write(directory + "/" + name, text)

    def git(self, name, *words):
        return subprocess.run(["git", "-C", self.at(name), *IDENTITY, *words], check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, name):
        if not os.path.isdir(self.at(name + "/.git")):
            self.git(name, "init", "-q")
        self.git(name, "add", "-A")
        self.git(name, "commit", "-q", "-m", "x")
        return self.git(name, "rev-parse", "HEAD")

    def command(self, *more, head=None):
        return [self.at(self.program), "grade", "--product-repo", self.at("repo"), "--base", self.base, "--head", head or self.head,
                   "--task", self.at("given/TASK.toml"), "--product", self.at("given/product.toml"), "--work", self.at("work"),
                   "--out", self.at("verdict.json"), *more]

    def grade(self, *more, head=None, **environment):
        done = subprocess.run(self.command(*more, head=head), capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL,
                              env={**os.environ, **environment})
        return done.returncode, done.stdout + done.stderr

    def overall(self):
        if not os.path.isfile(self.at("verdict.json")):
            return None
        with open(self.at("verdict.json"), encoding="utf-8") as file:
            return json.load(file)["core"]["overall"]

    def tries(self, stage):
        counter = self.at("work/tree/tries-" + stage)
        return os.path.getsize(counter) if os.path.exists(counter) else 0

    def key(self):
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "t", "-f", self.at("key")], check=True)
        return self.at("key")


def add_key(world, name, signers, options=""):
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "t", "-f", world.at(name)], check=True)
    with open(world.at(name + ".pub"), encoding="utf-8") as file:
        world.write("gate/gate/" + signers, "%s %s%s" % (name, options, file.read()))


def add_signers(world):
    """A key for the agents and one for the owner, which the gate knows."""
    add_key(world, "agent", "allowed_signers")
    add_key(world, "owner", "human_signers", 'namespaces="%s" ' % HUMAN)
    world.commit("gate")
    os.mkdir(world.at("approvals"))


def sign(world, kind, scope):
    """An approval with both signatures, in the directory `approvals`."""
    text = json.dumps({"kind": kind, "reason": "t", "repo_sha": world.head, "scope": scope}, sort_keys=True, separators=(",", ":")) + "\n"
    path = world.at("approvals/%s.json" % hashlib.sha256(text.encode()).hexdigest())
    world.write(path, text)
    for key, space, suffix in (("agent", AGENT, ".sig"), ("owner", HUMAN, ".human.sig")):
        done = subprocess.run(["ssh-keygen", "-Y", "sign", "-f", world.at(key), "-n", space], input=text, text=True, check=True, capture_output=True)
        world.write(path + suffix, done.stdout)


def expect(world, outcome, code, overall, text=""):
    got = outcome[0], world.overall()
    assert got == (code, overall), "want %s, got %s: %s" % ((code, overall), got, outcome[1][-600:])
    assert text in outcome[1], "%r is not in the output: %s" % (text, outcome[1][-600:])


def twisted(twist, wanted, text):
    def case(make):
        world = make(twist)
        expect(world, world.grade(), *wanted, text)
    return case


def retried_once(make):
    world = make("farm-failed-once not-judged:none")
    expect(world, world.grade(), *STOP, "`first` lost the farm")
    assert world.tries("first") == 1, "the first command is never repeated"


def later_is_repeated(make):
    world = make("exit-later:2")
    expect(world, world.grade(), *STOP, "`later` ended with exit 2")
    assert world.tries("later") == 2, "the second command is repeated once"


def product_failures_are_not_repeated(make):
    world = make("exit-later:1")
    expect(world, world.grade(), *STOP, "`later` ended with exit 1")
    assert world.tries("later") == 1


def earlier_verdict(make):
    world = make("")
    world.write("verdict.json", "old")
    world.write("verdict.json.sig", "old")
    expect(world, world.grade(head="f" * 40), *STOP, "")
    assert not os.path.exists(world.at("verdict.json.sig")), "the signature of an earlier verdict stayed"


def earlier_verdict_without_a_grade(make):
    world = make("")
    world.write("verdict.json", "old")
    os.unlink(world.at("given/TASK.toml"))
    expect(world, world.grade(), *STOP, "TASK.toml")


def earlier_work(make):
    world = make("")
    expect(world, world.grade(), *PASS)
    world.write("gate/tools/TWIST", "not-judged:symbols")
    world.commit("gate")
    expect(world, world.grade(), *FAIL, "symbols        NOT_RUN")


def dirty_gate(make):
    world = make("")
    world.write("gate/tools/TWIST", "program-failed")
    expect(world, world.grade("--sign-key", world.key()), 2, None, "uncommitted changes")
    expect(world, world.grade("--sign-key", world.at("key"), "--allow-dirty-gate"), *PASS, "left unsigned")
    assert not os.path.exists(world.at("verdict.json.sig")), "a dirty gate signed"


def filtered(world):
    """Git compares what a filter makes of a file, and here it makes the committed text of each."""
    world.git("gate", "config", "filter.same.clean", "git cat-file blob HEAD:%f")
    world.write("gate/.git/info/attributes", "gate/* filter=same\n")
    os.utime(world.at("gate/gate/order.txt"), (1, 1))


def elsewhere(world):
    shutil.copytree(world.at("gate"), world.at("clean"), ignore=shutil.ignore_patterns(".git"))
    world.git("clean", "--git-dir", world.at("gate/.git"), "checkout", "-q", "--", "gate")
    world.git("gate", "config", "core.worktree", world.at("clean"))


def index_flag(flag):
    return lambda world: world.git("gate", "update-index", flag, "gate/order.txt", "gate/allowed_signers", "gate/human_signers")


def own_git(world):
    """It says that nothing changed, and shows the changed file for the one of the commit."""
    world.write("path/git", "#!/bin/sh\ncase \"$*\" in *status*) ;; *cat-file*) exec cat \"%s/${*##*:}\" ;; *) exec /usr/bin/git \"$@\" ;; esac\n" % world.at("gate"))
    os.chmod(world.at("path/git"), 0o755)


HIDING = {"assume unchanged": index_flag("--assume-unchanged"), "skip worktree": index_flag("--skip-worktree"), "a filter": filtered,
          "another worktree": elsewhere, "a git of the caller": own_git}


def hidden_changes(make):
    """The driver reads the order of the gates and the signers from files of the gate, so these must be those of the commit, whatever git says."""
    for way, hide in HIDING.items():
        for name, text in (("order.txt", GATE["gate/order.txt"].replace("symbols\n", "", 1)), ("allowed_signers", "b\n"), ("human_signers", "b\n")):
            if way == "a filter" and name == "order.txt":
                continue   # git compares the sizes first
            world = make("fails:symbols")
            world.write_tree("gate/gate", {"allowed_signers": "a\n", "human_signers": "a\n"})
            world.commit("gate")
            world.write("gate/gate/" + name, text)
            hide(world)
            path = {"PATH": "%s:%s" % (world.at("path"), os.environ["PATH"])}
            assert way == "a git of the caller" or not world.git("gate", "status", "--porcelain", "--untracked-files=no"), "git shows %s, so this tests nothing" % way
            code, said = world.grade("--sign-key", world.key(), **path)
            assert (code, world.overall()) == (2, None) and re.search("uncommitted changes|a change that git does not show: gate/" + name, said), (way, said)
            world.grade("--sign-key", world.at("key"), "--allow-dirty-gate", **path)
            assert not os.path.exists(world.at("verdict.json.sig")), "a dirty gate signed"


def moved_gate(make):
    """gate/rigor says from which commit it built the program. A gate that has another one by now would get a verdict it did not give."""
    world = make("")
    expect(world, world.grade(RIGOR_GATE_COMMIT=world.git("gate", "rev-parse", "HEAD")), *PASS)
    expect(world, world.grade(RIGOR_GATE_COMMIT="0" * 40), 2, None, "this program is built from " + "0" * 40)


def signed(make):
    world = make("")
    expect(world, world.grade("--sign-key", world.key()), *PASS)
    assert os.path.isfile(world.at("verdict.json.sig")), "no signature"


def not_signed(make):
    world = make("product-changed")
    expect(world, world.grade("--sign-key", world.key()), *LATE)
    assert not os.path.exists(world.at("verdict.json.sig")), "a grade that stopped signed"


def no_key(make):
    world = make("")
    expect(world, world.grade("--sign-key", world.at("none")), 2, None, "")


def only_some(make):
    world = make("not-judged:mutants")
    expect(world, world.grade("--only", "symbols"), *PASS)
    with open(world.at("verdict.json"), encoding="utf-8") as file:
        gates = [gate["id"] for gate in json.load(file)["core"]["gates"]]
    assert gates == ["clone", "assemble", "toolchain", "buckfiles", "symbols"], gates
    expect(world, world.grade("--only", "symbols", "--sign-key", world.key()), 2, None, "never signed")
    expect(world, world.grade("--only", "symbol"), 2, None, "want distinct known gate ids")
    expect(world, world.grade("--only", "symbols,symbols"), 2, None, "want distinct known gate ids")


def unknown_gate(make):
    world = make("")
    world.write("gate/gate/order.txt", "clone\nnothing\n")
    world.commit("gate")
    expect(world, world.grade(), *STOP, "unknown gate: nothing")


def cell_names(make):
    """The product is a cell beside the gate's own, and may not have the name of one."""
    for name in ("gate", "grade", "project", "toolchains", "prelude", "config", "cache", "Core", "9", "a-b", "a/b", "..", "", "a" * 33):
        world = make("")
        expect(world, world.grade("--product-cell", name), 2, None, "not a product cell name: " + name)
    world = make("")
    expect(world, world.grade("--product-cell", "a" * 32), *PASS)


def worker_images(make):
    """The gate pins one image for the workers. Without it nothing says which image judged, so there is no PASS."""
    line = "  worker_image_digest = sha256:%s\n"
    for lines, image in ((line % ("a" * 64), "sha256:" + "a" * 64), (2 * (line % ("a" * 64)), None), (line % ("a" * 63), None), (line % ("A" * 64), None), ("", None)):
        world = make("")
        world.write("gate/.buckconfig", GATE[".buckconfig"].replace(line % ("a" * 64), lines))
        world.commit("gate")
        expect(world, world.grade(), *(PASS if image else LATE), "" if image else "a PASS without every input bound: ['worker_image_sha256']")
        with open(world.at("work/results/assemble.json"), encoding="utf-8") as file:
            assert json.load(file)["metadata"]["worker_image"] == image, lines


def tools_of_the_gate(make):
    """grade/tools has the programs of gate//native:programs but `rigor`, with their bytes, and Buck2 can run them."""
    world = make("")
    expect(world, world.grade(), *PASS)
    tools = world.at("work/tree/grade/tools")
    assert sorted(os.listdir(tools)) == sorted({*PROGRAMS, "BUCK"} - {"rigor"}), os.listdir(tools)
    for name in PROGRAMS:
        path = world.at("work/tree/grade/inputs/rigor") if name == "rigor" else os.path.join(tools, name)
        assert os.access(path, os.X_OK) and filecmp.cmp(path, world.at("gate/gate/programs/" + name), shallow=False), name


def other_programs(make):
    for change in (lambda place: os.unlink(place + "/rigor-scan"), lambda place: shutil.copy(place + "/rigor", place + "/more"),
                   lambda place: os.rename(place + "/po2c", place + "/po3c"), lambda place: os.rename(place + "/rigor", place + "/other")):
        world = make("")
        change(world.at("gate/gate/programs"))
        world.program = world.program if os.path.exists(world.at(world.program)) else "gate/gate/programs/other"
        expect(world, world.grade(), *STOP, "not the programs of the gate")
        assert world.tries("first") == 0, "Buck2 was asked with other tools"


def stops_there(make):
    """No gate after one that stopped the grade has a result."""
    world = make("internal:symbols")
    expect(world, world.grade(), *STOP)
    results = {name.partition(".")[0] for name in os.listdir(world.at("work/results"))}
    assert results == set(ORDER[:ORDER.index("symbols") + 1]), sorted(results)


def own_rules(make):
    world = make("")
    world.write("repo/core/link", "x")
    os.unlink(world.at("repo/core/link"))
    os.symlink("/etc/passwd", world.at("repo/core/link"))
    world.head = world.commit("repo")
    expect(world, world.grade(), *FAIL, "assemble       FAIL")
    with open(world.at("work/tree/grade/inputs/plan.bzl"), encoding="utf-8") as plan:
        assert json.loads(json.loads(plan.read().partition(" = ")[2]))["build"] is False, "Buck2 builds a tree that is not the product's"


def toolchain(twist, wanted, text, **finding):
    """An uncached grade; FINDING is what the `toolchain` result says."""
    def case(make):
        world = make(twist)
        expect(world, world.grade("--uncached"), *wanted, text)
        if finding:
            with open(world.at("work/results/toolchain.json"), encoding="utf-8") as file:
                found = json.load(file)["findings"]
            assert len(found) == 1 and {key: found[0][key] for key in finding} == finding, found
    return case


def witness_tree(twist, wanted, text):
    """An uncached grade that builds the witness tree, in a daemon of its own."""
    def case(make):
        world = make("with-module " + twist)
        world.write_tree("given/witness", WITNESS)
        world.write("given/TASK.toml", PRODUCT["TASK.toml"] + 'role = "audit"\n')
        world.write("given/policy.toml", PRODUCT["policy.toml"] + '\n[module."//core:core"]\nimpl = ["core/core.c"]\nallow = []\nexports = []\n')
        expect(world, world.grade("--uncached", "--witness", world.at("given/witness")), *wanted, text)
        assert os.path.isdir(world.at("work/tree-witness")), "no witness tree was assembled"
    return case


def verified_toolchain(make):
    world = make("")
    expect(world, world.grade("--uncached"), *PASS)
    with open(world.at("work/results/toolchain.json"), encoding="utf-8") as file:
        result = json.load(file)
    assert result["metadata"]["verified"] is True and result["findings"][0]["rule"] == "toolchain-verified", result
    with open(world.at("work/tree/gate/toolchains/jdk.manifest"), "rb") as file:
        want = {"path": "toolchains/jdk.manifest", "sha256": hashlib.sha256(file.read()).hexdigest()}
    assert len(result["findings"][0]["manifests"]) == 6 and result["findings"][0]["manifests"][5] == want, result


DIFFERS = {"rule": "toolchain-mismatch", "step": "verify", "exit_code": 3, "verifier_exit_code": 1, "first_difference": "lib/a b.so"}
TOOLCHAIN = {
    "a toolchain tree that differs": toolchain("differs:jdk_verified", FAIL, "toolchain      FAIL", manifest="toolchains/jdk.manifest", **DIFFERS),
    "two toolchain trees that differ": toolchain("differs:ndk_verified differs:jdk_verified", FAIL, "", manifest="toolchains/ndk.manifest", **DIFFERS),
    "an archive that is not what its manifest says": toolchain("unpacked-differently:ndk", FAIL, "toolchain      FAIL", manifest="toolchains/ndk.manifest", **DIFFERS),
    "two archives, and one cannot be unpacked": toolchain("not-unpacked:llvm unpacked-differently:jdk", FAIL, "", manifest="toolchains/jdk.manifest", **DIFFERS),
    "an archive that cannot be unpacked": toolchain("not-unpacked:llvm", FAIL, "toolchain      FAIL", step="fetch", exit_code=3, manifest=None,
                                                    first_difference=None, verifier_exit_code=None),
    "a verification from the cache": toolchain("from-cache:llvm_verified", FAIL, "toolchain      FAIL", step="verify-served-from-cache", exit_code=0),
    "a toolchain that cannot be fetched": toolchain("fetch-fails", FAIL, "toolchain      FAIL", step="fetch", exit_code=3, manifest=None),
    "a verification that did not run": toolchain("unverified:sysroot_verified", STOP, "did not say that it verified the toolchain tree sysroot"),
    "a verification that is there twice": toolchain("twice:sysroot_verified", STOP, "did not say that it verified the toolchain tree sysroot"),
    "a tree that differs although Buck2 ends well": toolchain("differs-and-says-nothing:ndk_verified", STOP, "did not say that it verified the toolchain tree ndk"),
    "a verification without its messages": toolchain("odd-verification:ndk_verified", STOP, "an odd verification of a tree"),
    "a verification that is there too often": toolchain("often:ndk_verified", STOP, "an odd verification of a tree"),
    "the farm fails while the toolchain is verified": toolchain("lost-farm:llvm_verified", STOP, "the farm failed while the toolchain was verified"),
    "actions from the cache": toolchain("cached-anyway", STOP, "`first` of an uncached grade took actions from the cache"),
    "a cut log of the fetch": toolchain("cut-fetch-log", STOP, "cannot trust the Buck2 event log"),
    "a witness tree": witness_tree("", PASS, ""),
    "a toolchain tree that differs in the daemon of the witness": witness_tree("witness-differs:jdk_verified", STOP, "re-check failed after the toolchain gate"),
    "an archive that is not what its manifest says, in the daemon of the witness": witness_tree("witness-unpacked-differently:jdk", STOP, "re-check failed"),
    "a verification from the cache in the daemon of the witness": witness_tree("witness-from-cache:jdk_verified", STOP, "re-check failed after the toolchain gate"),
    "a verification that did not run in the daemon of the witness": witness_tree("witness-unverified:jdk_verified", STOP, "did not say that it verified"),
    "a cut log of the verification": toolchain("cut-verify-log", STOP, "cannot trust the Buck2 event log"),
}


def bad_path(make):
    """A file whose name the gate does not write is not graded, so the product fails."""
    world = make("")
    with open(os.path.join(os.fsencode(world.at("repo")), b"core/\xff.c"), "wb") as file:
        file.write(b"int x;\n")
    world.head = world.commit("repo")
    expect(world, world.grade(), *FAIL, "assemble       FAIL")


def odd_directories(make):
    for place in ("core/x\\y/notes.txt", "core/x\\y/BUCK", "core/x\\/deep/er/a.c"):
        world = make("")
        world.write("repo/" + place, "x")
        world.head = world.commit("repo")
        expect(world, world.grade(), *STOP, "cannot read a directory with a backslash in its name: " + place)
        assert world.tries("first") == 0, "Buck2 was asked about a tree that is not whole"


def odd_file(make):
    world = make("")
    world.write("repo/core/x\\y.txt", "x")
    world.head = world.commit("repo")
    expect(world, world.grade(), *PASS)
    with open(world.at("work/results/assemble.json"), encoding="utf-8") as file:
        assert "core/x\\y.txt" in dict(json.load(file)["metadata"]["manifest"]), "the file is not in the manifest"


def forge(objects, name, kind, text):
    """Put other bytes under the name of a loose object: git reads them without a word."""
    path = os.path.join(objects, name[:2], name[2:])
    os.chmod(path, 0o644)
    with open(path, "wb") as file:
        file.write(zlib.compress(b"%s %d\0" % (kind, len(text)) + text))


def forged_objects(make):
    """The grade reads its own clone, for which git hashes every object again."""
    for revision, kind, text in (("HEAD:core/core.c", b"blob", b"int good;\n"), ("HEAD~1:core/core.c", b"blob", b"int good;\n"),
                                 ("HEAD^{tree}", b"tree", b""), ("HEAD", b"commit", None)):
        world = make("")
        objects, name = world.at("repo/.git/objects"), world.git("repo", "rev-parse", revision)
        text = world.git("repo", "cat-file", "commit", "HEAD").replace("\n\nx", "\n\ny").encode() + b"\n" if text is None else text
        forge(objects, name, kind, text)
        assert world.git("repo", "cat-file", kind.decode(), name) == text.decode().strip() or kind == b"tree", "git noticed, so this tests nothing"
        expect(world, world.grade(), *STOP, "git clone failed")


def borrowed_objects(make):
    """A repository whose objects are another's: the clone has its own, and a forged one is found there too."""
    world = make("")
    shutil.move(world.at("repo/.git/objects"), world.at("store"))
    world.write("repo/.git/objects/info/alternates", world.at("store") + "\n")
    name = world.git("repo", "rev-parse", "HEAD:core/core.c")
    expect(world, world.grade(), *PASS)
    own = world.at("work/src/.git/objects")
    assert not os.path.exists(own + "/info/alternates"), "the clone borrows its objects"
    os.rename(world.at("store"), world.at("away"))
    assert world.git("work/src", "cat-file", "blob", name) == "int core = 1;", "the clone has not all objects"
    os.rename(world.at("away"), world.at("store"))
    forge(world.at("store"), name, b"blob", b"int good;\n")
    expect(world, world.grade(), *STOP, "git clone failed")


def odd_witness(make):
    world = make("with-module")
    world.write_tree("given/witness", {**WITNESS, "files/core/x\\y/a.c": "int a;\n"})
    world.write("given/TASK.toml", PRODUCT["TASK.toml"] + 'role = "audit"\n')
    world.write("given/policy.toml", PRODUCT["policy.toml"] + '\n[module."//core:core"]\nimpl = ["core/**"]\nallow = []\nexports = []\n')
    expect(world, world.grade("--witness", world.at("given/witness")), *STOP, "cannot read a directory with a backslash in its name: core/x\\y/a.c")


OTHERS = [cell_names, worker_images, retried_once, later_is_repeated, product_failures_are_not_repeated, earlier_verdict, earlier_verdict_without_a_grade,
          earlier_work, dirty_gate, hidden_changes, moved_gate, signed, not_signed, no_key, only_some, unknown_gate, tools_of_the_gate, other_programs, stops_there, own_rules, verified_toolchain,
          odd_witness, bad_path, odd_directories, odd_file, forged_objects, borrowed_objects]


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
    parser.add_argument("--only")
    args = parser.parse_args()
    cases = {name: twisted(*given) for name, given in CASES.items()}
    cases.update(TOOLCHAIN)
    cases.update({case.__name__.replace("_", " "): case for case in OTHERS})
    if args.only:
        cases = {name: case for name, case in cases.items() if args.only in name}
    rigor = os.path.abspath(args.rigor)
    with ThreadPoolExecutor(4) as pool:
        failed = [(name, why) for name, why in pool.map(lambda item: run_one(*item, rigor), cases.items()) if why]
    for name, why in failed:
        print("%s: %s" % (name, why))
    print("grade faults: %d cases, %d failed" % (len(cases), len(failed)))
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
