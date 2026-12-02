"""Rules that the C gate has and the Python gate has not, on purpose (README, "Known divergences"): what they refuse, and what they leave alone.

  differences.py run --rigor RIGOR"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

LOAD = 'load("@gate//rules:c.bzl", "c_library", "c_binary", "c_test", "c_sim", "c_embed")\n'
REFUSED = [{"line": 3, "path": "core/BUCK", "rule": "bad-argument", "severity": "error", "why": "value"}]


def named(*targets):
    return LOAD + "".join('%s(name = "%s")\n' % target for target in targets)


# {case: (the BUCK files, the findings)}
STRUCTURE = {
    "beside its module": ({"core/BUCK": named(("c_library", "x"), ("c_library", "x_structure"))}, REFUSED),
    "before its module": ({"core/BUCK": named(("c_library", "a"), ("c_library", "x_structure"), ("c_library", "x"))}, REFUSED),
    "of a test": ({"core/BUCK": named(("c_test", "x_test"), ("c_embed", "x_test_structure"))}, REFUSED),
    "of a binary, as the name of a test": ({"core/BUCK": named(("c_binary", "x"), ("c_test", "x_structure"))}, REFUSED),
    "of a name that ends so itself": ({"core/BUCK": named(("c_library", "x_structure"), ("c_library", "x_structure_structure"))}, REFUSED),
    "in the root package": ({"BUCK": named(("c_library", "x"), ("c_library", "x_structure"))}, [dict(REFUSED[0], path="BUCK")]),
    "without that module": ({"core/BUCK": named(("c_library", "data_structure"), ("c_library", "x"))}, []),
    "module in another package": ({"core/BUCK": named(("c_library", "x")), "util/BUCK": named(("c_library", "x_structure"))}, []),
    "the bare suffix": ({"core/BUCK": named(("c_library", "x"), ("c_library", "_structure"))}, []),
    "a longer name": ({"core/BUCK": named(("c_library", "x"), ("c_library", "x_structures"))}, []),
}


def findings(rigor, files):
    with tempfile.TemporaryDirectory(prefix="differences-") as root:
        for name, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(root, "view", name)), exist_ok=True)
            with open(os.path.join(root, "view", name), "w", encoding="utf-8") as file:
                file.write(text)
        for name in ("labels", "test-labels"):
            open(os.path.join(root, name), "w", encoding="utf-8").close()
        out = os.path.join(root, "result.json")
        command = [rigor, "buckfiles", "--root", os.path.join(root, "view"), "--allowed-labels", os.path.join(root, "labels"),
                   "--allowed-test-labels", os.path.join(root, "test-labels"), "--out", out]
        done = subprocess.run(command, capture_output=True, text=True)
        with open(out, encoding="utf-8") as file:
            found = json.load(file)["findings"]
        return found if done.returncode == bool(found) else "exit %d: %s" % (done.returncode, done.stderr)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["run"])
    parser.add_argument("--rigor", required=True)
    rigor = os.path.abspath(parser.parse_args().rigor)
    failed = 0
    for name, (files, wanted) in STRUCTURE.items():
        found = findings(rigor, files)
        if found != wanted:
            failed += 1
            print("a name ending in _structure, %s: want %s, got %s" % (name, wanted, found))
    print("differences: %d cases, %d failed" % (len(STRUCTURE), failed))
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
