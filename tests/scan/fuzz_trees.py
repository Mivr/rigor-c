"""Fuzz targets of `structure_scan unit`: mutated syntax trees, random type texts, and what a compiler says of mutated sources."""

import contextlib
import glob
import io
import json
import os
import random
import subprocess

import store
import trees

HERE = os.path.dirname(os.path.abspath(__file__))
KINDS = """
IfStmt WhileStmt ForStmt DoStmt SwitchStmt CaseStmt DefaultStmt LabelStmt AttributedStmt GotoStmt IndirectGotoStmt CompoundStmt
ConditionalOperator BinaryConditionalOperator ImplicitCastExpr CStyleCastExpr ParenExpr UnaryOperator BinaryOperator
CompoundAssignOperator CallExpr ArraySubscriptExpr DeclRefExpr StmtExpr VAArgExpr IntegerLiteral CharacterLiteral StringLiteral
CleanupAttr AliasAttr TranslationUnitDecl TypedefDecl RecordDecl FieldDecl FunctionDecl ParmVarDecl VarDecl EnumDecl
EnumConstantDecl NullStmt ReturnStmt DeclStmt InitListExpr MemberExpr
""".split()
CASTS = """
FunctionToPointerDecay LValueToRValue ArrayToPointerDecay NullToPointer ToVoid BuiltinFnToFnPtr BitCast IntegralToPointer
PointerToIntegral IntegralCast FloatingToIntegral IntegralToBoolean FloatingToBoolean NoOp
""".split()
OPERATORS = "+ - * / % & | ^ << >> < > <= >= == != = && || , ++ -- ~ ! += -= <<= >>= &=".split()
NAMES = "a b f g main_f memcpy memmove bcopy T U V ops node x_t f0 Café é _x __y enum_t Ⅷ".split()
TYPE_WORDS = [word.replace("@", " ") for word in """
int unsigned signed long short char void float double _Bool const volatile restrict __restrict _Atomic struct union enum T U V ops node x_t
a b _x é Ⅷ f0 ( ) ( ) (*) (*) (int) (void) (*(*) * * * [ ] [3] [4][5] [] , ... (int,T) (*)(int) (*)(T,U) __int128   ٣ 7
__attribute__((noreturn)) __attribute__((x(y(z)))) __attribute__((a(b(c(d))))) __attribute__( (unnamed struct at p/a.c:1:2)
(anonymous union at p/(a).c) struct ops union node struct __anon__ unsigned_int ?
""".split()]
TYPES = ["int", "char", "const char", "unsigned char *", "void *", "int (*)(int)", "void (int, ...)", "T", "T *", "struct ops", "struct ops *",
         "enum node", "union node", "unsigned long", "long long", "char *", "_Bool", "struct ops[4]", "int[3]", "float"]
PATHS = ["p/a.c", "p/b.h", "", "<scratch space>", "./p/a.c", "../x.h", "/etc/x.h", "{}/p/a.c", "p/../p/b.h",
         "buck-out/v2/art/toolchains/0123456789abcdef/sys/include/s.h", "buck-out/v2/art/gate/third_party/lib/h/l.h",
         "buck-out/v2/gen/gate/0123456789abcdef/rt/__conv__/buck-headers/rt/conv.h"]
TEXT = b"int a;\n#define F(x) x\nint f(int x)\n{\n    return x;\n}\n\nstatic int g(void) { return 1; }\n" * 8
OPTIONS = ["--system-root", "buck-out/v2/art/toolchains/0123456789abcdef/sys/include", "--vendor-marker", "/art/gate/third_party/",
           "--gate-marker", "/gate/rt/__conv__/", "--product-cell", "root", "--product-root", "."]
PRELUDE = (b"typedef unsigned char uint8_t;typedef unsigned int uint32_t;typedef unsigned long size_t;typedef unsigned short uint16_t;"
           b"typedef long int64_t;typedef int int32_t;typedef unsigned long uint64_t;typedef _Bool bool;void *memcpy(void *, const void *, size_t);"
           b"int puts(const char *);typedef int (*handler)(int);struct ops { handler run; union { int x; handler y; } u; };\n")


def nodes_of(tree):
    found, stack = [], [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            found.append(node)
            stack.extend(node.get("inner", ()) if isinstance(node.get("inner"), list) else ())
    return found


def type_text(source):
    if source.random() < 0.3:
        return source.choice(TYPES)
    return source.choice([" ", "", " "]).join(source.choice(TYPE_WORDS) for _ in range(source.randrange(1, 9)))


def location(source):
    place = {"offset": source.randrange(0, len(TEXT) + 20) if source.random() < 0.02 else source.randrange(0, len(TEXT))}
    if source.random() < 0.3:
        place["file"] = source.choice(PATHS[:2] if source.random() < 0.8 else PATHS)
    if source.random() < 0.02:
        place["line"] = source.randrange(1, 9)
    if source.random() < 0.15:
        return {name: place if source.random() < 0.7 else location(source) for name in ("spellingLoc", "expansionLoc") if source.random() < 0.8}
    return {} if source.random() < 0.05 else place


def change_text(source, node):
    field = source.choice(["kind", "kind", "castKind", "opcode", "name", "storageClass", "tagUsed", "value", "mangledName", "id", "previousDecl"])
    values = {"kind": KINDS, "castKind": CASTS, "opcode": OPERATORS, "name": NAMES, "storageClass": ["static", "extern"],
              "tagUsed": ["struct", "union"], "value": ["0", "1", "127", "128", "-1", "65536", "99999999999999999999", "x", 65, 200],
              "mangledName": NAMES, "id": ["0x1", "0x2", "0x3"], "previousDecl": ["0x1", "0x2", "0x3"]}
    node[field] = source.choice(values[field])


def change(source, tree, nodes):
    node, other = source.choice(nodes), source.choice(nodes)
    kind = source.randrange(9)
    inner = node.setdefault("inner", [])
    if kind <= 2:
        change_text(source, node)
    elif kind == 3:
        node["type"] = {"qualType": type_text(source)}
        if source.random() < 0.4:
            node["type"]["desugaredQualType"] = type_text(source)
    elif kind == 4:
        node[source.choice(["completeDefinition", "isImplicit", "hasElse", "init"])] = source.random() < 0.8
    elif kind == 5 and inner:
        del inner[source.randrange(len(inner))]
    elif kind == 6:
        inner.insert(source.randrange(len(inner) + 1), source.choice([{}, None, json.loads(json.dumps(other)) if other is not tree else {}]))
    elif kind == 7:
        node["range"] = {"begin": location(source), "end": location(source)}
        node["loc"] = location(source)
    else:
        stub = {"kind": source.choice(["FunctionDecl", "FunctionDecl", "VarDecl"]), "id": other.get("id", "0x1"), "name": source.choice(NAMES),
                "type": {"qualType": type_text(source)}}
        node[source.choice(["referencedDecl", "referencedDecl", "cleanup_function"])] = stub


def random_declarations(source):
    found = [{"kind": "TypedefDecl", "name": source.choice(NAMES), "type": {"qualType": type_text(source)}} for _ in range(source.randrange(6))]
    for _ in range(source.randrange(4)):
        fields = [{"kind": "FieldDecl", "type": {"qualType": type_text(source)}} for _ in range(source.randrange(4))]
        if source.random() < 0.5:
            unnamed = {"kind": "RecordDecl", "tagUsed": source.choice(["struct", "union"]), "completeDefinition": True,
                       "inner": [{"kind": "FieldDecl", "type": {"qualType": type_text(source)}}]}
            fields[:0] = [unnamed, {"kind": "FieldDecl", "type": {"qualType": "struct (unnamed struct at p/a.c:1:2)"}}]
        found.append({"kind": "RecordDecl", "name": source.choice(["ops", "node"]), "tagUsed": source.choice(["struct", "union"]),
                      "completeDefinition": True, "inner": fields})
    return found


class Trees:
    """Mutated dumps and random types, one `unit` run each."""

    separate = True

    def __init__(self, gate):
        import sys
        sys.path.insert(0, os.path.join(gate, "gate"))
        sys.setrecursionlimit(200000)
        import rigor_lib.structure_scan as scan
        self.scan = scan
        self.cscan = os.path.join(gate, "gate/rigor_lib/cscan.py")
        self.seeds = self.read_seeds()

    @staticmethod
    def read_seeds():
        found = []
        for path in glob.glob(os.path.join(HERE, "data", "*structure*.json.xz")):
            for case in store.read(path):
                data = case["files"].get("dump.json", b"")
                if 0 < len(data) < 150000:
                    found.append(data)
        return sorted(set(found))

    def tree(self, source):
        if source.random() < 0.35:
            return trees.type_tree(random_declarations(source), [type_text(source) for _ in range(5)])
        tree = json.loads(source.choice(self.seeds).replace(b"{ROOT}/", b"p/"))
        self.settle(source, tree)
        for _ in range(source.randrange(1, 8)):
            change(source, tree, nodes_of(tree))
        return tree

    @staticmethod
    def settle(source, tree):
        """Make every location of a dump fit the files of the round."""
        stack = [node[key] for node in nodes_of(tree) for key in ("loc", "range") if isinstance(node.get(key), dict)]
        while stack:
            place = stack.pop()
            place.pop("line", None)
            if "offset" in place:
                place["offset"] %= len(TEXT)
            if "file" in place:
                place["file"] = source.choice(PATHS[:2])
            stack.extend(value for value in place.values() if isinstance(value, dict))

    def write(self, source, directory):
        os.makedirs(os.path.join(directory, os.path.dirname(trees.OUT)))
        for path in PATHS:
            if path and path[0] not in "<{/." and ".." not in path:
                os.makedirs(os.path.join(directory, os.path.dirname(path)), exist_ok=True)
                with open(os.path.join(directory, path), "wb") as handle:
                    handle.write(TEXT)
        for index in range(40):
            includes = "".join("%s %s\n" % ("." * source.randrange(1, 4), source.choice(PATHS[:2] if source.random() < 0.9 else PATHS))
                               for _ in range(source.randrange(3)))
            self.write_unit(source, directory, index, includes.encode())

    def write_unit(self, source, directory, index, includes):
        data = json.dumps(self.tree(source)).replace("{}/p", directory + "/p").encode("utf-8", "surrogatepass")
        for _ in range(source.randrange(1, 3) if source.random() < 0.05 else 0):
            at = source.randrange(len(data))
            data = data[:at] + source.choice([b"", b"{", b"]", b",", b"\"", b"\xff", b"NaN", b"\\"]) + data[at + source.randrange(2):]
        for suffix, content in (("json", data), ("txt", includes)):
            with open(os.path.join(directory, "%d.%s" % (index, suffix)), "wb") as handle:
                handle.write(content)

    def runs(self, indexes):
        for index in indexes:
            yield "structure_scan", ["unit", "--label", "//t:t", "--src", "p/a.c", "--out", trees.OUT, "--ast", "%d.json" % index,
                                     "--include-list", "%d.txt" % index, "--cscan", self.cscan] + OPTIONS

    def python(self, _, argv):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            code = self.scan.main(argv)
        if code:
            raise SystemExit(errors.getvalue()[:-1])
        return 0


LEAVES = "x y c t[x] t[c] *p *t o.run w.v.i u.a k s f A 0 1 'a' 'z' 200 0x100 -1 1.5 b[2] (&o)->u.x sizeof(x) \"s\" (char)x d h w.t".split()
EXPRESSIONS = [word.replace("@", " ") for word in """(E+E) (E-E) (E*E) (E<<E) (E&E) (E^E) (E<E) (E>=E) (E==E) (E!=E) (E&&E) (E||E) (E?E:E) (E?:E) (E,E) -E ~E !E +E (E) (T)E (T)E (T)E (T)(E)
x=E c=E y+=E x<<=E c+=E c^=E x++ --c c-- ++y f(E) f(E,E) h(E) o.run(E) (*h)(E) (&f)(E) (**f)(E) take(f) take(h) take(E) memcpy(&o,p,8) memcpy(E,E,4)
bcopy(&h,&o,8) ({E;E;}) ({S}) __builtin_va_arg(ap,T) (T){0} (E)[t] *(T)E &E g(E,t,f) table[E](E) __builtin_expect(E,1) _Generic(E,int:E,default:E)""".split()]
CASTS_TO = [word.replace("@", " ") for word in """int char uint8_t int8_t uint16_t int64_t size_t _Bool float void*
char* uint8_t* int* handler handler* other struct@ops* enum@e void(*)(void) int(*)[3] const@char* long@long unsigned enum@z*""".split()]
STATEMENTS = [word.replace("@", " ") for word in """E; E; E; E; return@E; if(E)S if(E)S@else@S while(E)S do@S@while(E); for(E;E;E)S for(;;)S for(int@i=0;i<3;i++)S switch(E){case@1:S@case@2:S@default:S}
{S@S@S} {S} {} ; goto@out; {int@q=E;S} {T@q;S} {struct@{enum@e@t;union{int@i;handler@h;}v;}q;S} {union{T@a;T@b;}q;S} {static@T@q;S}
{typedef@T@local;local@q;S} {extern@int@far(int);S} {__attribute__((cleanup(clean)))int@q;S} if(E)S@else@if(E)S@else@S TWICE(E); BLOCK(S) break; continue;
__attribute__((fallthrough)); if(E){S}else{S} for(x=0;x<E;x++){S}""".split()]
MEMBERS = "int x; handler h; char c[4]; union { int i; handler h; } v; union { int i; float f; } n; struct { handler in; } m; enum e t; struct ops o; T p;".split("; ")
HEAD = """typedef signed char int8_t; typedef void (*other)(void); enum e { A, B }; enum z { C = 5 };
typedef struct pair { enum e t; union { int i; handler h; } v; } pair;
#define TWICE(x) do { x; x; } while (0)
#define BLOCK(x) { x }
#define MAKE(n) static int n(int x) { return x + 1; }
int take(); void bcopy(const void *, void *, size_t); static int f(int x); int g(int x, char *t, ...); void clean(int *q);
extern int real(int) __asm__("other_name"); int twin(int) __attribute__((alias("g")));
MAKE(made)
static handler const table[] = { f, made, real, (handler)take, 0 };
static other bad = (other)f; static const struct ops init = { .run = &f }; static void *raw = (void *)g;
"""


class Sources(Trees):
    """The dumps of a real compiler for generated and mutated C sources, some of them changed afterwards."""

    @staticmethod
    def read_seeds():
        with open(os.environ["SCAN_SOURCES"], encoding="utf-8") as handle:
            return [data for data in (open(path.strip(), "rb").read() for path in handle) if len(data) < 12000]

    def grow(self, source, pattern, depth):
        """`pattern` with every E, S and T in it replaced."""
        out = ""
        for at, letter in enumerate(pattern):
            alone = not (pattern[at - 1:at].isalnum() or pattern[at + 1:at + 2].isalnum())
            if letter == "E" and alone:
                out += self.grow(source, source.choice(EXPRESSIONS if depth > 0 and source.random() < 0.8 else LEAVES), depth - 1)
            elif letter == "S" and alone:
                out += self.grow(source, source.choice(STATEMENTS if depth > 0 else ["E;"]), depth - 1) + source.choice(["\n", " "])
            elif letter == "T" and alone:
                out += source.choice(CASTS_TO)
            else:
                out += letter
        return out

    def generated(self, source):
        text = HEAD
        for number in range(source.randrange(3)):
            members = "; ".join(source.choice(MEMBERS).rstrip(";").replace("T", source.choice(["int", "handler", "pair"])) for _ in range(3))
            text += "%s s%d { %s; };\n" % (source.choice(["struct", "union"]), number, members)
        for name in ["static int f(int x)", "int g(int x, char *t, ...)", "void clean(int *q)"][:source.randrange(1, 4)]:
            body = " ".join(self.grow(source, "S", source.randrange(1, 7)) for _ in range(source.randrange(1, 5)))
            text += ("%s\n{ int y = 0, b[3], *p = b; char c = 0; %s struct ops o; pair w; union { int a; float b; } u; enum e k = A; handler h = f;"
                     " float d = 0; static int s; __builtin_va_list ap;\n%s\nout: ; }\n") % (name, "" if "t" in name else "char t[4];", body)
        return text.encode()

    def text(self, source):
        if source.random() < 0.8:
            return PRELUDE + self.generated(source)
        lines = [line for line in source.choice(self.seeds).split(b"\n") if not line.lstrip().startswith(b"#include")]
        for _ in range(source.randrange(0, 5)):
            at = source.randrange(len(lines))
            words = lines[at].split(b" ")
            words[source.randrange(len(words))] = self.grow(source, source.choice(["E", "S", "T"]), 2).encode()
            lines[at] = b" ".join(words)
        return PRELUDE + b"\n".join(lines)

    def write_unit(self, source, directory, index, includes):
        name = "p/s%d.c" % index
        with open(os.path.join(directory, name), "wb") as handle:
            handle.write(self.text(source))
        command = [os.environ.get("SCAN_CLANG", "clang"), "-w", "-ferror-limit=0", "-fsyntax-only", "-nostdinc", "-Wno-everything", "-Xclang",
                   "-ast-dump=json", "-H", name]
        done = subprocess.run(command, cwd=directory, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        dump = done.stdout
        if source.random() < 0.3 and dump:
            tree = json.loads(dump)
            for _ in range(source.randrange(1, 5)):
                change(source, tree, nodes_of(tree))
            dump = json.dumps(tree).encode()
        for suffix, content in (("json", dump), ("txt", b"")):
            with open(os.path.join(directory, "%d.%s" % (index, suffix)), "wb") as handle:
                handle.write(content)

    def runs(self, indexes):
        for tool, argv in super().runs(indexes):
            index = argv[argv.index("--ast") + 1].partition(".")[0]
            argv[argv.index("--src") + 1] = "p/s%s.c" % index
            yield tool, argv
