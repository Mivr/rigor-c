"""Edge cases of the `structure` gate (tests/differential.py): the plan, the product policy and the policy the judge
writes for the modules that built, every finding rule of `rigor structure` over structure facts, its metadata, and the
headers of header-only modules read from the grading tree and lexed (`cscan.source_refusals`)."""

import json

import differential_structure_data as sd

POLICY = '[module."//core:core"]\n'
INPUTS = {"policy": "policy.toml", "plan": "plan.json", "tree": "tree", "structure": "structure"}
BIN_KINDS = ("c_binary",)


def plan_for(structures, header_only=()):
    labels = [s["label"] for s in structures if isinstance(s, dict) and isinstance(s.get("label"), str)]
    every = sorted(set(labels) | {m["label"] for m in header_only})
    return {"every": every, "header_only": list(header_only), "modules": labels, "built": labels}


def case(structures=None, plan=None, policy=POLICY, tree=None, raw=None, inputs=None, header_only=(), dirs=(), **more):
    structures = [sd.structure()] if structures is None else structures
    files = {}
    for index, document in enumerate(structures):
        files["structure/%03d.json" % index] = document if isinstance(document, bytes) else json.dumps(document).encode()
    if policy is not None:
        files["policy.toml"] = policy.encode() if isinstance(policy, str) else policy
    plan = plan_for(structures, header_only) if plan is None else plan
    files["plan.json"] = plan if isinstance(plan, bytes) else json.dumps(plan).encode()
    for name, data in (tree or {}).items():
        files["tree/" + name] = data
    files.update(raw or {})
    result = {"gate": "structure", "files": {name: data for name, data in files.items() if data is not None},
              "inputs": dict(INPUTS, **(inputs or {})), "dirs": ["tree"] + list(dirs)}
    result.update(more)
    return result


def fn(name, **extra):
    extra.setdefault("key", name)
    return sd.function(name, **extra)


def module(label="//core:core", functions=None, kind="c_library", deps=(), src=None, files=None, **unit_extra):
    package = label.split("//")[1].split(":")[0] or "root"
    src = src or "%s/%s.c" % (package, label.split(":")[1])
    functions = [fn("f_" + package)] if functions is None else functions
    files = [sd.file_fact(src)] if files is None else files
    return sd.structure(label, kind=kind, deps=deps, units=[sd.unit(src, files=files, functions=functions, **unit_extra)])


def call(to, fp_args=False, line=4, **extra):
    return dict({"to": to, "fp_args": fp_args, "line": line}, **extra)


def ptr(line=4, typ=..., file="core/core.c"):
    site = {"file": file, "line": line}
    if typ is not ...:
        site["type"] = typ
    return site


def ref(to, typ=..., line=5, file="core/core.c"):
    site = {"to": to, "file": file, "line": line}
    if typ is not ...:
        site["type"] = typ
    return site


def conv(types, kind="cast", line=9, file="core/core.c"):
    return {"file": file, "line": line, "kind": kind, "types": types}


def header(label, *paths):
    return {"label": label, "headers": [[path.split("/")[-1], path] for path in paths]}


def headers_case(*texts, probe="", **extra):
    """One header per text, each followed by `probe` (a line marker shows whether the text left a comment open)."""
    tree = {"kit/h%02d.h" % index: (text if isinstance(text, bytes) else text.encode()) + probe.encode() for index, text in enumerate(texts)}
    only = [header("//kit:kit", *sorted(tree))]
    return case(tree=tree, header_only=only, **extra)


TYPED = "int ( char * , int )"
OTHER = "void ( void * )"
CB_TYPED = dict(conversions=[])

RECURSION = {
    "struct-self-recursion": case([module(functions=[fn("f", calls=[call("f")])])]),
    "struct-mutual-recursion": case([module(functions=[fn("a", calls=[call("b")]), fn("b", calls=[call("c"), call("a")]),
                                                       fn("c", calls=[call("a")], line=9)])]),
    "struct-recursion-two-cycles": case([module(functions=[fn("z", calls=[call("y")]), fn("y", calls=[call("z")]),
                                                           fn("m", calls=[call("n"), call("m")]), fn("n", calls=[call("m")])])]),
    "struct-recursion-branches": case([module(functions=[fn("a", calls=[call("c"), call("b")]), fn("b", calls=[call("d")]),
                                                         fn("c", calls=[call("d")]), fn("d", calls=[call("a"), call("e")]),
                                                         fn("e", calls=[call("e")])])]),
    "struct-recursion-binaries": case([
        module("//app:one", [fn("main", calls=[call("run")]), fn("run", calls=[call("lib_go")])], kind="c_binary",
               deps=["//core:core"], gate_files=["rt/platform.h"]),
        module("//app:two", [fn("main", calls=[call("run")]), fn("run", calls=[call("main")])], kind="c_binary",
               deps=["//core:core"], gate_files=["rt/platform.h"]),
        module("//core:core", [fn("lib_go", calls=[call("run"), call("hook")])])],
        policy=POLICY + '[module."//app:one"]\n[module."//app:two"]\n'),
    "struct-recursion-sim-hook": case([
        module("//app:sim", [fn("hook", calls=[call("lib_go")])], kind="c_sim"),
        module("//core:core", [fn("lib_go", calls=[call("hook")])])]),
    "struct-recursion-test-exempt": case([module(), module("//core:core_test", [fn("t", calls=[call("t")])], kind="c_test"),
                                          module("//core:fuzz", [fn("z", calls=[call("z")])], kind="c_fuzz")]),
    "struct-key-collides-with-binary-node": case([
        module("//app:one", [fn("f", calls=[call("f")])], kind="c_binary", gate_files=["rt/platform.h"]),
        module("//core:core", [fn("f@//app:one", key="f@//app:one", calls=[call("f@//app:one")])])]),
}

LIMITS = {
    "struct-limits-at": case([module(functions=[fn("f", body_lines=20, params=4, nesting=3, cyclomatic=10, statements=20)],
                                     files=[sd.file_fact("core/core.c", 500, 9, 160)])]),
    "struct-limits-over": case([module(functions=[fn("f", body_lines=21, params=5, nesting=4, cyclomatic=11, statements=21)],
                                       files=[sd.file_fact("core/core.c", 501, 9, 161)])]),
    "struct-limits-huge": case([module(functions=[fn("f", body_lines=10 ** 30, params=10 ** 20, nesting=2 ** 64, cyclomatic=2 ** 63,
                                                     statements=2 ** 63 - 1, line=10 ** 40)],
                                       files=[sd.file_fact("core/core.c", 10 ** 25, 9, 2 ** 70)])]),
    "struct-split-and-macro": case([module(functions=[fn("f", split=True, body_lines=None, macro=True, params=9),
                                                      fn("g", macro=True)])]),
    "struct-duplicate-definition": case([sd.structure(units=[
        sd.unit("core/a.c", files=[sd.file_fact("core/a.c"), sd.file_fact("core/x.h")], functions=[fn("dup", file="core/x.h", line=3)]),
        sd.unit("core/b.c", files=[sd.file_fact("core/b.c"), sd.file_fact("core/x.h", 600)],
                functions=[fn("dup", file="core/b.c", line=3, params=7), fn("dup", file="core/x.h", line=3)])])]),
    "struct-duplicate-across-modules": case([module(functions=[fn("same", line=2)]),
                                             module("//util:util", [fn("same", file="util/util.c", line=10 ** 20)])]),
    "struct-binary-same-main": case([module("//app:one", [fn("main", params=5)], kind="c_binary"),
                                     module("//app:two", [fn("main", params=6)], kind="c_binary")]),
    "struct-file-shared-header": case([module(files=[sd.file_fact("core/core.c"), sd.file_fact("z/big.h", 700, 1, 300)]),
                                       module("//util:util", files=[sd.file_fact("util/util.c"), sd.file_fact("z/big.h", 900, 1, 999)])]),
    "struct-included-non-header": case([module(files=[sd.file_fact("core/core.c"), sd.file_fact("core/tab.inc"), sd.file_fact("core/x.hpp"),
                                                      sd.file_fact("core/h"), sd.file_fact("core/ok.h")])]),
    "struct-included-twice": case([sd.structure(units=[sd.unit("core/a.c", files=[sd.file_fact("core/a.c"), sd.file_fact("core/t.def")]),
                                                      sd.unit("core/b.c", files=[sd.file_fact("core/b.c"), sd.file_fact("core/t.def")])])]),
    "struct-variadic": case([module(functions=[fn("v", type="int ( const char * , ... )"), fn("w", type="int ( ... )"),
                                               fn("x", type="int ( void )"), fn("y", type="int ( )"), fn("z", type="int ( int , ...x )")])]),
    "struct-variadic-nested": case([module(functions=[fn("v", type="void ( int ( * ) ( int , ... ) , int )"),
                                                      fn("w", type="void ( int , void ( * ) ( ... ) , ... ) x")])]),
    "struct-type-without-paren-token": case([module(functions=[fn("v", type="int (x)")])]),
    "struct-type-unicode-space": case([module(functions=[fn("v", type="int\u3000(\u3000char\u3000,\u3000...\u3000)"),
                                                         fn("w", type="int\xa0(\xa0...\xa0)")])]),
}

POINTER_TYPED = [fn("disp", type="void ( int )", indirect=[ptr(4, TYPED), ptr(5, "void ( int )")], calls=[call("cb_a")], conversions=[]),
                 fn("cb_a", type=TYPED, calls=[call("disp")], conversions=[]),
                 fn("cb_b", type="void ( long )", calls=[call("disp")], conversions=[]),
                 fn("cb_c", type="void ( enum )", calls=[call("disp")], conversions=[])]

INDIRECT = {
    "struct-indirect-untyped": case([module(functions=[fn("disp", indirect=[ptr(4), ptr(4), ptr(3, TYPED)]),
                                                       fn("cb", calls=[call("disp")])], refs=[ref("cb")])]),
    "struct-indirect-typed": case([module(functions=POINTER_TYPED, refs=[ref("cb_a", TYPED), ref("cb_b"), ref("cb_c", "void ( int )")],
                                          conversions=[])]),
    "struct-indirect-typed-function-refs": case([module(functions=[
        fn("disp", type="void ( int )", indirect=[ptr(4, "void ( int )")], conversions=[]),
        fn("cb", type="void ( int )", calls=[call("disp")], refs=[ref("cb", "void ( int )")], conversions=[]),
        fn("other", type="void ( char )", calls=[call("disp")], refs=[ref("other", None)], conversions=[])], conversions=[])]),
    "struct-indirect-no-conversion-list": case([module(functions=POINTER_TYPED[:1] + [fn("cb_a", type=TYPED, calls=[call("disp")])],
                                                       refs=[ref("cb_a", TYPED)], conversions=[])]),
    "struct-indirect-untypable-conversion": case([module(functions=POINTER_TYPED, refs=[ref("cb_a", TYPED)],
                                                         conversions=[conv(["void ( char )"], line=2), conv(None, "union", 7),
                                                                      conv(None, "copy", 3)])]),
    "struct-indirect-converted": case([module(functions=POINTER_TYPED, refs=[ref("cb_a", TYPED), ref("cb_b", "void ( long )")],
                                              conversions=[conv(["void ( long )", "int ( char * , enum )"], line=12),
                                                           conv([TYPED], "vararg", 13), conv(["int ( )"], "copy", 1)])]),
    "struct-indirect-wild-and-unknown": case([module(functions=[
        fn("disp", type="void ( int )", indirect=[ptr(4, "int ( )"), ptr(5, "int ( int , ... )"), ptr(6), ptr(7, "void ( int )")],
           conversions=[]),
        fn("cb", type="void ( int )", calls=[call("disp")], conversions=[])], refs=[ref("cb", "void ( int )")], conversions=[])]),
    "struct-indirect-bad-site-type": case([module(functions=[fn("disp", indirect=[ptr(4, "(x)")], conversions=[])], conversions=[])]),
    "struct-indirect-bad-site-type-untyped": case([module(functions=[fn("disp", indirect=[ptr(4, "(x)")])])]),
    "struct-indirect-bad-conversion-type": case([module(functions=[fn("disp", indirect=[ptr(4, "void ( int )")], conversions=[])],
                                                        conversions=[conv(["int (x)"])])]),
    "struct-indirect-bad-ref-type": case([module(functions=[
        fn("disp", type="void ( int )", indirect=[ptr(4, "void ( int )")], conversions=[]),
        fn("cb", type="void ( char * )", calls=[call("disp")], conversions=[])], refs=[ref("cb", "(y)")], conversions=[])]),
    "struct-indirect-bad-ref-type-unknown": case([module(functions=[
        fn("disp", type="void ( int )", indirect=[ptr(4, "void ( int )")], conversions=[]),
        fn("cb", calls=[call("disp")], conversions=[])], refs=[ref("cb", "(y)")], conversions=[])]),
    "struct-indirect-callbacks": case([module(functions=[
        fn("reg", calls=[call("qsort", True), call("bsearch", True, 6), call("helper", True), call("lvgl_on", True, 7, lib="gate//third_party/lvgl:lvgl",
                                                                                                          passes=["cb"], opaque=False),
                         call("opaque_on", True, 8, lib="gate//third_party/lvgl:lvgl", passes=[], opaque=True)]),
        fn("helper"), fn("cb", calls=[call("reg")])], refs=[ref("cb")], conversions=[])]),
    "struct-indirect-callbacks-untyped": case([module(functions=[
        fn("reg", calls=[call("qsort", True), call("ext", False)]), fn("cb", calls=[call("reg")])], refs=[ref("cb")])]),
    "struct-indirect-across-modules": case([
        module("//app:main", [fn("main", calls=[call("run")], refs=[ref("on_tick", file="app/main.c")]),
                              fn("on_tick", calls=[call("run")])], kind="c_binary", gate_files=["rt/platform.h"], deps=["//core:core"]),
        module("//core:core", [fn("run", indirect=[ptr(9)], calls=[call("step")]), fn("step", indirect=[ptr(3), ptr(2)])],
               refs=[ref("on_tick")])]),
    "struct-library-callbacks": case([module(functions=[
        fn("start", calls=[call("lv_timer_create", True, 3, lib="gate//third_party/lvgl:lvgl", passes=["tick", "tick", "ext"], opaque=False)]),
        fn("tick", calls=[call("redraw")]),
        fn("redraw", calls=[call("lv_obj_invalidate", False, 11, lib="gate//third_party/lvgl:lvgl", passes=[], opaque=False),
                            call("lv_obj_invalidate", False, 10, lib="gate//third_party/lvgl:lvgl", passes=[], opaque=False),
                            call("mbedtls_x", False, 12, lib="gate//third_party/mbedtls:mbedtls", passes=["tick"], opaque=True)])])]),
    "struct-library-binary-hook": case([
        module("//app:main", [fn("main", calls=[call("lv_go", True, 3, lib="gate//third_party/lvgl:lvgl", passes=["on_ev"], opaque=False)]),
                              fn("on_ev", calls=[call("lv_refresh", False, 5, lib="gate//third_party/lvgl:lvgl", passes=[], opaque=False)])],
               kind="c_binary", gate_files=["rt/platform.h"]),
        module("//core:core", [fn("lib_reg", calls=[call("lv_go", True, 8, lib="gate//third_party/lvgl:lvgl", passes=["on_ev"],
                                                          opaque=False)])])]),
}

NAME = sd.NAME
FACTS = {
    "struct-pointer-casts": case([module(functions=[fn("f", pointer_casts=[sd.POINTER, sd.POINTER, dict(sd.POINTER, kind="function-pointer")])],
                                         pointer_casts=[dict(sd.POINTER, line=1), sd.POINTER])]),
    "struct-pointer-cast-module-ignored": case([module(pointer_casts=[sd.POINTER])],
                                               policy='[global]\ncast_module = "//core:core"\n' + POLICY),
    "struct-int-casts": case([module(functions=[fn("f", int_casts=[sd.CAST, dict(sd.CAST, kind="to-bool", to="_Bool")])],
                                     int_casts=[sd.CAST, dict(sd.CAST, line=2)]), module("//util:util", int_casts=[sd.CAST])]),
    "struct-unions-not-allowed": case([module(functions=[fn("f", unions=[{"file": "core/core.c", "line": 4, "tagged": True}])],
                                              unions=[{"file": "core/core.h", "line": 2, "tagged": False}])]),
    "struct-unions-allowed": case([module(functions=[fn("f", unions=[{"file": "core/core.c", "line": 4, "tagged": True},
                                                                     {"file": "core/core.c", "line": 5, "tagged": False}])],
                                          unions=[{"file": "core/core.h", "line": 2, "tagged": False}]),
                                   module("//util:util", unions=[{"file": "core/core.h", "line": 2, "tagged": True}])],
                                  policy='[global]\nallow_unions = ["//core:core", "//x:x"]\n' + POLICY),
    "struct-unions-allowed-not-built": case([module(unions=[{"file": "a.c", "line": 2, "tagged": False}])],
                                            policy='[global]\nallow_unions = ["//core:core"]\n' + POLICY,
                                            plan={"every": ["//core:core"], "header_only": [], "modules": ["//core:core", "//x:y"],
                                                  "built": ["//x:y"]}),
    "struct-side-effects": case([module(functions=[fn("f", side_effects=[{"file": "core/core.c", "line": 4, "kind": "multiple"},
                                                                        {"file": "core/core.c", "line": 4, "kind": "condition"},
                                                                        {"file": "core/core.c", "line": 4, "kind": "multiple"}]),
                                                   fn("g", side_effects=[{"file": "core/core.h", "line": 1, "kind": "condition"}])])]),
    "struct-plain-chars": case([module(functions=[fn("f", plain_chars=[{"file": "core/core.c", "line": 4, "context": "shift"},
                                                                      {"file": "core/core.c", "line": 4, "context": "index"},
                                                                      {"file": "core/core.c", "line": 3, "context": "conversion"}])]),
                                module("//util:util", [fn("g", plain_chars=[{"file": "core/core.c", "line": 4, "context": "shift"}])])]),
    "struct-reserved-identifiers": case([module(names=[
        dict(NAME, name="__x", linkage="none", scope="block", kind="object", defined=False),
        dict(NAME, name="_Big", linkage="none", scope="member", kind="member"),
        dict(NAME, name="_small", linkage="none", scope="file", kind="type"),
        dict(NAME, name="_local", linkage="none", scope="block", kind="object"),
        dict(NAME, name="_ext", linkage="external", scope="block", kind="object", defined=False),
        dict(NAME, name="strdup2", line=7), dict(NAME, name="memo", line=8), dict(NAME, name="isx"), dict(NAME, name="tox", kind="object"),
        dict(NAME, name="E1"), dict(NAME, name="EX"), dict(NAME, name="Ex"), dict(NAME, name="str", defined=True),
        dict(NAME, name="string_ok", defined=False), dict(NAME, name="strx", linkage="internal"), dict(NAME, name="isy", kind="type"),
        dict(NAME, name="_", scope="block", linkage="none"), dict(NAME, name="_\u00c4x", scope="block", linkage="none"),
        dict(NAME, name="_\u00e4x", scope="block", linkage="none"), dict(NAME, name="_\u01c5", scope="block", linkage="none"),
        dict(NAME, name="_1", scope="block", linkage="none"), dict(NAME, name="__x", line=1),
    ])]),
    "struct-identifier-collisions": case([module(names=[
        dict(NAME, name="Foo"), dict(NAME, name="foo", line=9), dict(NAME, name="FOO", line=2, kind="object", defined=False),
        dict(NAME, name="foo", line=9, scope="block", linkage="none"), dict(NAME, name="fOo", kind="type"),
        dict(NAME, name="a" * 31 + "x"), dict(NAME, name="a" * 31 + "y", line=4), dict(NAME, name="a" * 30 + "b"),
        dict(NAME, name="\u0130x"), dict(NAME, name="i\u0307x", line=6), dict(NAME, name="\u03a3a\u03a3"), dict(NAME, name="\u03c3a\u03c2", line=7),
        dict(NAME, name="a\u03a3"), dict(NAME, name="a\u03c2", line=8), dict(NAME, name="A\u03a3\u0301"), dict(NAME, name="a\u03c3\u0301b"),
        dict(NAME, name="A\u03a3\u0301b", line=11), dict(NAME, name="\u0410\u03a3"), dict(NAME, name="\u0430\u03c2", line=12)]),
        module("//util:util", names=[dict(NAME, name="FOO", file="util/util.c")])]),
    "struct-plain-integer-atomics": case([module(declared_types=[
        dict(sd.TYPE, name="a%d" % i, line=i + 1, where="member", type=spelled) for i, spelled in enumerate(
            ["_Atomic(_Atomic(int))", "_Atomic _Atomic((int))", "_Atomic _Atomic _Atomic(((int)))", "_Atomic(int) _Atomic(int)",
             "_Atomic(int) _Atomic(int", "_Atomic(int)_Atomic(int)", "_Atomic((int))", "_Atomic()(int)", "_Atomic(_Atomic)(int)",
             "x_ _Atomic(int)", "_Atomic(", "_Atomic(int))"])])]),
    "struct-plain-integer-types": case([module(declared_types=[
        dict(sd.TYPE, name="a", where="member", type="int"), dict(sd.TYPE, name="b", where="object", type="unsigned long"),
        dict(sd.TYPE, name="c", where="param", type="const short"), dict(sd.TYPE, name="d", where="return", type="int32_t"),
        dict(sd.TYPE, name="e", where="member", type="int *"), dict(sd.TYPE, name="f", where="member", type="struct int"),
        dict(sd.TYPE, name="g", where="member", type="_Atomic(int)"), dict(sd.TYPE, name="h", where="member", type="_Atomic ( long ) x"),
        dict(sd.TYPE, name="i", where="member", type="_Atomic(int"), dict(sd.TYPE, name="j", where="member", type="int [4]"),
        dict(sd.TYPE, name="k", where="member", type="int [x] [y]"), dict(sd.TYPE, name="l", where="member", type="[int] x"),
        dict(sd.TYPE, name="count_t", where="typedef", type="int"), dict(sd.TYPE, name="m", where="member", type="count_t"),
        dict(sd.TYPE, name="n", where="member", type="const count_t"), dict(sd.TYPE, name="o", where="member", type="count_t [2]"),
        dict(sd.TYPE, name="main", where="return", type="int"), dict(sd.TYPE, name="main#2", where="param", type="int"),
        dict(sd.TYPE, name="main", where="member", type="int"), dict(sd.TYPE, name="getter_t", where="typedef", type="long (void)"),
        dict(sd.TYPE, name="p", where="return", type="getter_t"), dict(sd.TYPE, name="fp_t", where="typedef", type="long (*)(void)"),
        dict(sd.TYPE, name="q", where="return", type="fp_t"), dict(sd.TYPE, name="r", where="return", type="count_t"),
        dict(sd.TYPE, name="s", where="typedef", type="int"), dict(sd.TYPE, name="t", where="member", type="x_Atomic(int)"),
        dict(sd.TYPE, name="u", where="member", type="signed char"), dict(sd.TYPE, name="v", where="member", type="1int"),
        dict(sd.TYPE, name="a", where="member", type="long", line=3), dict(sd.TYPE, name="", where="object", type="long long"),
        dict(sd.TYPE, name="w", where="return", type=" (void)"), dict(sd.TYPE, name="wt", where="typedef", type=" (void)"),
        dict(sd.TYPE, name="x", where="return", type="wt"), dict(sd.TYPE, name="multi", where="typedef", type="char"),
        dict(sd.TYPE, name="multi", where="typedef", type="short"), dict(sd.TYPE, name="y", where="object", type="multi"),
        dict(sd.TYPE, name="loop", where="typedef", type="loop"), dict(sd.TYPE, name="z", where="object", type="loop"),
        dict(sd.TYPE, name="z", where="return", type="loop"), dict(sd.TYPE, name="atom", where="member", type="_Atomic\u3000(unsigned)"),
        dict(sd.TYPE, name="atom2", where="member", type="\u00e9_Atomic(int)")])]),
    "struct-plain-integer-typedef-chain": case([module(declared_types=[
        dict(sd.TYPE, name="t%d" % index, where="typedef", type="t%d" % (index + 1)) for index in range(20)] + [
        dict(sd.TYPE, name="t20", where="typedef", type="int"), dict(sd.TYPE, name="deep", where="member", type="t0"),
        dict(sd.TYPE, name="shallow", where="member", type="t5"), dict(sd.TYPE, name="ret", where="return", type="t3"),
        dict(sd.TYPE, name="fr%d" % 0, where="typedef", type="fr1"), dict(sd.TYPE, name="fr1", where="typedef", type="unsigned (int)"),
        dict(sd.TYPE, name="rf", where="return", type="fr0")])]),
    "struct-platform": case([
        module("//app:a", [fn("main")], kind="c_binary", deps=["//core:core"]),
        module("//app:b", [fn("main")], kind="c_binary", deps=["//util:util", "//core:core_test"]),
        module("//app:c", [fn("main")], kind="c_binary", gate_files=["rt/platform.h"]),
        module("//app:sim", [fn("main")], kind="c_sim"), module("//app:so", [fn("main")], kind="c_android_so"),
        module("//core:core", gate_files=["rt/other.h"], deps=["//util:util"]),
        module("//util:util", gate_files=["rt/platform.h"], deps=["//core:core"]),
        module("//core:core_test", [fn("t")], kind="c_test", gate_files=["rt/platform.h"])]),
}

CONSISTENCY = {
    "struct-consistency": case([module(deps=["//x:missing", "gate//rt:require", "gate//third_party/lvgl:lvgl", "//util:util",
                                             "//core:core_test"]),
                                module("//util:util"), module("//core:core_test", [fn("t")], kind="c_test", deps=["//y:gone"])],
                               plan={"every": ["//core:core"], "header_only": [], "modules": ["//core:core"], "built": ["//core:core"]},
                               policy=POLICY + '[module."//p:p"]\n[module."//util:util"]\n'),
    "struct-build-failed": case([module()], plan={"every": ["//core:core", "//a:a"], "header_only": [],
                                                  "modules": ["//a:a", "//core:core", "//b:b", "//a:a"], "built": ["//core:core", "//x:x"]}),
    "struct-build-failed-all": case([module()], plan={"every": [], "header_only": [], "modules": ["//a:a"], "built": []}),
    "struct-built-without-facts": case([module()], plan={"every": [], "header_only": [], "modules": ["//core:core", "//q:q"],
                                                         "built": ["//q:q", "//core:core"]}),
    "struct-no-modules-list": case([], plan={"every": [], "header_only": [], "modules": [], "built": None}),
    "struct-no-modules-string": case([], plan={"every": [], "header_only": [], "modules": "", "built": None}),
    "struct-no-modules-zero": case([], plan={"every": [], "header_only": [], "modules": 0.0}),
    "struct-no-modules-null": case([], plan={"every": [], "header_only": [], "modules": None}),
    "struct-no-modules-dict": case([], plan={"every": [], "header_only": [], "modules": {}}),
}


def plan_with(**extra):
    return dict({"every": ["//core:core"], "header_only": [], "modules": ["//core:core"], "built": ["//core:core"]}, **extra)


PLANS = {
    "struct-plan-list": case(plan=[]), "struct-plan-string": case(plan="x"), "struct-plan-invalid": case(plan=b"{"),
    "struct-plan-missing": case(inputs={"plan": "nowhere.json"}), "struct-plan-null-role": case(inputs={"plan": None}),
    "struct-plan-no-every": case(plan={"header_only": [], "modules": [], "built": []}),
    "struct-every-number": case(plan=plan_with(every=3)), "struct-every-unhashable": case(plan=plan_with(every=["//core:core", []])),
    "struct-every-string": case(plan=plan_with(every="//core:core")), "struct-every-dict": case(plan=plan_with(every={"//core:core": 1})),
    "struct-every-mixed": case(plan=plan_with(every=[1, None, 2.5, True]), policy=POLICY + '[module."//b:b"]\n'),
    "struct-no-header-only": case(plan={"every": [], "modules": []}),
    "struct-header-only-number": case(plan=plan_with(header_only=5)),
    "struct-header-only-string": case(plan=plan_with(header_only="ab")),
    "struct-header-only-dict": case(plan=plan_with(header_only={"//k:k": 1})),
    "struct-header-module-list": case(plan=plan_with(header_only=[[]])),
    "struct-header-module-no-headers": case(plan=plan_with(header_only=[{"label": "//k:k"}])),
    "struct-header-headers-number": case(plan=plan_with(header_only=[{"label": "//k:k", "headers": 1}])),
    "struct-header-pair-short": case(plan=plan_with(header_only=[{"label": "//k:k", "headers": [["a.h"]]}])),
    "struct-header-pair-long": case(plan=plan_with(header_only=[{"label": "//k:k", "headers": [["a", "b", "c"]]}])),
    "struct-header-pair-number": case(plan=plan_with(header_only=[{"label": "//k:k", "headers": [7]}])),
    "struct-header-pair-string": case(plan=plan_with(header_only=[{"label": "//k:k", "headers": ["ab"]}]), tree={"b": b"#line 1\n"}),
    "struct-header-relative-number": case(plan=plan_with(header_only=[{"label": "//k:k", "headers": [["a.h", 3]]}])),
    "struct-header-relative-null": case(plan=plan_with(header_only=[{"label": "//k:k", "headers": [["a.h", None]]}])),
    "struct-header-relative-list": case(plan=plan_with(header_only=[{"label": "//k:k", "headers": [["a.h", ["x"]]]}])),
    "struct-header-missing": case(plan=plan_with(header_only=[{"label": "//k:k", "headers": [["a.h", "kit/a.h"]]}])),
    "struct-header-missing-no-label": case(plan=plan_with(header_only=[{"headers": [["a.h", "kit/a.h"]]}]), tree={"kit/a.h": b""}),
    "struct-header-directory": case(plan=plan_with(header_only=[{"label": "//k:k", "headers": [["a.h", "kit"]]}]), tree={"kit/a.h": b""}),
    "struct-header-outside": case(plan=plan_with(header_only=[{"label": "//k:k", "headers": [["../x.h", "../plan.json"]]}])),
    "struct-header-outside-no-label": case(plan=plan_with(header_only=[{"headers": [["x", "../plan.json"]]}])),
    "struct-header-outside-label-number": case(plan=plan_with(header_only=[{"label": [1, "a"], "headers": [[{"n": None}, "/etc/hostname"]]}])),
    "struct-header-is-tree": case(plan=plan_with(header_only=[{"label": "//k:k", "headers": [["t", "."]]}])),
    "struct-header-dots": case(plan=plan_with(header_only=[{"label": 5, "headers": [["t", "kit/../kit/./a.h"], ["u", "kit//a.h"]]}]),
                               tree={"kit/a.h": b"# 1 \"x\"\n"}),
    "struct-header-symlink-inside": case(plan=plan_with(header_only=[{"label": "//k:k", "headers": [["t", "kit/link.h"]]}]),
                                         tree={"kit/a.h": b"%: 7\n"}, links={"tree/kit/link.h": "a.h"}),
    "struct-header-symlink-outside": case(plan=plan_with(header_only=[{"label": "//k:k", "headers": [["t", "kit/link.h"]]}]),
                                          tree={"kit/a.h": b""}, links={"tree/kit/link.h": "../../plan.json"}),
    "struct-header-symlink-loop": case(plan=plan_with(header_only=[{"label": "//k:k", "headers": [["t", "kit/l1/x.h"]]}]),
                                       tree={"kit/a.h": b""}, links={"tree/kit/l1": "l2", "tree/kit/l2": "l1"}),
    "struct-header-nul": case(plan=plan_with(header_only=[{"label": "//k:k", "headers": [["t", "kit/a\u0000.h"]]}])),
    "struct-modules-number": case(plan=plan_with(modules=3)), "struct-modules-true": case(plan=plan_with(modules=True)),
    "struct-modules-missing": case(plan={"every": [], "header_only": []}),
    "struct-modules-string": case(plan=plan_with(modules="ab", built=["a"])),
    "struct-modules-dict": case(plan=plan_with(modules={"//core:core": 1, "//z:z": 2})),
    "struct-modules-unhashable": case(plan=plan_with(modules=["//core:core", ["x"]])),
    "struct-modules-dict-item": case(plan=plan_with(modules=[{}])),
    "struct-built-missing": case(plan={"every": [], "header_only": [], "modules": ["//core:core"]}),
    "struct-built-number": case(plan=plan_with(built=1)), "struct-built-unhashable": case(plan=plan_with(built=[[1]])),
    "struct-built-string": case(plan=plan_with(built="//core:core")),
    "struct-label-number": case(plan=plan_with(modules=[1, True, 1.0, 2], built=[True, 2.0])),
    "struct-label-null": case(plan=plan_with(modules=[None], built=[None])),
    "struct-label-float": case(plan=plan_with(modules=[1.5], built=[1.5])),
    "struct-label-exponent": case(plan=plan_with(modules=[1e-05], built=[1e-05])),
    "struct-label-big-exponent": case(plan=plan_with(modules=[1e20], built=[1e20])),
    "struct-label-infinite": case(plan=b'{"every": [], "header_only": [], "modules": ["//core:core", 1e400], "built": [1e400, "//core:core"]}'),
    "struct-label-negative": case(plan=plan_with(modules=[-5, -0.0], built=[-5, 0])),
    "struct-label-big-int": case(plan=plan_with(modules=[10 ** 30], built=[10 ** 30])),
    "struct-label-bool": case(plan=plan_with(modules=[False], built=[0])),
    "struct-label-twice": case(plan=plan_with(modules=["//core:core", "//core:core"])),
    "struct-label-bad": case(plan=plan_with(modules=["core"], built=["core"])),
    "struct-label-quotes": case(plan=plan_with(modules=['//a:"b\\\n'], built=['//a:"b\\\n'])),
    "struct-label-unicode": case(plan=plan_with(modules=["//\u00e9:x"], built=["//\u00e9:x"])),
    "struct-label-astral": case(plan=plan_with(modules=["//a:\U0001f600"], built=["//a:\U0001f600"])),
    "struct-label-surrogate": case(plan=b'{"every": [], "header_only": [], "modules": ["//a:\\ud800"], "built": ["//a:\\ud800"]}'),
    "struct-label-control": case(plan=plan_with(modules=["//a:\u0001"], built=["//a:\u0001"])),
    "struct-label-delete": case(plan=plan_with(modules=["//a:\u007f"], built=["//a:\u007f"])),
    "struct-label-ok-and-bad": case(plan=plan_with(modules=["//core:core", "x", "//b:b"], built=["//b:b", "x", "//core:core"])),
    "struct-structure-null-role": case(inputs={"structure": None}),
    "struct-structure-null-role-none-built": case(inputs={"structure": None}, plan=plan_with(built=[])),
    "struct-structure-missing-dir": case(inputs={"structure": "nowhere"}),
    "struct-structure-empty-dir": case([], dirs=["structure"]),
    "struct-structure-invalid": case([b"{"]),
    "struct-structure-defect": case([sd.structure(extra=1)]),
    "struct-structure-twice": case([sd.structure(), sd.structure()]),
    "struct-tree-null-role": case(inputs={"tree": None}),
    "struct-tree-missing": case(inputs={"tree": "nowhere"}),
}

POLICIES = {
    "struct-policy-missing": case(policy=None), "struct-policy-directory": case(policy=None, inputs={"policy": "tree"}),
    "struct-policy-invalid": case(policy="[module\n"), "struct-policy-not-utf8": case(policy=b'x = "\xff"\n'),
    "struct-policy-module-number": case(policy="module = 1\n"), "struct-policy-module-value": case(policy='[module]\n"//a:a" = 1\n'),
    "struct-policy-module-array": case(policy="[[module]]\nx = 1\n"), "struct-policy-empty": case(policy=""),
    "struct-policy-global-number": case(policy="global = 1\n"), "struct-policy-global-list": case(policy="global = []\n"),
    "struct-policy-global-string": case(policy='global = "x"\n'), "struct-policy-global-bool": case(policy="global = true\n"),
    "struct-policy-global-float": case(policy="global = 1.5\n"),
    "struct-policy-unions-string": case(policy='[global]\nallow_unions = "//core:core"\n'),
    "struct-policy-unions-number": case(policy="[global]\nallow_unions = [1]\n"),
    "struct-policy-unions-table": case(policy="[global.allow_unions]\n"),
    "struct-policy-before-plan": case(policy="module = 1\n", plan=[]),
    "struct-policy-unions-before-every": case(policy="[global]\nallow_unions = 1\n", plan={}),
    "struct-policy-other-modules": case(policy=POLICY + '[module."//z:z"]\nx = 1\n[module."weird"]\n[module."//a:a"]\n'),
    "struct-policy-arrays-494": case(policy="x = " + "[" * 494 + "1" + "]" * 494 + "\n"),
    "struct-policy-arrays-495": case(policy="x = " + "[" * 495 + "1" + "]" * 495 + "\n"),
    "struct-policy-tables-329": case(policy="x = " + "{a = " * 329 + "1" + "}" * 329 + "\n"),
    "struct-policy-tables-330": case(policy="x = " + "{a = " * 330 + "1" + "}" * 330 + "\n"),
}

LEX = {
    "struct-refused-marker": headers_case('# 1 "x.c"\n', '#line 3\n# 12 "y" 1 3\n', '%:7 "z"\n', '??= 8\n', ' \t#\f\v9\n'),
    "struct-refused-spliced": headers_case('#\\\n 1 "x"\n', '#\\  \t\n2\n', '/* a */ # /* b\n */ 3\n', '#\\\r\n4\n', 'x\\\n# 5\n'),
    "struct-refused-unicode": headers_case('\u00a0#include <x.h>\n', '#\u2003define X\n', '#define\u3000X\n', '\\u0020#pragma once\n',
                                           '#\\U00000020x\n', '#\\u{20}if 1\n', '#\\N{SPACE}if\n', '\u180e#x\n', '\u0000#x\n',
                                           '\x1c#x\n', '\\u12#x\n', '#\\u{x\n'),
    "struct-refused-both": headers_case('\u00a0# 1 "a"\n#\u2000 2\n', '#  \u00a0  12\n'),
    "struct-refused-open-comment": headers_case('int x;\n/* open\n# 1 "x"\n', '/*/\n', 'a /* b */ c /*\n'),
    "struct-refused-not-open-in-raw": headers_case('#error a /* b\n# 1\n', '#warning /*\n#\u00a0x\n', '# error\u00a0/* x\n# 3\n', probe="\n# 99\n"),
    "struct-refused-raw-corners": headers_case('#errorx /*\n', '#error/*x\n*/\n', '#error$ /*\n', '#\\u0041error /*\n#error_ /*\n',
                                               '#warning\u00e9 /*\n', '#warning\u0660 /*\n', '#error\\\n /*\n# 7\n', probe="\n# 99\n"),
    "struct-refused-header-names": headers_case('#include <a/*b>\n# 1\n', '#include<x//y>\n#2\n', '#  include_next <a/*>\n',
                                                '#import <x/*y\n# 4\n', '#pragma GCC dependency <a/*>\n', '#pragma  clang\tdependency <b/*>\n',
                                                '#embed <c/*>\n', '#__include_macros <d/*>\n', '#include "q/*"\n',
                                                '#includex <a/*b>\n*/\n', '#define X <a/*b>\n*/\n', '#pragmaGCCdependency <x/*>\n', probe="\n# 99\n"),
    "struct-refused-has-include": headers_case('#if __has_include(<a/*b>)\n#endif\n', 'x = __has_include_next ( <a/*b> );\n',
                                               'x__has_include(<a/*b>)\n*/\n', '(__has_embed\\u0020(<x/*>))\n', '__has_include(\n<a/*>\n*/\n',
                                               '\u00e9__has_include(<a/*>\n*/\n', '+__has_include(<a/*>)\n', probe="\n# 99\n"),
    "struct-refused-literals": headers_case('"/*" # 1\n', "'/*' x\n# 2\n", '"a\\"/*"\n# 3\n', '"unterminated /*\n# 4\n',
                                            "'\\\\' /* */ \n#5\n", 'u8"x" L\'y\' "\\\n/*"\n# 6\n', probe="\n# 99\n"),
    "struct-refused-trigraphs": headers_case('??=include <a??/\n/*b>\n# 1\n', '??=error /*\n', '???=7\n', '??/\n# 8\n', '??< ??> ??( ??) ??! ??\' ??-\n'),
    "struct-refused-line-endings": headers_case(b'\xef\xbb\xbf# 1 "x"\r\n#\r 2\r\r\n# 3', b'\r\r\n# 4\r', b'\xef\xbb\xbf\xef\xbb\xbf# 5\n',
                                                b'a\\ \t\r\n# 6\n'),
    "struct-refused-bad-utf8": headers_case(b'\xff# 1\n', b'#\xc2 2\n', b'#\xe2\x80 3\n', b'\xed\xa0\x80#x\n', b'/*\xff*/# 5\n'),
    "struct-refused-comments": headers_case('// # 1\n# 2 // x\n', '/* x */# 3\n', '/**/#/**/4\n', '/*\n*/# 5\n', '//\\\n# 6\n',
                                            'a//b/*\n# 7\n', probe="\n# 99\n"),
    "struct-refused-empty": headers_case('', '\n', '#', '# ', '%:', '%', '\\', '??', '"', "'", '<', '/', '/*', '*/'),
    "struct-refused-two-modules": case(tree={"a/x.h": b"# 1\n", "b/y.h": b"\xc2\xa0#x\n", "a/z.h": b"/*"},
                                       header_only=[header("//a:a", "a/x.h", "a/z.h"), header("//b:b", "b/y.h", "a/x.h")]),
}

CASES = {}
for group in (RECURSION, LIMITS, INDIRECT, FACTS, CONSISTENCY, PLANS, POLICIES, LEX):
    CASES.update(group)
