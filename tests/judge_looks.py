"""Judgements of which one look at a file (tests/trace/failing.c: stat, open, readdir, read, ...) fails, in turn. What is there must not count as absent.
Each ends with exit 2, or with the result of the judgement without a fault. The judgements are the golden cases, every tenth of tests/cases and those with links, and the
command `buckfiles` on the products of the golden cases.

  judge_looks.py run --rigor RIGOR --failing FAILING_SO [--every N]"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
import differential   # noqa: E402

LONGEST = 2000
MUTANT = "a mutant"


def content(path):
    if not os.path.exists(path):
        return None
    with open(path, "rb") as file:
        return file.read()


def golden(manifest, work):
    root = os.path.dirname(os.path.dirname(manifest))
    gate = os.path.basename(manifest)[:-len(".json")]
    result = os.path.join(work, "out.json")
    words = ["judge", gate, "--inputs", manifest, "--root", root, "--out", result]
    for output in glob.glob("%s/outputs/%s.*" % (glob.escape(root), gate)):
        name = os.path.basename(output)[len(gate) + 1:]
        words += ["--output", "%s=%s.%s" % (name, result, name)]
    return words, root


def alone(view, work):
    """The check of the BUCK files as a command of its own."""
    link = os.path.join(work, "view")
    os.symlink(view, link)
    words = ["buckfiles", "--root", link, "--out", os.path.join(work, "out.json")]
    for option in ("--allowed-labels", "--allowed-test-labels"):
        words += [option, os.path.join(work, option)]
        open(words[-1], "w", encoding="utf-8").close()
    return words, ""


def mutant(_, work):
    """The run of one mutant by `mutate_tool`. The linker writes a test that writes its results."""
    for name, text in (("linker", "#!/bin/sh\ncp \"$0.test\" \"$2\"\n"), ("linker.test", "#!/bin/sh\necho '{\"test\": \"a\", \"status\": \"fail\"}' > \"$4\"\nexit 1\n")):
        with open(os.path.join(work, name), "w", encoding="utf-8") as file:
            file.write(text)
        os.chmod(file.name, 0o755)
    return ["linkrun", "--out", os.path.join(work, "out.json"), "--", os.path.join(work, "linker")], ""


def way_of(item):
    return golden if item.endswith(".json") else alone if os.path.basename(item) == "product-view" else mutant if item == MUTANT else recorded


def recorded(directory, work):
    copy = shutil.copytree(directory, os.path.join(work, "case"), symlinks=True)
    return differential.command(copy, work), copy


def sweep(item, rigor, failing):
    """The number of faults, and those that ended with another result."""
    with tempfile.TemporaryDirectory(prefix="looks-") as work:
        words, place = way_of(item)(item, work)
        program, errors = (os.path.join(os.path.dirname(rigor), "mutate_tool"), (1, 2)) if item == MUTANT else (rigor, (2,))
        result, report = os.path.join(work, "out.json"), os.path.join(work, "report")

        def judge(**request):
            if os.path.exists(result):
                os.unlink(result)
            done = subprocess.run([program, *words], cwd=place or work, capture_output=True, env={"PATH": "/usr/bin:/bin", "LANG": "C", "TMPDIR": work, **request})
            return done.returncode, content(result)
        wanted, wrong = judge(), []
        if wanted[0] in errors:
            return 0, [] if way_of(item) in (golden, recorded) else ["%s: exit %d without a fault" % (item, wanted[0])]
        for count in range(LONGEST):
            got = judge(LD_PRELOAD=failing, FAIL_LOOK=str(count + 1), FAIL_PART=place, FAIL_REPORT=report)
            failed = content(report)
            if failed is None:
                return count, wrong
            os.unlink(report)
            if got[0] not in errors and got != wanted:
                wrong.append("%s: exit %d instead of %d after a failed %s" % (os.path.relpath(item, HERE), got[0], wanted[0], failed.decode(errors="replace")))
        return LONGEST, [*wrong, "%s: more than %d looks" % (item, LONGEST)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["run"])
    parser.add_argument("--rigor", required=True)
    parser.add_argument("--failing", required=True)
    parser.add_argument("--every", type=int, default=10)
    args = parser.parse_args()
    every = sorted(glob.glob(os.path.join(HERE, "cases", "*")))
    cases = sorted({*every[::args.every], *(case for case in every if "link" in os.path.basename(case))})
    items = sorted(glob.glob(os.path.join(HERE, "..", "oracle", "judges", "*", "manifests", "*.json"))) + cases
    items += sorted(glob.glob(os.path.join(HERE, "..", "oracle", "judges", "*", "tmp", "product-view")))
    items = [os.path.realpath(item) for item in items] + [MUTANT]
    with ThreadPoolExecutor(4) as pool:
        done = list(pool.map(lambda item: sweep(item, os.path.abspath(args.rigor), os.path.abspath(args.failing)), items))
    wrong = [line for _, lines in done for line in lines]
    faults = sum(count for count, _ in done)
    print("".join(line + "\n" for line in wrong[:40]), end="")
    print("judge looks: %d judgements, %d faults, %d with another result" % (len(items), faults, len(wrong)))
    sys.exit(bool(wrong) or faults < 1000)


if __name__ == "__main__":
    main()
