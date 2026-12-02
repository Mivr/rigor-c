"""Written cases of `mutate/gen.py` and `mutate/tool.py` (see `tool_written.py`)."""

import json
import os

from tool_cases import CSCAN, pack

OUT = "buck-out/v2/art/product/gen/o.json"
GEN = ["--src", "a.c", "--out", OUT, "--cscan", CSCAN, "--product-cell", "product", "--product-root", "."]
AST = ["--ast", "ast.json"]
DEEPEST = 5000


def case(name, args, files=None):
    return {"name": name, "args": args, "files": files or {}}


def where(begin, end):
    return {"begin": {"offset": begin, "tokLen": 1}, "end": {"offset": end - 1, "tokLen": 1}}


def node(kind, begin, end, *inner, **members):
    return dict(members, kind=kind, range=where(begin, end), inner=list(inner))


def function(name, begin, end, *inner, qual="int (int)", **members):
    location = {"offset": begin, "file": "a.c", "tokLen": 1}
    return dict(members, kind="FunctionDecl", name=name, loc=location, range=where(begin, end), type={"qualType": qual},
                inner=list(inner))


def gen_case(name, source, inner, extra=(), **files):
    document = inner if isinstance(inner, bytes) else json.dumps({"kind": "TranslationUnitDecl", "inner": inner}).encode()
    data = {"a.c": pack(source), "ast.json": pack(document), os.path.dirname(OUT) + "/": None}
    return case(name, GEN + AST + list(extra), dict(data, **files))


def expression_case(name, text, kind, **members):
    """`int f(void) { x(TEXT); }`, TEXT being one node of KIND."""
    source = b"int f(void) { x(" + text + b"); }\n"
    begin, stop = 16, 16 + len(text)
    leaf = {"kind": kind, "range": {"begin": {"offset": begin, "tokLen": 1}, "end": {"offset": begin, "tokLen": len(text)}}}
    call = node("CallExpr", 14, stop + 1, dict(leaf, **members))
    return gen_case(name, source, [function("f", 0, stop + 4, node("CompoundStmt", 12, stop + 4, call))])


def literal_cases():
    integers = ["0", "1", "2", "9", "99", "1099", "00", "07", "010", "0u", "1UL", "1uLl", "0x0", "0x1", "0X9", "0xf", "0xFF", "0x00ff", "0xaFu",
                "0x", "0xg", "0b1", "1.0", "1'000", "4294967295u", "18446744073709551615", "1z", "", "-1", "9" * 60, "0x" + "f" * 60]
    strings = ['""', '"a"', '"ab"', '"z"', '"}"', '"~"', '"!"', '"#"', '"["', '"]"', '"\\n"', '"\x7f"', '"\xff"', '"\x00b"', 'L"a"', '"a', 'a"', '"""']
    characters = ["'a'", "L'x'", "'\\''", "'\xe9'", "'", "a'", "''", "'a"]
    found = [expression_case("integer-%s" % text[:20], text.encode("latin-1"), "IntegerLiteral", value="0") for text in integers]
    found += [expression_case("string-%d" % index, text.encode("latin-1"), "StringLiteral") for index, text in enumerate(strings)]
    return found + [expression_case("character-%d" % index, text.encode("latin-1"), "CharacterLiteral") for index, text in enumerate(characters)]


def enumerator(name, identity):
    return {"kind": "EnumConstantDecl", "name": name, "id": identity}


def enum_cases():
    def make(name, members, target):
        source = b"int f(void) { x(RED); }\n"
        use = dict(node("DeclRefExpr", 16, 19), referencedDecl=target)
        use["range"]["end"]["offset"], use["range"]["end"]["tokLen"] = 16, 3
        body = node("CompoundStmt", 12, 23, node("CallExpr", 14, 20, use))
        return gen_case(name, source, [{"kind": "EnumDecl", "inner": members}, function("f", 0, 23, body)])
    two = [enumerator("RED", "0x1"), enumerator("BLUE", "0x2")]
    return [make("enum-next", two, enumerator("RED", "0x1")), make("enum-wraps", two, enumerator("BLUE", "0x2")),
            make("enum-unknown", two, enumerator("RED", "0x3")), make("enum-alone", two[:1], enumerator("RED", "0x1")),
            make("enum-not-a-constant", two, {"kind": "VarDecl", "id": "0x1"}), make("enum-no-target", two, {}),
            make("enum-nameless", [two[0], {"kind": "EnumConstantDecl", "id": "0x2"}], enumerator("RED", "0x1")),
            make("enum-name-twice", two + [enumerator("GREEN", "0x1")], enumerator("RED", "0x1")),
            make("enum-name-in-latin-1", [two[0], enumerator("\xe9", "0x2")], enumerator("RED", "0x1")),
            make("enum-name-beyond-latin-1", [two[0], enumerator("\u0436", "0x2")], enumerator("RED", "0x1"))]


RETURN_TYPES = ["int (void)", "void (void)", "struct s (int)", "union u (int)", "struct s *(int)", "const struct s (void)", "T (void)", "U (void)",
                "V (void)", "Loop (void)", "C (void)", "_Complex double (void)", "COMPLEX (void)", "int (*(void))(int)", "int", "", ")", "(void)",
                "  static  inline int (int)  ", "const T (void)", "constant (void)", "T const (void)", "T\u00a0\u2003x (int)", "\xe9 (void)",
                "x\xe9const (void)", "other (void)", "unsigned long (int (*)(int), ...)", "int (void) const", "T\tU (int)"]


def typedef(name, *inner):
    return {"kind": "TypedefDecl", "name": name, "inner": list(inner)}


def typedefs():
    def alias(name):
        return {"kind": "TypedefType", "decl": {"name": name}}
    record = {"kind": "ElaboratedType", "inner": [{"kind": "RecordType"}]}
    return [typedef("T", record), typedef("U", alias("T")), typedef("V", {"kind": "ParenType", "inner": [alias("U")]}),
            typedef("Loop", alias("Loop")), typedef("C", {"kind": "ComplexType"}), typedef("W", {"kind": "BuiltinType"}), typedef("Bare"),
            typedef("other", record), typedef("Nameless", {"kind": "TypedefType", "decl": {}})]


def returned(name, text, qual, **members):
    source = b"T f(int a) { return " + text + b"; }\n"
    stop = 20 + len(text)
    value = dict({"kind": "DeclRefExpr", "range": {"begin": {"offset": 20, "tokLen": 1}, "end": {"offset": 20, "tokLen": len(text)}}}, **members)
    body = node("CompoundStmt", 11, stop + 3, node("ReturnStmt", 13, stop, value))
    parameter = {"kind": "ParmVarDecl", "name": "a"}
    return gen_case(name, source, typedefs() + [function("f", 0, stop + 3, parameter, {"kind": "ParmVarDecl"}, body, qual=qual)])


def return_cases():
    found = [returned("return-type-%d" % index, b"x", qual, type={"qualType": "int"}) for index, qual in enumerate(RETURN_TYPES)]
    values = ["(T){0}", "(T) { 0 }", "( T ){}", "(T){1}", "(T){0,}", "(T)\xa0{0}", "(T){0} ", "0", "00"]
    found += [returned("return-record-%d" % index, text.encode("latin-1"), "T (int)", type={"qualType": "T"}) for index, text in enumerate(values)]
    types = [{"qualType": "int"}, {"qualType": "T", "desugaredQualType": "struct s"}, {"qualType": "void"}, {"qualType": "V", "desugaredQualType": "void"},
             {"qualType": "_Complex float"}, {}, {"desugaredQualType": "int"}, {"qualType": "union u"}, {"qualType": "\u0436"}]
    found += [returned("return-value-type-%d" % index, b"x", "int (int)", type=each) for index, each in enumerate(types)]
    zero = {"kind": "IntegerLiteral", "value": "0"}
    return found + [returned("return-zero-literal", b"0", "int (int)", kind="IntegerLiteral", value="0", type={"qualType": "int"}),
                    returned("return-false", b"false", "int (int)", kind="ParenExpr", inner=[zero], type={"qualType": "int"}),
                    returned("return-empty-cast", b"x", "int (int)", kind="CStyleCastExpr", inner=[], type={"qualType": "int"})]


SOURCE = b"int f(int a) { return a + 1; }\n"


def plain_ast(**members):
    left, right = node("DeclRefExpr", 22, 23, type={"qualType": "int"}), node("IntegerLiteral", 26, 27, value="1", type={"qualType": "int"})
    value = node("BinaryOperator", 22, 27, left, right, opcode="+", type={"qualType": "int"})
    body = node("CompoundStmt", 13, 30, node("ReturnStmt", 15, 27, value))
    return [function("f", 0, 30, {"kind": "ParmVarDecl", "name": "a"}, body, **members)]


def document(inner):
    return json.dumps({"kind": "TranslationUnitDecl", "inner": inner}).encode()


def accounting_cases():
    body = plain_ast()[0]["inner"][1]
    twice = function("f", 0, 30, body, body)
    header = function("h", 0, 30, body)
    header["loc"] = {"offset": 0, "file": "inc/p.h", "tokLen": 1}
    gate_header = dict(header, loc={"offset": 0, "file": "/elsewhere/p.h", "tokLen": 1})
    in_macro = dict(plain_ast()[0], loc={"spellingLoc": {"offset": 3, "file": "a.c", "tokLen": 1}, "expansionLoc": {"offset": 9, "tokLen": 2}})
    nested = {"kind": "Other", "extra": function("g", 0, 30, body), "inner": []}
    return [gen_case("two-bodies", SOURCE, [twice]), gen_case("two-bodies-quoted", SOURCE, [dict(twice, name="it's \u0436\n")]),
            gen_case("function-the-walker-does-not-reach", SOURCE, plain_ast() + [nested]),
            gen_case("toolchain-function-the-walker-does-not-reach", SOURCE,
                     plain_ast() + [dict(nested, extra=dict(header, loc={"file": "sys/x.h"}))], ["--system-root", "sys"]),
            gen_case("implicit", SOURCE, plain_ast(isImplicit=True)), gen_case("not-implicit", SOURCE, plain_ast(isImplicit=False)),
            gen_case("header-function", SOURCE, plain_ast() + [header]), gen_case("header-elsewhere", SOURCE, plain_ast() + [gate_header]),
            gen_case("header-of-the-toolchain", SOURCE, plain_ast() + [header], ["--system-root", "sys", "--system-root", "inc"]),
            gen_case("macro-function", SOURCE, [in_macro]), gen_case("nameless-function", SOURCE, [function("", 0, 30, body)]),
            gen_case("function-name-in-latin-1", SOURCE, plain_ast()[:0] + [dict(plain_ast()[0], name="\xe9")]),
            gen_case("function-name-beyond-latin-1", SOURCE, [dict(plain_ast()[0], name="\u0436\u0436")]),
            gen_case("parameter-beyond-latin-1", SOURCE, [function("f", 0, 30, {"kind": "ParmVarDecl", "name": "\U0001f600"}, body)])]


def document_cases():
    good = document(plain_ast())
    deep = b'{"inner":[' * DEEPEST + b'{}' + b"]}" * DEEPEST
    found = [gen_case("ast-" + name, SOURCE, data) for name, data in (
        ("with-a-mark", b"\xef\xbb\xbf" + good), ("with-two-marks", b"\xef\xbb\xbf" * 2 + good), ("empty", b""), ("cut", good[:-5]), ("list", b"[]"), ("number", b"1"), ("null", b"null"), ("no-inner", b"{}"),
        ("not-utf-8", b'{"\xff":1}'), ("too-deep", deep), ("key-twice", good.replace(b'"opcode": "+"', b'"opcode": "-", "opcode": "+"')),
        ("other-file", good.replace(b"a.c", b"b.c")))]
    blank = [gen_case("blank-source-%d" % index, data, b'{"inner":[]}') for index, data in enumerate((b"", b" \n\t\r\f\v", b"\x00", b"\xa0", b"\x1c"))]
    return found + blank


def clang(script):
    return {"a.c": pack(SOURCE), "ast.json": pack(document(plain_ast())), "clang": "#!/bin/sh\n" + script, os.path.dirname(OUT) + "/": None}


def gen_command_cases():
    files, run = clang("cat ast.json\n"), GEN + ["--", "./clang"]
    without = {name: files[name] for name in files if name != "a.c"}
    scripts = [("works", "cat ast.json\n"), ("fails", "echo bad >&2; cat ast.json; exit 3\n"), ("dies", "kill -9 $$\n"), ("warns", "echo hm >&2; cat ast.json\n"),
               ("silent", "exit 0\n"), ("takes-arguments", "[ \"$1$2\" = \"-x--\" ] && cat ast.json\n")]
    found = [case("clang-" + name, run + (["-x", "--"] if name == "takes-arguments" else []), clang(script)) for name, script in scripts]
    found += [case("gen-" + name, args, data) for name, args, data in (
        ("no-arguments", [], {}), ("ast-and-command", GEN + AST + ["--", "./clang"], files), ("neither", GEN, files), ("empty-command", GEN + ["--"], files),
        ("empty-ast-name", GEN + ["--ast", "", "--", "./clang"], files), ("command-missing", GEN + ["--", "no-such-clang"], files),
        ("command-not-executable", GEN + ["--", "./a.c"], files), ("source-missing", run, without), ("ast-missing", GEN + ["--ast", "none"], files),
        ("unknown-option", GEN + AST + ["--nope"], files), ("out-of-no-tree", GEN + AST + ["--out", "o.json"], files),
        ("out-absolute", GEN + AST + ["--out", "/buck-out/v2/gen/x/o"], files), ("out-climbs", GEN + AST + ["--out", "buck-out/v2/gen/../../o"], files),
        ("out-directory-missing", GEN + AST + ["--out", "buck-out/v2/gen/none/o"], files), ("cell-root-elsewhere", GEN + AST + ["--product-root", "x"], files),
        ("cell-root-nested", GEN + AST + ["--product-root", "product"], files), ("cell-empty", GEN + AST + ["--product-cell", ""], files),
        ("name-not-utf-8", GEN + AST + ["--src", "a\udcff.c"], files))]
    return found


def gen_cases():
    return literal_cases() + enum_cases() + return_cases() + accounting_cases() + document_cases() + gen_command_cases()


COMPILER = "#!/bin/sh\n" + "if grep -q BAD \"$2\"; then printf '\\033[1m%s:1:\\033[0m error: bad\\n' \"$2\" >&2; exit 1; fi\ncp \"$2\" \"$4\"\n"
LINKER = "#!/bin/sh\nfor a in \"$@\"; do last=$a; done\ncp \"$1\" \"$last\"; chmod +x \"$last\"\n"
COMPILE = ["compile", "--spec", "spec.json", "--src", "f.c", "--src-out", "m/f.c", "--obj", "f.o", "--info", "f.json"]
BATCH = ["compile-batch", "--specs", "specs.json", "--item", "f.c", "m1", "1.o", "1.json", "--item", "f.c", "m2", "2.o", "2.json"]


def compile_files(spec, compiler=COMPILER):
    return {"f.c": "int f = 1 + 1;\n", "cc": compiler, "m/": None, "spec.json": json.dumps(spec)}


def spec_of(**changes):
    return dict({"begin": 8, "end": 13, "original": "1 + 1", "replacement": "1 - 1"}, **changes)


def without(spec, key):
    return {name: value for name, value in spec.items() if name != key}


def compile_cases():
    noisy = "#!/bin/sh\nprintf '%s\\n' '" + "\\377\xe9 x\x1b[0;1mred\x1b[m\x1b[zz" * 40 + "' >&2\nexit 1\n"
    specs = [("ok", spec_of()), ("bad", spec_of(replacement="BAD")), ("stale", spec_of(original="1 - 1")), ("beyond", spec_of(begin=90, end=99, original="")),
             ("at-the-end", spec_of(begin=15, end=15, original="", replacement=";\n")), ("backwards", spec_of(begin=13, end=8, original="")),
             ("latin-1", spec_of(replacement="\xe9")), ("beyond-latin-1", spec_of(replacement="a\u0436\u0436b")), ("original-beyond", spec_of(original="\u0436")),
             ("no-begin", without(spec_of(), "begin")), ("no-original", without(spec_of(), "original")), ("no-replacement", without(spec_of(), "replacement")),
             ("list", []), ("from-the-end", spec_of(begin=-7, end=-2)), ("negative-beyond", spec_of(begin=-99, end=0, original="")),
             ("huge-offsets", spec_of(begin=10 ** 30, end=2 ** 63, original="", replacement="\n")), ("huge-negative", spec_of(begin=-10 ** 30, end=-2 ** 63, original="")),
             ("huge-stale", spec_of(begin=-10 ** 30, end=10 ** 30)), ("boolean-offsets", spec_of(begin=False, end=True, original="i", replacement="I")),
             ("boolean-stale", spec_of(begin=False, end=True)), ("null-offsets", spec_of(begin=None, end=None, original="int f = 1 + 1;\n", replacement="/**/")),
             ("null-stale", spec_of(begin=None)), ("null-end-stale", spec_of(end=None)), ("float-offset", spec_of(begin=8.0)), ("text-offset", spec_of(end="9")),
             ("original-number", spec_of(original=1)), ("original-null", spec_of(original=None)), ("replacement-list", spec_of(replacement=[]))]
    run = COMPILE + ["--", "./cc"]
    found = [case("compile-" + name, run, compile_files(spec)) for name, spec in specs]
    scripts = [("crash", "kill -9 $$"), ("status-2", "echo no >&2; exit 2"), ("no-object", "exit 0"), ("removes-nothing", "echo '/a/b/m/f.c m/ / mm/' >&2; exit 1")]
    found += [case("compiler-" + name, run, compile_files(spec_of(), "#!/bin/sh\n" + script + "\n")) for name, script in scripts]
    found += [case("compiler-noisy", run, compile_files(spec_of(), noisy)), case("compile-strict", COMPILE + ["--strict", "--", "./cc"], compile_files(spec_of(replacement="BAD"))),
              case("compile-strict-then-lenient", COMPILE + ["--strict", "--lenient", "--", "./cc"], compile_files(spec_of(replacement="BAD"))),
              case("compile-lenient-then-strict", COMPILE + ["--lenient", "--strict", "--", "./cc"], compile_files(spec_of(replacement="BAD"))),
              case("compile-no-separator", COMPILE, compile_files(spec_of())), case("compile-no-command", COMPILE + ["--"], compile_files(spec_of())),
              case("compile-command-missing", COMPILE + ["--", "no-such-cc"], compile_files(spec_of())),
              case("compile-source-in-no-directory", COMPILE + ["--src-out", "g.c", "--", "./cc"], compile_files(spec_of(replacement="BAD / BAD"))),
              case("compile-source-missing", COMPILE + ["--src", "none", "--", "./cc"], compile_files(spec_of())),
              case("compile-arguments", ["compile", "--", "./cc"], {})]
    return found + batch_cases()


def batch_cases():
    def make(name, mutants, args=(), text=None):
        files = dict(compile_files({}), **{"specs.json": text or json.dumps({"mutants": mutants})})
        return case("batch-" + name, BATCH + list(args) + ["--", "./cc"], files)
    first, second = spec_of(id="m1"), spec_of(id="m2", replacement="BAD")
    return [make("two", [first, second]), make("strict", [first, second], ["--strict"]), make("unknown", [first]), make("twice", [first, second, spec_of(id="m1", replacement="3")]),
            make("no-id", [first, spec_of()]), make("no-mutants", [], text="{}"), make("not-json", [], text="{"), make("with-a-mark", [], text="\ufeff" + json.dumps({"mutants": [first, second]})), make("with-two-marks", [], text="\ufeff\ufeff{}"), make("stale", [first, spec_of(id="m2", original="x")]),
            make("ids-of-other-types", [first, spec_of(id=1), spec_of(id=None), spec_of(id=1.5), second]), make("id-list", [first, spec_of(id=[]), second]),
            make("id-object", [first, spec_of(id={}), second]),
            case("batch-no-items", ["compile-batch", "--specs", "specs.json", "--", "./cc"], {"specs.json": '{"mutants":[]}'}),
            case("batch-short-item", ["compile-batch", "--specs", "specs.json", "--item", "a", "b", "c", "--", "./cc"], {})]


def run_files(script, **files):
    return dict({"ld": LINKER, "bin": "#!/bin/sh\n" + script}, **files)


def linkrun(name, script, args=(), **files):
    return case("run-" + name, ["linkrun", "--out", "o.json"] + list(args) + ["--", "./ld", "bin"], run_files(script, **files))


RESULTS = ['{"id":"a","asserts":7,"status":"pass","reason":""}', '{"id":"a","asserts":true,"reason":"1"}', '{"id":"a","asserts":-3,"reason":"line 12"}',
           '{"id":"a","asserts":0,"reason":"0x1F 0x 0xg 00 12ab34"}', '{"asserts":5}', '{"id":null,"asserts":5,"reason":5}', '{"id":"a","asserts":1.5,"reason":"9"}',
           '{"id":"a","asserts":99999999999999999999999,"reason":"9"}', '{"id":"a","asserts":-99999999999999999999999,"reason":"9"}',
           '{"id":"a","asserts":1,"reason":"1 of 2 checks failed; first: x"}', '{"id":"a","asserts":1,"reason":"1 of 2 checks failed; first:x"}',
           '{"id":"a","asserts":1,"reason":" 1 of 2 checks failed; first: "}', '{"id":"a","asserts":1,"reason":"\\u0661 \\ud800 \\ud83d\\ude00 3"}',
           "[]", "[1,2", "1", "NaN", "-Infinity", "1e999", '"x"', "nothing", " ", "\t{}\r", '{"a":1,"a":2}', '{"b":1.0,"a":1e-7,"c":0.1}', "{} {}", "\xe9", '{"\xe9":"\u2028"}',
           '{"n":' + "9" * 4301 + "}", "\ufeff{}", "[" * 3000 + "]" * 3000]


def run_cases():
    everything = "\n".join(RESULTS) + "\n\n\n{}"
    found = [linkrun("results", 'cp results "$4"\n', results=pack(everything.encode())), linkrun("results-not-utf-8", 'printf "\\377\\n{\\"a\\":\\"\\303\\"}\\n" > "$4"\n'),
             linkrun("results-too-deep", 'cp results "$4"\n', results=pack(b"[" * 20000)), linkrun("no-results", "exit 0\n"), linkrun("empty-results", ': > "$4"\n'),
             linkrun("results-are-a-directory", 'mkdir "$4"; mkdir -p "$4/a/b"; echo x > "$4/a/c"; chmod 000 "$4/a"\n'), linkrun("results-are-a-link", 'ln -s "$PWD/results" "$4"\n', results="{}\n"),
             linkrun("leaves-read-only-files", 'd=$(dirname "$4"); mkdir "$d/x"; echo y > "$d/x/y"; chmod 500 "$d/x"\n'),
             linkrun("arguments", 'echo "[\\"$1\\",\\"$2\\",\\"$3\\",$#]" > "$4"\n'), linkrun("is-quiet", 'echo out; echo err >&2; cat; echo "{}" > "$4"\n'),
             linkrun("its-own-session", '[ "$(ps -o sid= -p $$ | tr -d " ")" = $$ ] && echo "[true]" > "$4"\n'),
             linkrun("inherits-no-descriptor", 'for d in 3 4 5 6 7 8 9; do [ -e /proc/$$/fd/$d ] && echo "[$d]"; done > "$4"\n'),
             linkrun("inherits-no-ignored-signal", 'kill -PIPE $$\necho "[true]" > "$4"\n'), linkrun("removes-its-scratch-directory", 'rm -rf "$(dirname "$4")"\nexit 1\n'),
             case("run-not-executable", ["linkrun", "--out", "o.json", "--", "./ld2", "bin"], {"ld2": "#!/bin/sh\necho '#!/no/such/interpreter' > \"$3\"\nexit 4\n"}),
             case("run-link-dies", ["linkrun", "--out", "o.json", "--", "./ld2"], {"ld2": "#!/bin/sh\necho why >&2\nkill -TERM $$\n"}),
             case("run-no-separator", ["linkrun", "--out", "o.json"]), case("run-no-out", ["linkrun", "--", "./ld"]), case("run-linker-missing", ["linkrun", "--out", "o", "--", "no-such-ld"])]
    return found + [linkrun("exit-%d" % status, 'echo "{}" > "$4"\nexit %d\n' % status) for status in (0, 1, 2, 139, 255)] + [linkrun("signal", "ulimit -c 0; kill -SEGV $$\n")]


COUNTS = ["\u0661", "\uff11", "\u2003\u0661\u00a0", "\x1c1", "1\x1c", "\u2003 1\n", "1_0", "0_1", "+\u0661", "\u00b2", "\u2160", "01", "1.0", "0x1", "", " ", "9" * 30, "-" + "9" * 30, "9" * 4301,
          "1\udcff"]
GROUP = ["./ld", "@TEST_OBJECTS@", "@MUTANT_OBJECTS@"]


def group_cases():
    good = ["--test", "t", "1", "bin", "--item", "1", "o.json", "m"]
    files = run_files('echo "$(dirname "$4" | grep -c mutant-)" > "$4"\nexit 1\n', m="m\n", prior='{"runs":{"a":{"rc":0,"timed_out":false,"results":""},"b":{"killed_by":"z"}}}')
    lines = [("good", good), ("no-test", good[4:]), ("no-item", good[:4]), ("stop-never", ["--stop-on", "never"] + good), ("stop-other", ["--stop-on", "x"] + good),
             ("stop-nothing", good + ["--stop-on"]), ("test-twice", good[:4] + good), ("test-short", ["--test", "t", "2", "bin"]), ("test-negative", ["--test", "t", "-1"] + good),
             ("test-count", ["--test", "t", "x", "bin"]), ("test-spaced-count", ["--test", "t", " +1 ", "bin"] + good[4:]), ("item-none", good[:4] + ["--item", "0", "o.json"]),
             ("item-short", good + ["--item", "3", "o.json", "m"]), ("unknown", good + ["it's"]), ("prior-first", ["--prior", "prior"] + good), ("prior", good + ["--prior", "prior"]),
             ("prior-twice", good + ["--prior", "prior", "--prior", "prior"]), ("prior-never", ["--stop-on", "never"] + good + ["--prior", "prior"]), ("prior-missing", good + ["--prior", "none"]),
             ("baseline-twice", ["--baseline", "1", "m", "--baseline", "1", "m"] + good), ("baseline-none", ["--baseline", "0"] + good), ("baseline", ["--baseline", "1", "m"] + good)]
    found = [case("group-" + name, ["linkrun-batch"] + args + ["--"] + GROUP, files) for name, args in lines]
    for number, count in enumerate(COUNTS):
        for flag, args in (("test", ["--test", "t", count, "bin"] + good[4:]), ("item", good[:4] + ["--item", count, "o.json", "m"]), ("baseline", ["--baseline", count, "m"] + good)):
            found.append(case("group-%s-count-%d" % (flag, number), ["linkrun-batch"] + args + ["--"] + GROUP, files))
    commands = [("no-slots", GROUP[:1]), ("no-object-slot", GROUP[:2]), ("no-test-slot", [GROUP[0], GROUP[2]]), ("slot-twice", GROUP + GROUP[1:2])]
    found += [case("group-" + name, ["linkrun-batch"] + good + ["--"] + command, files) for name, command in commands]
    priors = ['{"runs":{}}', "{}", '{"runs":[]}', '{"runs":{"a":{}}}', '{"runs":{"a":{"rc":1}}}', '{"runs":{"a":{"rc":1,"timed_out":true,"results":"x"}}}',
              '{"runs":{"a":{"rc":1,"timed_out":false,"results":null}}}', '{"runs":{"a":{"killed_by":null},"b":{"killed_by":"b"}}}',
              '{"runs":{"a":{"rc":1,"timed_out":false,"results":"!\\n{\\"reason\\":\\"1 of 1 checks failed; first: \\"}\\n"}}}',
              '{"runs":{"a":{"rc":1,"timed_out":false,"results":"{\\"status\\":\\"pass\\",\\"reason\\":\\"1 of 1 checks failed; first: \\"}\\n"}}}', "{"]
    failed = '"{\\"reason\\":\\"1 of 1 checks failed; first: \\"}"'
    priors += ['{"runs":{"a":{"rc":%s,"timed_out":%s,"results":%s}}}' % each for each in (
        ("1.0", "false", failed), ("true", "false", failed), ("1.5", "0", failed), ("1" + "0" * 30, "0", failed), ("1e400", "0", failed), ("NaN", "0", failed), ('"1"', "0", failed),
        ("null", "0", failed), ("1", "[]", failed), ("1", "0.0", failed), ("1", "-0.0", failed), ("1", "1e-300", failed), ("1", '""', failed), ("1", "0", "1"), ("1", "0", "0"), ("1", "0", '["x"]'),
        ("1", "0", "{}"))]
    priors += ['{"runs":{"a":%s}}' % text for text in ('"killed_by"', '"x"', '["killed_by"]', "[]", "1", "null", "true", "1.5", '{"killed_by":[1.0,10000000000000000000000]}', '{"killed_by":0}')]
    found += [case("group-prior-%d" % index, ["linkrun-batch"] + good + ["--prior", "prior", "--"] + GROUP, dict(files, prior=text)) for index, text in enumerate(priors)]
    hangs = run_files("if grep -q '^hang$' \"$0\"; then sleep 60 & sleep 60; fi\necho '{}' > \"$4\"\n")
    joined = "#!/bin/sh\ncat \"$1\" \"$2\" > \"$4\"; chmod +x \"$4\"\n"
    return found + [case("group-a-hang-ends-at-the-limit-of-the-baseline", ["linkrun-batch", "--baseline", "1", "base"] + good + ["--"] + GROUP,
                         dict(hangs, ld=joined, base="\n", m="hang\n", bin=hangs["bin"].replace("\nif", "\nif", 1)))]


def collect_files():
    generated = {"file": "a.c", "sha256": "s", "definitions": 1, "functions": [], "skipped": [], "hidden": [], "mutants": [{"id": "m1", "line": 3}, {"id": "m2", "compile": 1, "line": 4}]}
    manifest = {"label": "//a:a", "tests": ["t"], "baseline_runs": {"t": "run.json"},
                "sources": [{"gen": "gen.json", "baseline": "info.json", "baseline_o0": "info.json", "original": "info.json", "rel": "a.c"}],
                "mutants": {"a.c": {"m1": {"info": "info.json", "o0": "low.json", "runs": ["g0.json", "g1.json"]}, "m2": {"info": "low.json", "runs": []}}}}
    return {"manifest": manifest, "gen.json": generated, "info.json": {"status": "ok", "hash": "h"}, "low.json": {"status": "unviable", "hash": "", "detail": "d"},
            "run.json": {"rc": 0}, "g0.json": {"runs": {"t": {"rc": 0}, "u": {"rc": 1}}}, "g1.json": {"runs": {"t": {"rc": 2}}}}


def collect_cases():
    def make(name, change):
        files = collect_files()
        change(files)
        return case("collect-" + name, ["collect", "--manifest", "manifest", "--out", "o.json"], {path: json.dumps(value) for path, value in files.items()})

    def drop(path, *keys):
        def change(files):
            value = files[path]
            for key in keys[:-1]:
                value = value[key]
            del value[keys[-1]]
        return change

    found = [make("good", lambda files: None), make("no-file", lambda files: files.pop("g1.json")), make("entry-unknown", lambda files: files["manifest"]["sources"][0].update(rel="b.c")),
             make("path-with-nul", lambda files: files["manifest"]["sources"][0].update(gen="a\0b"))]
    odd = [None, True, 1, 1.5, 10 ** 30, [], ["x"], {}, "x", ""]
    for number, value in enumerate(odd):
        found += [make("rel-%d" % number, lambda files: files["manifest"]["sources"][0].update(rel=value)), make("id-%d" % number, lambda files: files["gen.json"]["mutants"][1].update(id=value)),
                  make("all-mutants-%d" % number, lambda files: files["manifest"].update(mutants=value)), make("source-mutants-%d" % number, lambda files: files["manifest"]["mutants"].update({"a.c": value})),
                  make("baseline-runs-%d" % number, lambda files: files["manifest"].update(baseline_runs=value)), make("low-%d" % number, lambda files: files.update({"low.json": value}))]
        if value not in (["x"], "x"):
            found += [make("records-%d" % number, lambda files: files["g0.json"].update(runs=value)), make("mutant-%d" % number, lambda files: files["gen.json"]["mutants"].insert(0, value))]
    found += [make("compiled-%d" % number, lambda files: files.update({"info.json": value})) for number, value in enumerate(odd)]
    found += [make("no-" + "-".join(map(str, keys)), drop("manifest", *keys)) for keys in (
        ("label",), ("tests",), ("sources",), ("mutants",), ("baseline_runs",), ("sources", 0, "gen"), ("sources", 0, "baseline_o0"), ("sources", 0, "rel"),
        ("mutants", "a.c", "m2"), ("mutants", "a.c", "m1", "info"), ("mutants", "a.c", "m1", "runs"))]
    return found + [make("no-gen-" + key, drop("gen.json", key)) for key in ("file", "hidden", "mutants")] + [make("no-low-hash", drop("low.json", "hash")), make("no-runs", drop("g0.json", "runs"))]


def tool_cases():
    return [case("no-command", []), case("unknown-command", ["link"]), case("help", ["--help"]), case("hash", ["hash", "--obj", "x", "--out", "o"], {"x": "abc"}),
            case("hash-empty", ["hash", "--obj", "x", "--out", "o"], {"x": ""}), case("hash-missing", ["hash", "--obj", "x", "--out", "o"]), case("hash-arguments", ["hash"]),
            case("hash-separator", ["hash", "--obj", "x", "--out", "o", "--", "y"], {"x": ""}), case("collect-arguments", ["collect"])
            ] + compile_cases() + run_cases() + group_cases() + collect_cases()


def perf_case(name, manifest, **files):
    """`collect-perf`: the records of the perf runs, each file lines of JSON."""
    text = manifest if isinstance(manifest, str) else json.dumps(manifest)
    return case("perf-" + name, ["collect-perf", "--manifest", "m.json", "--out", "o.json"], dict(files, **{"m.json": text}))


def perf_cases():
    entry = {"baseline": "b", "mutants": {"m2": "x", "m1": "y"}}
    one = {"label": "root//core:core", "targets": {"//core:p": entry}}
    good = {"b": '{"name": "a", "instructions": 12}\n{"name": "b", "n": 1.5}\n', "x": "", "y": '{"z": [1, null, true], "a": "\\u00e9 é"}'}
    lines = {"blank": "\n \t\n{}\n\n", "no-newline": "{}\n[]", "carriage": "{}\r\n1\r2\r\n", "space-around": " \u00a0{}\u2003 \x1c\n", "separator": "1\u20282\n",
             "form-feed": "1\x0c\n", "two-values": "{} {}\n", "broken": "{\n", "repeated-key": '{"a": 1, "a": 2}\n', "not-a-number": "NaN\n-Infinity\n",
             "big": "123456789012345678901234567890\n1e400\n", "byte-order-mark": "\ufeff{}\n", "zero-byte": "\x00\n", "deep": "[" * 900 + "]" * 900}
    found = [perf_case("good", one, **good), perf_case("no-targets", {"label": "x", "targets": {}}), perf_case("label-of-any-kind", {"label": [1], "targets": {}})]
    found += [perf_case("lines-" + name, one, **dict(good, x=text)) for name, text in lines.items()]
    found += [perf_case("bad-utf-8", one, **dict(good, x=pack(b"\xff" * 700))), perf_case("missing-file", one, b="{}"), perf_case("broken-manifest", "{")]
    for name, manifest in {"no-targets-key": {"label": "x"}, "targets-list": {"label": "x", "targets": []},
                           "no-baseline": {"label": "x", "targets": {"t": {"mutants": {}}}}, "no-mutants": {"label": "x", "targets": {"t": {"baseline": "b"}}},
                           "mutants-list": {"label": "x", "targets": {"t": {"baseline": "b", "mutants": []}}},
                           "path-null": {"label": "x", "targets": {"t": {"baseline": None, "mutants": {}}}},
                           "path-null-byte": {"label": "x", "targets": {"t": {"baseline": "b\0c", "mutants": {}}}}}.items():
        found.append(perf_case(name, manifest, b="{}\n"))
    return found


WRITTEN = {"mutate_gen": gen_cases, "mutate_tool": lambda: tool_cases() + perf_cases()}
