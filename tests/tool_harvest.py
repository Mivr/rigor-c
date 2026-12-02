"""The calls that the gate's own unit tests make of a tool, as cases of `tool_cases.py`.

The unit tests of the frozen gate are the specification of the odd cases. They call the tools' functions, so while they
run those functions are wrapped, and each call becomes the command line that does the same.
"""

import contextlib
import importlib
import io
import json
import os
import sys
import unittest

from tool_cases import pack

TESTS = {"bin2c": ["tests.test_embed"], "enum2c": ["tests.test_enum2c"], "sim_merge": ["tests.test_sim_merge"]}


def is_text(*values):
    return all(isinstance(value, str) and "\0" not in value for value in values)


def file_at(path):
    """The case's files for the input at `path`: its bytes, an empty directory, or nothing."""
    if os.path.isdir(path):
        return {"in.bin/": None}
    if not os.path.exists(path):
        return {}
    with open(path, "rb") as handle:
        return {"in.bin": pack(handle.read())}


def bin2c_case(symbol, limit, header, src, nul=False):
    if not is_text(symbol, header) or type(limit) is not int:
        return None
    args = ["--symbol=" + symbol, "--max-bytes=%d" % limit, "--header=" + header, "--src", "in.bin", "--out-h", "o.h",
            "--out-c", "o.c"] + ["--nul"] * bool(nul)
    return {"args": args, "files": file_at(src)}


def enum2c_case(symbol, header, items):
    if not is_text(symbol, header, *items):
        return None
    args = ["--symbol=" + symbol, "--header=" + header] + ["--value=" + item for item in items]
    return {"args": args + ["--out-h", "o.h", "--out-c", "o.c"], "files": {}}


def sim_merge_case(shards, expect):
    args, files = ["--expect=%s" % expect, "--out-stats", "o.json", "--out-hashes", "o.txt", "--out-verdict", "o.verdict"], {}
    for index, shard in enumerate(shards):
        names = ["%d.%s" % (index, kind) for kind in ("stats", "hashes", "verdict")]
        args += ["--shard"] + names
        texts = [json.dumps(shard["stats"], sort_keys=True), shard["hashes"], shard["verdict"]]
        files.update((name, pack(text.encode("utf-8"))) for name, text in zip(names, texts))
    return {"args": args, "files": files}


def sim_compare_case(release, san):
    return {"args": ["compare", "release", "san"], "files": {"release": pack(release.encode("utf-8")), "san": pack(san.encode("utf-8"))}}


WRAPPED = {"bin2c": [("rigor_lib.bin2c", "build", bin2c_case)], "enum2c": [("rigor_lib.enum2c", "build", enum2c_case)],
           "sim_merge": [("rigor_lib.sim_merge", "merge", sim_merge_case), ("rigor_lib.sim_merge", "compare_modes", sim_compare_case)]}


def wrap(module, name, make, found):
    original = getattr(module, name)

    def called(*args, **kwargs):
        case = make(*args, **kwargs)
        if case is not None:
            found.append(dict(case, name="%s-%d" % (name.lstrip("_"), len(found))))
        return original(*args, **kwargs)
    setattr(module, name, called)
    return lambda: setattr(module, name, original)


def cases(tool, gate):
    """The cases of every wrapped call of the unit tests of `tool`, in the order of the calls."""
    sys.path.insert(0, os.path.join(gate, "gate"))
    found, undo = [], []
    try:
        loaded = [importlib.import_module(name) for name in TESTS[tool]]
        for module, name, make in WRAPPED[tool]:
            undo.append(wrap(importlib.import_module(module), name, make, found))
        suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromModule(module) for module in loaded)
        log = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()):
            result = unittest.TextTestRunner(stream=log).run(suite)
        if not result.wasSuccessful():
            raise SystemExit("the gate's unit tests of %s fail:\n%s" % (tool, log.getvalue()[-3000:]))
    finally:
        for restore in undo:
            restore()
        sys.path.pop(0)
    return found
