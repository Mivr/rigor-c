"""A grade of which one look at a file (tests/trace/failing.c: stat, open, readdir, read, ...) fails, for every look at the approvals and the baselines.
What is there must not count as absent: a second approval of a baseline, or an entry that nobody signed, makes the grade fail, so without it the grade
would pass. Each such grade ends with exit 2, or with the verdict of a grade without a fault.

  grade_looks.py run --rigor RIGOR --failing FAILING_SO"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lane_faults import Lane  # noqa: E402
from grade_faults import FAIL, PASS, World, expect   # noqa: E402

ENTRY = '[function-length."util/util.c"]\n"%s" = 90\n'
AGENT, HUMAN = "c-rigor-gate", "c-rigor-gate-human"


def add_key(world, name, signers, options=""):
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "t", "-f", world.at(name)], check=True)
    with open(world.at(name + ".pub"), encoding="utf-8") as file:
        world.write("gate/gate/" + signers, "%s %s%s" % (name, options, file.read()))


def approve(world, version):
    scope = "fake:baselines/structure.toml:sha256:" + hashlib.sha256(version.encode()).hexdigest()
    text = json.dumps({"kind": "ratchet", "reason": "t", "repo_sha": world.head, "scope": scope}, sort_keys=True, separators=(",", ":")) + "\n"
    path = world.at("approvals/%s.json" % hashlib.sha256(text.encode()).hexdigest())
    world.write(path, text)
    for key, space, suffix in (("agent", AGENT, ".sig"), ("owner", HUMAN, ".human.sig")):
        done = subprocess.run(["ssh-keygen", "-Y", "sign", "-f", world.at(key), "-n", space], input=text, text=True, check=True, capture_output=True)
        world.write(path + suffix, done.stdout)


def one_version(world):
    os.mkdir(world.at("given/baselines"))
    approve(world, ENTRY % "one")


def two_versions(world):
    """The owner signed a smaller version of a baseline and left the approval of the larger one there."""
    one_version(world)
    approve(world, ENTRY % "two")


def unsigned(world):
    world.write("given/baselines/structure.toml", ENTRY % "one")


# name: (what is there, the end of a grade without a fault, the part of the paths whose looks fail)
CASES = {
    "approvals that name one version": (one_version, PASS, "/approvals"),
    "approvals that name two versions": (two_versions, FAIL, "/approvals"),
    "a baseline that nobody signed": (unsigned, FAIL, "/baselines"),
    "the Buck2 whose daemon must stop": (lambda world: None, PASS, "/gate/tools/buck2"),
}


def make(root, rigor, prepare):
    world = World(root, rigor)
    add_key(world, "agent", "allowed_signers")
    add_key(world, "owner", "human_signers", 'namespaces="%s" ' % HUMAN)
    world.commit("gate")
    os.mkdir(world.at("approvals"))
    prepare(world)
    return world


def core(world):
    with open(world.at("verdict.json"), encoding="utf-8") as file:
        return json.load(file)["core"]


def run_one(name, rigor, failing):
    prepare, wanted, part = CASES[name]
    with tempfile.TemporaryDirectory(prefix="looks-") as root:
        world = make(root, rigor, prepare)
        options = ["--approvals", world.at("approvals")]
        wrong, count = [], 0
        try:
            expect(world, world.grade(*options), *wanted)
            wanted_core = core(world)
            while True:
                request = {"LD_PRELOAD": failing, "FAIL_LOOK": str(count + 1), "FAIL_PART": part, "FAIL_REPORT": world.at("failed")}
                done = subprocess.run(world.command(*options), capture_output=True, text=True, stdin=subprocess.DEVNULL, env={**os.environ, **request})
                if not os.path.exists(world.at("failed")):
                    break
                with open(world.at("failed"), encoding="utf-8") as file:
                    look, _, path = file.read().partition(" ")
                os.unlink(world.at("failed"))
                count += 1
                if world.overall() == "PASS" if done.returncode == 2 else core(world) != wanted_core:
                    wrong.append("look %d, %s of %s: exit %d, %s" % (count, look, os.path.relpath(path, root), done.returncode, world.overall()))
            assert count > 1, "only %d looks, so this tests nothing" % count
        except (AssertionError, OSError, subprocess.SubprocessError) as error:
            wrong.append("%s: %s" % (type(error).__name__, error))
        return name, count, wrong


def blind(rigor, failing):
    """No look at the directory of a process works, and one that a command left behind runs in the tree."""
    with tempfile.TemporaryDirectory(prefix="looks-") as root:
        world = World(root, rigor, "daemon-stays")
        request = {"LD_PRELOAD": failing, "FAIL_LOOK": "-1", "FAIL_PART": "/cwd", "FAIL_REPORT": world.at("failed")}
        code, said = world.grade(**request)
        return [] if code == 2 and world.overall() is None and os.path.exists(world.at("failed")) else ["exit %d, %s: %s" % (code, world.overall(), said)]


def lane(rigor, failing):
    """A lane whose look at the Buck2 of its tree fails does not say that the module passed."""
    wrong = []
    with tempfile.TemporaryDirectory(prefix="looks-") as root:
        world = Lane(root, rigor)
        for count in range(1, 50):
            request = {"LD_PRELOAD": failing, "FAIL_LOOK": str(count), "FAIL_PART": "/gate/tools/buck2", "FAIL_REPORT": world.at("failed")}
            code, said = world.measure(environment=request)
            if not os.path.exists(world.at("failed")):
                break
            os.unlink(world.at("failed"))
            if code not in (0, 2) or (code == 0) != (": PASS" in said):
                wrong.append("look %d: exit %d: %s" % (count, code, said[-300:]))
        return count - 1, wrong if count > 2 else ["no look, so this tests nothing"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["run"])
    parser.add_argument("--rigor", required=True)
    parser.add_argument("--failing", required=True)
    args = parser.parse_args()
    with ThreadPoolExecutor(4) as pool:
        done = list(pool.map(lambda name: run_one(name, os.path.abspath(args.rigor), os.path.abspath(args.failing)), CASES))
    done.append(("a process that nobody can see", 1, blind(os.path.abspath(args.rigor), os.path.abspath(args.failing))))
    done.append(("a lane", *lane(os.path.abspath(args.rigor), os.path.abspath(args.failing))))
    for name, count, wrong in done:
        print("%s: %d looks, %d of them with another end" % (name, count, len(wrong)))
        print("".join("  %s\n" % line for line in wrong), end="")
    sys.exit(any(wrong for _, _, wrong in done))


if __name__ == "__main__":
    main()
