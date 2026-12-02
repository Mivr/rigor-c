"""The calls that the gate's unit tests make of `mutate/gen.py` and `mutate/tool.py`, as cases (see `tool_harvest.py`)."""

import json
import os
import tempfile

from tool_cases import CSCAN, pack

TESTS = {"mutate_gen": ["tests.test_mutate_gen", "tests.test_mutate_gen_literals", "tests.test_mutate_gen_records",
                        "tests.test_mutants_gen_accounting", "tests.test_mutants_gen_macros", "tests.test_product_root"],
         "mutate_tool": ["tests.test_mutate_tool", "tests.test_mutate_tool_o0", "tests.test_mutate_batch"]}
OUT = "buck-out/v2/art/product/gen/o.json"
SLOW = "#sleep-30"   # the unit tests shorten the time limits; a process of its own has the real ones
COPIER = "#!/bin/sh\nfor a in \"$@\"; do last=$a; done\ncp \"$1\" \"$last\"; chmod +x \"$last\"\n"


def plain(value):
    """An AST without the notes that an earlier `generate` left on its nodes."""
    if isinstance(value, dict):
        return {key: plain(item) for key, item in value.items() if not key.startswith("_")}
    return [plain(item) for item in value] if isinstance(value, (list, tuple)) else value


def gen_args(main, roots):
    cell = "./product" if main.startswith("product/") else "."
    args = ["--src", main, "--ast", "ast.json", "--out", OUT, "--cscan", CSCAN, "--product-cell", "product", "--product-root", cell]
    for root in roots:
        args += ["--system-root", root]
    return args


def gen_case(file_path, data, ast, system_roots=(), shown=None):
    files = {file_path: pack(data), "ast.json": pack(json.dumps(plain(ast)).encode("utf-8")), os.path.dirname(OUT) + "/": None}
    return {"args": gen_args(file_path, system_roots), "files": files}


def results_case(text, status=1):
    """`linkrun` of a test binary that leaves TEXT as its results."""
    script = "#!/bin/sh\ncp results \"$4\"\nexit %d\n" % status
    return {"args": ["linkrun", "--out", "o.json", "--", "./ld", "bin"],
            "files": {"ld": COPIER, "bin": script, "results": pack(text.encode("utf-8", "surrogatepass"))}}


def reason_case(reason):
    return results_case(json.dumps({"asserts": 2, "id": "s/t", "reason": reason, "status": "fail"}) + "\n")


def temporary_root(words):
    """The directory under the temporary one that the paths of WORDS are in."""
    top = tempfile.gettempdir() + os.sep
    for word in words:
        if word.startswith(top):
            return top + word[len(top):].split(os.sep)[0]
    return None


def directory_files(root):
    files = {}
    for top, directories, names in os.walk(root):
        relative = os.path.relpath(top, root)
        for name in directories:
            files[os.path.normpath(os.path.join(relative, name)) + "/"] = None
        for name in names:
            with open(os.path.join(top, name), "rb") as handle:
                files[os.path.normpath(os.path.join(relative, name))] = pack(handle.read().replace(root.encode(), b"."))
    return files


def command_case(command):
    def make(argv):
        root = temporary_root(argv)
        if root is None:
            return None
        files = directory_files(root)
        if any(isinstance(data, str) and SLOW in data for data in files.values()):
            return None
        return {"args": [command] + [word.replace(root, ".") for word in argv], "files": files}
    return make


COMMANDS = (("cmd_compile", "compile"), ("cmd_compile_batch", "compile-batch"), ("cmd_hash", "hash"), ("cmd_linkrun", "linkrun"),
            ("cmd_linkrun_batch", "linkrun-batch"), ("cmd_collect", "collect"))
WRAPPED = {"mutate_gen": [(name + ":gen", "generate", gen_case) for name in TESTS["mutate_gen"]],
           "mutate_tool": [("tests.test_mutate_tool:tool", name, command_case(command)) for name, command in COMMANDS]
           + [("tests.test_mutate_tool_o0:tool", "cmd_collect", command_case("collect")),
              ("tests.test_mutate_tool:tool", "normalise_results", results_case),
              ("tests.test_mutate_tool:tool", "normalise_reason", reason_case)]}
