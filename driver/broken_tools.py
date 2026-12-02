"""broken_tools.py GATE: `rigor grade` with a tool of the rules that is broken for one file of a good product. No grade may pass.

GATE is what gate/make_tree.sh made, with a build of gate//native:programs in gate/programs. Every case grades the canary `control` on the farm.
BUCK2_BIN names the pinned Buck2 where it is not /usr/local/bin/buck2. Below TMPDIR, about a minute."""
import json
import os
import shutil
import subprocess
import sys
import tempfile

CONTROL = "canaries/control/"
WHOLE = 'own=$(mktemp) && tail -n +5 "$0" > "$own" && chmod +x "$own" || exit 9'
KILLED, SILENT = "kill -9 $$", "exit 0"
FACTS = {"symbols": "NOT_RUN", "semantic-suppressions": "NOT_RUN"}
# name: (tool, the action and the file it is broken for, how, the exit code of the grade, some of its gates)
CASES = {
    "no tool is broken": ("rigor-scan", "no such action", KILLED, 0, {"symbols": "PASS", "semantic-suppressions": "PASS"}),
    "the scanner is killed on one target": ("rigor-scan", " cscan --label //util:util ", KILLED, 1, FACTS),
    "the scanner exits 3 on one target": ("rigor-scan", " cscan --label //util:util ", "exit 3", 1, FACTS),
    "the scanner leaves out the facts of one target": ("rigor-scan", " cscan --label //util:util ", SILENT, 2, {"symbols": "NOT_RUN"}),
    "a scanner is killed on one unit": ("rigor-scan", " facts_inert *util.c", KILLED, 1, FACTS),
    "a scanner leaves out the file of one unit": ("rigor-scan", " facts_inert *util.c", SILENT, 2, {"symbols": "NOT_RUN"}),
    "the structure scanner is killed on one unit": ("rigor-scan", " structure_scan *util/util.c", KILLED, 1, {}),
    "mutate_gen is killed on one unit": ("mutate_gen", "util/util.c", KILLED, 1, {}),
    "mutate_gen leaves out the list of one unit": ("mutate_gen", "util/util.c", SILENT, 2, {}),
}


def break_tool(path, what, how):
    """The tool, behind a script that ends in its own way for the actions whose words match `what`."""
    with open(path, "rb") as file:
        program = file.read()
    script = '#!/bin/sh\ncase " $* " in *"%s"*) %s ;; esac\n%s\nexec "$own" "$@"\n' % (what.replace("*", '"*"'), how, WHOLE)
    os.unlink(path)
    with open(path, "wb") as file:
        file.write(script.encode() + program)
    os.chmod(path, 0o755)


def commit(repository):
    words = ["git", "-C", repository, "-c", "user.name=t", "-c", "user.email=t@localhost"]
    subprocess.run([*words, "init", "-q"], check=True)
    subprocess.run([*words, "add", "-A", "-f"], check=True)
    subprocess.run([*words, "commit", "-q", "-m", "x"], check=True)
    return subprocess.run([*words, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()


def grade(gate, scratch, case):
    tool, what, how, code, gates = case
    subprocess.run(["git", "-c", "advice.detachedHead=false", "clone", "-q", "--shared", gate, scratch + "/gate"], check=True)
    programs = scratch + "/gate/gate/programs"
    shutil.copytree(gate + "/gate/programs", programs)
    shutil.copy(programs + "/rigor", scratch + "/gate/gate/rigor-bin")
    break_tool(os.path.join(programs, tool), what, how)
    shutil.copytree(os.path.join(gate, "canaries/_base/product"), scratch + "/product")
    head = commit(scratch + "/product")
    given = os.path.join(gate, CONTROL)
    call = [scratch + "/gate/gate/rigor-bin", "grade", "--product-repo", scratch + "/product", "--base", head, "--head", head, "--task", given + "task.toml",
            "--product", given + "product.toml", "--work", scratch + "/work", "--out", scratch + "/verdict.json"]
    done = subprocess.run(call, capture_output=True, text=True, errors="replace")
    with open(scratch + "/verdict.json", encoding="utf-8") as file:
        core = json.load(file)["core"]
    got = {item["id"]: item["status"] for item in core["gates"]}
    good = done.returncode == code and (core["overall"] == "PASS") == (code == 0) and all(got[gate] == status for gate, status in gates.items())
    return good, "exit %d, %s; %s" % (done.returncode, {key: status for key, status in got.items() if status != "PASS"}, done.stderr.strip()[-300:])


def main():
    gate, failed = os.path.abspath(sys.argv[1]), 0
    for name, case in CASES.items():
        if len(sys.argv) == 2 or name in sys.argv[2:]:
            with tempfile.TemporaryDirectory(prefix="tools-", ignore_cleanup_errors=True) as scratch:
                good, seen = grade(gate, scratch, case)
            failed += not good
            print("%s: %s (%s)" % ("ok" if good else "WRONG", name, seen), flush=True)
    sys.exit(failed != 0)


if __name__ == "__main__":
    main()
