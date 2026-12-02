"""Random inputs of `mutate/gen.py` and `mutate/tool.py` for `tool_fuzz.py`: real clang ASTs and their sources, changed."""

import copy
import json
import os

from tool_cases import pack
from tool_harvest_mutate import OUT, gen_args
from tool_written_mutate import COMPILER, LINKER, RESULTS, collect_files

FIXTURES = ("data/gen_sample", "fixtures/mutate/asm_label", "fixtures/mutate/attributes", "fixtures/mutate/literals", "fixtures/mutate/macros",
            "fixtures/mutate/records", "fixtures/mutate/shapes")
KINDS = ("BinaryOperator CompoundAssignOperator ConditionalOperator UnaryOperator IntegerLiteral StringLiteral CharacterLiteral DeclRefExpr ReturnStmt IfStmt "
         "WhileStmt DoStmt ForStmt CompoundStmt CallExpr ParenExpr ImplicitCastExpr CStyleCastExpr ConstantExpr StmtExpr VarDecl FunctionDecl ParmVarDecl "
         "EnumDecl EnumConstantDecl TypedefDecl RecordType ComplexType TypedefType ElaboratedType GCCAsmStmt AsmLabelAttr FieldDecl InitListExpr").split()
OPCODES = "< <= > >= == != + - * / % << >> & | ^ && || = , ! ~ ++ -- += -= *= /= %= <<= >>= &= |= ^=".split()
TYPES = ["int", "void", "T", "struct s", "union u", "struct s *", "int[3]", "_Complex double", "int (void)", "struct s (int)", "T (int)", "void (void)",
         "pair_t (int)", "const T (void)", "int (*(void))(int)", "", "é (void)"]
FILES = ["", "<built-in>", "<scratch space>", "sysinc/sys.h", "./inc/prod.h", "inc/prod.h", "other.c", "/abs/x.h", "buck-out/v2/art/gate/a/b.h", "sysinc", "../up.h"]
NAMES = ["a", "f", "", "é", "ж", "it's", "T", "record", "complex", "other"]
TOKENS = [b"/*", b"*/", b"//", b"\n", b"\\\n", b'"', b"'", b"\\", b"(", b")", b"[", b"]", b"{", b"}", b";", b" ", b"\t", b"\0", b"\xe9", b"+", b"<", b"0x", b"1", b"a", b"!"]
WORDS = {"opcode": OPCODES, "qualType": TYPES, "desugaredQualType": TYPES, "file": FILES, "name": NAMES, "kind": KINDS, "value": ["0", "1"]}
LOADED = {}
ODD = [None, True, False, 0, 1, -1, 1.0, 1.5, 10 ** 30, -10 ** 30, 2 ** 63, "", "x", "killed_by", [], {}, ["killed_by"]]
COUNTS = ["0", "1", "2", "-1", "x", "1_0", "\u0661", "\uff10", " 1", "\u20031\u00a0", "\x1c1", "\u00b2", "9" * 25]


def load(gate, name):
    if name not in LOADED:
        base = os.path.join(gate, "gate/tests", name)
        with open(base + ".c", "rb") as source, open(base + ".ast.json", encoding="utf-8") as tree:
            LOADED[name] = source.read(), tree.read()
    return LOADED[name][0], json.loads(LOADED[name][1])


def objects(value, found):
    if isinstance(value, dict):
        found.append(value)
        value = list(value.values())
    for item in value if isinstance(value, list) else ():
        objects(item, found)
    return found


def change_member(rng, node, size):
    key = rng.choice(list(node))
    value = node[key]
    if key in ("offset", "tokLen") and isinstance(value, int):
        node[key] = rng.choice([0, 1, size, size + 1, max(0, value + rng.choice([-3, -2, -1, 1, 2, 3])), rng.randrange(size + 1)])
    elif key in WORDS:
        node[key] = rng.choice(WORDS[key])
    elif key in ("spellingLoc", "expansionLoc") and isinstance(value, dict) and rng.random() < 0.5:
        node[key] = copy.deepcopy(rng.choice([{}, {"offset": rng.randrange(size + 1), "tokLen": 1}, dict(value, file=rng.choice(FILES))]))
    elif isinstance(value, bool):
        node[key] = not value
    elif key not in ("begin", "end"):
        del node[key]


def change_tree(rng, found, size, odd):
    node = rng.choice(found)
    if node and rng.random() < odd:
        node[rng.choice(list(node))] = copy.deepcopy(rng.choice([None, True, False, 0, -1, 1.5, 10 ** 30, "", "x", [], [1], ["x"], {}, {"kind": 1}]))
        return
    inner = node.get("inner")
    if inner and isinstance(inner, list) and rng.random() < 0.5:
        place = rng.randrange(len(inner))
        change = rng.randrange(4)
        if change == 0:
            del inner[place]
        elif change == 1:
            inner.insert(place, copy.deepcopy(inner[rng.randrange(len(inner))]))
        elif change == 2:
            rng.shuffle(inner)
        else:
            inner[place] = {}
    elif node:
        change_member(rng, node, size)


def change_source(rng, data):
    data = bytearray(data)
    for _ in range(rng.choice([0, 0, 0, 1, 2, 5])):
        place, token = rng.randrange(len(data) + 1), rng.choice(TOKENS)
        data[place:place + rng.choice([0, len(token)])] = token
    return bytes(data)


def gen_input(rng, gate):
    name = rng.choice(FIXTURES)
    data, tree = load(gate, name)
    main = os.path.basename(name) + ".c"
    keep = rng.choice([1, 2, 4, 100])
    if keep < 100:
        places = sorted(rng.sample(range(len(tree["inner"])), min(len(tree["inner"]), keep)))
        tree["inner"] = [tree["inner"][place] for place in places]
        if rng.random() < 0.9:
            tree["inner"].insert(0, {"kind": "Start", "loc": {"file": main, "offset": 0, "tokLen": 1}})
    found = objects(tree, [])
    odd = rng.choice([0, 0, 0, 0.5])
    for _ in range(rng.choice([0, 1, 1, 2, 3, 10, 40])):
        change_tree(rng, found, len(data), odd)
    roots = rng.choice([["sysinc"], ["sysinc"], [], ["sysinc", "inc", "./inc"]])
    text = json.dumps(tree).encode("utf-8")
    text = text.replace(b'"./inc/prod.h"', b'"inc/prod.h"') if rng.random() < 0.5 else text
    return gen_args(main, roots), {main: pack(change_source(rng, data)), "ast.json": pack(text), os.path.dirname(OUT) + "/": None}


def results_text(rng):
    lines = [rng.choice(RESULTS) for _ in range(rng.randrange(6))]
    text = bytearray(rng.choice(["\n", "\n", "\r\n", ""]).join(lines).encode("utf-8"))
    while text and rng.random() < 0.5:
        place = rng.randrange(len(text))
        text[place:place + rng.randrange(3)] = rng.choice([b"", b"\n", b'"', b"{", b"}", b"\xff", b"\xc3", b"\\", b"0x1", b",", b":", b"9", b"\\u00e9"])
    return bytes(text)


def run_input(rng):
    script = "#!/bin/sh\ncp results \"$4\"\nexit %d\n" % rng.choice([0, 1, 1, 2, 77])
    prior = {"runs": {name: {"rc": rng.choice([0, 1]), "timed_out": rng.random() < 0.1, "results": results_text(rng).decode("utf-8", "replace")} for name in "ab"}}
    if rng.random() < 0.3:
        holder = rng.choice([prior["runs"], prior["runs"]["a"], prior["runs"]["b"]])
        holder[rng.choice(list(holder) + ["killed_by"])] = rng.choice(ODD)
    files = {"ld": LINKER, "bin": script, "results": pack(results_text(rng)), "m": "", "prior": pack(json.dumps(prior).encode())}
    if rng.random() < 0.5:
        return ["linkrun", "--out", "o.json", "--", "./ld", "bin"], files
    args = ["--stop-on", rng.choice(["assert", "assert", "never"])] if rng.random() < 0.5 else []
    for name in rng.sample("xyz", rng.randrange(1, 4)):
        args += ["--test", name, "1", "bin"]
    for number in range(rng.randrange(1, 3)):
        args += ["--item", "1", "%d.json" % number, "m"] + rng.choice([[], ["--prior", "prior"]])
    if rng.random() < 0.3:
        place = rng.randrange(len(args))
        args[place:place + rng.randrange(2)] = [rng.choice(["--test", "--item", "--prior", "--baseline"] + COUNTS)]
    return ["linkrun-batch"] + args + ["--", "./ld", "@TEST_OBJECTS@", "@MUTANT_OBJECTS@"], files


def compile_input(rng):
    data = bytes(rng.choice(b"ab(){};+ \n\xe9") for _ in range(rng.randrange(40)))
    begin = rng.randrange(len(data) + 2)
    end = rng.choice([begin, begin + 1, begin + 5, 0])
    if rng.random() < 0.2:
        begin, end = rng.choice([begin, -begin]), rng.choice([end, end - len(data), None, True, 2 ** 64, -2 ** 64])
    spec = {"begin": begin, "end": end, "original": data[begin:end].decode("latin-1"), "replacement": rng.choice(["", "x", "BAD", "é", "ж", "BADж"])}
    if rng.random() < 0.15:
        change = rng.choice(list(spec))
        spec[change] = rng.choice(ODD)
        if rng.random() < 0.2:
            del spec[change]
    noise = bytes(rng.choice(b"\x1b[0;1m/mf.c: \n\xe9\xff") for _ in range(rng.choice([5, 50, 700])))
    files = {"f.c": pack(data), "spec.json": json.dumps(spec), "m/": None, "noise": pack(noise), "cc": COMPILER.replace("exit 1", "cat noise >&2; exit %d" % rng.choice([1, 1, 1, 2]))}
    args = ["compile", "--spec", "spec.json", "--src", "f.c", "--src-out", rng.choice(["m/f.c", "g.c", "./m//f.c"]), "--obj", "f.o", "--info", "f.json"]
    return args + rng.choice([[], [], ["--strict"], ["--lenient"]]) + ["--", "./cc"], files


def collect_input(rng):
    files = collect_files()
    for _ in range(rng.randrange(4)):
        holder = rng.choice([each for each in objects(list(files.values()), []) if each])
        key = rng.choice(list(holder))
        if rng.random() < 0.5:
            del holder[key]
        elif rng.random() < 0.3 and key not in ("gen", "baseline", "baseline_o0", "original", "info", "o0", "t"):
            holder[key] = rng.choice([value for value in ODD if value not in ("x", "killed_by", ["killed_by"])])
        elif isinstance(holder[key], str):
            holder[key] = rng.choice(["info.json", "gen.json", "none", "m1", "é"])
        elif isinstance(holder[key], list):
            holder[key] = holder[key] * 2
    return ["collect", "--manifest", "manifest", "--out", "o.json"], {path: pack(json.dumps(value).encode()) for path, value in files.items()}


def tool_input(rng, gate):
    maker = rng.choice([run_input, run_input, compile_input, collect_input])
    return maker(rng)


MAKERS = {"mutate_gen": gen_input, "mutate_tool": tool_input}
