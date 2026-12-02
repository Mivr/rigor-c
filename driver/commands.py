"""commands.py GRADE_DIR...: with the C tools, every action of a kept grade has the words it has with the Python ones, in every mode.

It asks Buck2 for the actions (`aquery`) with the gate of GATE_TREE, and again with gate/patches/2-c-tools.patch taken back. The actions
of the mutants are planned while they run, so they are not among them. Environment as for stand_in.py."""
import json
import os
import re
import subprocess
import sys
import tempfile

import stand_in

PATCH = os.path.join(stand_in.HERE, "..", "gate", "patches", "2-c-tools.patch")
PLATFORMS = ["linux_release", "linux_san", "linux_msan", "linux_tsan", "linux_fuzz", "android_release"]
SCANNERS = ("cscan", "facts_inert", "facts_modes", "structure_scan", "tp_facts")
NAMES = {"gen": "mutate_gen", "tool": "mutate_tool"}
PYTHON = re.compile(r"^\[/usr/bin/env, python3, -I, -B, \S*/([a-z0-9_]+)\.py, ")
TOOL = re.compile(r"^\[\S*/grade/tools/__\S+__/([a-z0-9_-]+), ")


def python_gate(directory):
    """The gate of GATE_TREE with the rules that call Python, as a commit."""
    def git(*words):
        subprocess.run(["git", "-C", directory, "-c", "user.name=t", "-c", "user.email=t@t", *words], check=True, capture_output=True)
    subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", stand_in.GATE_TREE, directory], check=True)
    git("checkout", "-q", "--detach", subprocess.run(["git", "-C", stand_in.GATE_TREE, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip())
    git("apply", "--index", "-R", os.path.abspath(PATCH))
    git("commit", "-q", "-m", "the Python tools")
    return directory


def words_of(command):
    """The words of an action. A Python script has the name of the C tool, and `--cscan`, which the C does not read, is left out."""
    command = PYTHON.sub(lambda found: "[%s%s, " % ("rigor-scan, " if found[1] in SCANNERS else "", NAMES.get(found[1], found[1])), command)
    return re.sub(r"--cscan, [^,\]]+, ", "", TOOL.sub(r"[\1, ", command))


def actions(work, tree):
    """{(platform, target, category, identifier): the words} of every action of the product's targets."""
    stand_in.GATE_TREE = tree
    grade = stand_in.Grade(work)
    grade.make_ready("tree")
    grade.use_package("tree", "gate-perf")
    where = {"cwd": os.path.join(work, "tree", "product"), "env": {"HOME": work + "/home", "PATH": "/usr/bin:/bin"}, "check": True, "stdout": subprocess.PIPE}
    packages = ["product//..."] + (["project//grade/product/..."] if os.path.isdir(work + "/tree/grade/product") else [])
    found = {}
    for platform in PLATFORMS:
        call = ["--target-platforms", "toolchains//:" + platform]
        listed = subprocess.run([stand_in.BUCK2, "cquery", *call, "set(%s)" % " ".join(packages)], **where).stdout.decode()
        labels = ["'%s'" % line.rpartition(" (")[0] for line in listed.splitlines()]
        query = [stand_in.BUCK2, "aquery", *call, "--output-format", "json", "--output-all-attributes", "deps(set(%s))" % " ".join(labels)]
        for key, action in json.loads(subprocess.run(query, **where).stdout).items():
            owner = key.partition(", id:")[0]
            if "cmd" in action and "gate//native" not in owner:
                found[(platform, owner, action["category"], action.get("identifier", ""))] = action["cmd"]
    grade.stop("tree")
    return found


def main():
    different = 0
    with tempfile.TemporaryDirectory() as scratch:
        trees = [python_gate(os.path.join(scratch, "gate")), stand_in.GATE_TREE]
        for work in map(os.path.abspath, sys.argv[1:]):
            python, ours = (actions(work, tree) for tree in trees)
            wrong = [key for key in python.keys() | ours.keys() if words_of(python.get(key, "")) != words_of(ours.get(key, ""))]
            called = sum("python3" in command for command in python.values())
            left = sum("python3" in command for command in ours.values())
            different += len(wrong) + left + (called == 0)
            print("%s: %d actions, %d of them call Python without the C tools, %d with them, %d have other words" % (work, len(ours), called, left, len(wrong)), flush=True)
            for key in sorted(wrong)[:5]:
                print("  %s\n   python %s\n   ours   %s" % (key, python.get(key), ours.get(key)), flush=True)
    sys.exit(different != 0)


if __name__ == "__main__":
    main()
