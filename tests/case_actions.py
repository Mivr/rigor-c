"""Cases of the generators and the mutation tool as the rules start them on the farm, in the form of `tests/replay`. Goes with the Python gate.

    python3 -I tests/case_actions.py GATE OUT_DIR STORE    # STORE: captured build actions (scan/actions.py). LD_LIBRARY_PATH: the libxml2 of its lld

A case has the command line, the argument files, the environment and the outputs' directories of one action, and of its other inputs those that the Python program
opens. What it starts is tests/cases/stand_in. Its answers come from the real toolchain, which runs in the whole input tree: an object is then a line with the SHA-256
of the real one, and a linked test is the stand-in again. Python must write in the whole tree what the farm wrote, and the case takes what it writes to the answers.
Of the actions with the same options, the one with the smallest inputs is taken, and each further one that shows a result which no smaller one shows.
"""
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path[:0] = [HERE, os.path.join(HERE, "scan")]
import actions  # noqa: E402  (siblings: python3 -I leaves the script's directory off sys.path)
import case_form  # noqa: E402
import python_bin  # noqa: E402

PROGRAMS = {os.path.basename(path): (name, path) for name, path in python_bin.TOOLS.items()}
SHOWN = ("operator", "status", "rc", "reason", "killed_by", "o0", "hidden", "strict")
REAL = """#!%s -IB
import os
import sys
sys.path[:0] = [%r]
os.environ.update(%r)
import case_actions
case_actions.answer(%r, *sys.argv[1:])
"""


def program_of(action):
    script = os.path.basename(action.record["args"][4]) if len(action.record.get("args", ())) > 4 else ""
    return PROGRAMS[script] if script in PROGRAMS and "exit" in action.record else None


def shown(value, found):
    """The kinds of results in an output: what the mutation operators, the compiler and the tests came to."""
    for key, item in value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ():
        if key in SHOWN:
            found.add((key, item if isinstance(item, (str, int)) and key != "killed_by" else bool(item)))
        shown(item, found)
    return found


def own_words(action):
    words = action.argv
    return words[:words.index("--")] if "--" in words else words


def weight(action):
    """The bytes of the inputs that the command line names before the compiler, or those of the sources behind it."""
    return sum(action.record["inputs"][word][2] for word in action.argv if action.record["inputs"].get(word, ["dir"])[0] == "file" and not word.endswith(".py"))


def kinds(action):
    own = own_words(action)
    options = [word for word in own if word.startswith("--")]
    cell = re.split("//", action.record["identity"])[0]
    found = {(program_of(action)[0], own[0] if not own[0].startswith("--") else "", cell, tuple(sorted(set(options))), options.count("--item") > 1, options.count("--test") > 1)}
    for sha, size in action.record["outputs"].values():
        data = action.blob(sha, size)
        found |= {(program_of(action)[0],) + pair for pair in shown(json.loads(data), set())} if data.startswith(b"{") else set()
    return found


def chosen(options):
    """The actions to take. None in which a test ran into its limit: a stand-in would have to wait as long."""
    every = [actions.Action(options, name[:-5]) for name in sorted(os.listdir(os.path.join(options.store, "actions")))]
    known = set()
    for action in sorted(filter(program_of, every), key=lambda action: (weight(action), action.digest)):
        new = kinds(action) - known
        if new and (program_of(action)[0], "rc", -9) not in kinds(action):
            known |= new
            yield action


def sha256(path):
    with open(path, "rb") as file:
        return hashlib.sha256(file.read()).hexdigest()


def answer(tree, directory, program, *words):
    """The `programs/real` of these cases: run the real PROGRAM in TREE, and write its answer to DIRECTORY.

    Without address randomization, so that clang's syntax trees and what a mutant reads from memory it never wrote repeat."""
    case = os.getcwd()
    key = open(program, "rb").read().splitlines()[-1].decode()
    target = words[[index for index, word in enumerate(words) if word in ("-o", "--out")][-1] + 1] if {"-o", "--out"} & set(words) else None
    for word in words:
        if os.path.isfile(os.path.join(case, word)) and not os.path.exists(os.path.join(tree, word)):   # a mutant that the tool wrote
            shutil.copy(os.path.join(case, word), os.path.join(tree, word))
    linked = os.path.join(tree, "linked-" + key[2:])
    done = subprocess.run(["setarch", "-R", linked if os.path.exists(linked) else program, *words], cwd=tree, stdin=subprocess.DEVNULL, capture_output=True, check=False)
    assert done.returncode >= 0, (program, words, done.returncode)
    for stream, data in (("stdout", done.stdout), ("stderr", done.stderr)):
        if data:
            case_form.write(os.path.join(directory, stream), data)
    case_form.write(os.path.join(directory, "exit"), "%d\n" % done.returncode)
    written = os.path.join(tree, target) if target else ""
    if os.path.isfile(written):
        case_form.write(os.path.join(directory, "wrote"), answered_file(tree, written, "-c" in words), os.access(written, os.X_OK))


def answered_file(tree, path, is_object):
    """What stands for a file that the real program wrote."""
    if is_object:
        return "object %s\n" % sha256(path)
    with open(path, "rb") as file:
        data = file.read()
    if not data.startswith(b"\x7fELF"):
        return data
    key = sha256(path)
    shutil.copy(path, os.path.join(tree, "linked-" + key))
    with open(case_form.STAND_IN, encoding="ascii") as file:
        return file.read().rsplit("\n", 2)[0] + "\n# %s\n" % key


def opened(action, gate, script):
    """The inputs that the Python program opens in the whole tree. It must write there what the farm wrote."""
    code, stderr, outputs, _ = action.run([sys.executable, "-I", "-B", "-c", actions.WATCH, os.path.join(gate, script)])
    if (code, outputs) != (action.record["exit"], action.expected()):
        raise SystemExit("%s: Python does not repeat the farm: %r %r" % (action.digest, code, stderr[-500:]))
    names = {ast.literal_eval(line[7:].decode()) for line in stderr.splitlines() if line.startswith(b"opened ")}
    return {name for name in names if action.record["inputs"].get(os.path.normpath(name), ["dir"])[0] == "file" and not name.endswith(".py")}


def add_case(collection, name, action, gate, program, script):
    words = ["unread" if word.endswith("/cscan.py") else word for word in action.argv]
    tail = words[words.index("--") + 1:] if "--" in words else []
    files = opened(action, gate, script) | {word[1:] for word in words if word.startswith("@") and word[1:] in action.record["inputs"]}
    directories = {os.path.dirname(path) for path in action.record["outputs"]}
    directory = collection.add(name, case_form.run_text(program, words, {**action.record["env"], "TMPDIR": "@WORK@/tmp"}, directories, before=(case_form.FARM,)))
    for path in files:
        with open(os.path.join(action.root, path), "rb") as file:
            case_form.write(os.path.join(directory, "case", path), file.read())
    if tail:
        with open(case_form.STAND_IN, "rb") as file:
            case_form.write(os.path.join(directory, "case", tail[0]), file.read(), True)
        case_form.write(os.path.join(directory, "programs", "real"), REAL % (sys.executable, HERE, {name: value for name, value in os.environ.items() if name == "LD_LIBRARY_PATH"}, action.root), True)


def farm_and_case(action, files):
    """The outputs of the farm and those of the case: of an object its SHA-256, and of a compiler's answer its status."""
    objects = {path for path in files if path in action.record["outputs"] and files[path].startswith(b"object ")}
    farm = {path: hashlib.sha256(action.blob(*entry)).hexdigest() for path, entry in action.record["outputs"].items()}
    case = {path: files[path].split()[1].decode() if path in objects else hashlib.sha256(files.get(path, b"missing")).hexdigest() for path in farm}
    for path in farm if objects else ():
        if path.endswith(".json"):
            farm[path], case[path] = [json.loads(data)["status"] for data in (action.blob(*action.record["outputs"][path]), files[path])]
    return farm, case


def main(gate, out, store):
    options = types.SimpleNamespace(store=store, work=tempfile.mkdtemp(prefix="actions-"))
    collection = case_form.Collection(gate, None)
    taken = list(chosen(options))
    for action in taken:
        program, script = program_of(action)
        action.lay_out()
        add_case(collection, "%s-%s" % (program, action.digest[:12]), action, gate, program, script)
        print(program, action.digest[:12], action.record["identity"], weight(action), flush=True)
    collection.record()
    for name, action in zip(collection.names, taken):
        case_form.same(name, "exit", 0, int(collection.after(name, "exit")))
        case_form.same(name, "outputs", *farm_and_case(action, collection.files("after", name)))
    collection.close(out, "action")
    shutil.rmtree(options.work)


if __name__ == "__main__":
    main(*map(os.path.abspath, sys.argv[1:]))
