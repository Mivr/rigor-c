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

import tool_harvest_mutate
from tool_cases import CSCAN, pack

TESTS = {"bin2c": ["tests.test_embed"], "enum2c": ["tests.test_enum2c"], "sim_merge": ["tests.test_sim_merge"],
         "po2c": ["tests.test_po2c"], **tool_harvest_mutate.TESTS}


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


def po2c_args(langs, source_lang, symbol):
    return ["--cscan", CSCAN, "--product-cell", "product", "--product-root", "./product", "--symbol=%s" % symbol,
            "--langs=" + ",".join(langs), "--source-lang=" + source_lang, "--header", "cat/m.h", "--runtime-header", "i18n/i18n.h",
            "--out-h", "o.h", "--out-c", "o.c"]


def po2c_case(pots, pos, langs, source_lang, symbol, names=None):
    args, files = po2c_args(langs, source_lang, symbol), {}
    for index, (path, data) in enumerate(pots):
        files["pot%d/%s" % (index, path)] = pack(data)
        args += ["--pot", "pot%d/%s" % (index, path)]
    for lang, translations in pos.items():
        for index, (path, data) in enumerate(translations):
            files["%s%d/%s" % (lang, index, path)] = pack(data)
            args += ["--po", lang, "%s%d/%s" % (lang, index, path)]
    for msgid, words in (names or {}).items():
        args += ["--name", msgid, words]
    return {"args": args, "files": files} if is_text(*args) else None


def po2c_file_case(path, data):
    return po2c_case([(path, data)], {}, ["en"], "en", "cat")


def po2c_text_case(text):
    quoted = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t")
    return po2c_file_case("f.pot", ('msgid "%s"\nmsgstr ""\n' % quoted).encode("utf-8", "surrogatepass"))


WRAPPED = {"bin2c": [("rigor_lib.bin2c", "build", bin2c_case)], "enum2c": [("rigor_lib.enum2c", "build", enum2c_case)],
           "sim_merge": [("rigor_lib.sim_merge", "merge", sim_merge_case), ("rigor_lib.sim_merge", "compare_modes", sim_compare_case)],
           "po2c": [("rigor_lib.po2c", "build", po2c_case), ("rigor_lib.po2c", "parse_po", po2c_file_case),
                    ("rigor_lib.po2c", "placeholders", po2c_text_case), ("rigor_lib.po2c", "enum_words", po2c_text_case)],
           **tool_harvest_mutate.WRAPPED}


def resolve(name):
    """The module NAME, or with `module:attribute` the module that a test module loaded itself."""
    module, _, attribute = name.partition(":")
    loaded = importlib.import_module(module)
    return getattr(loaded, attribute) if attribute else loaded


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
        loaded = [importlib.import_module(name) for name in TESTS.get(tool, [])]
        for module, name, make in WRAPPED.get(tool, []):
            undo.append(wrap(resolve(module), name, make, found))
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
