"""Structure facts documents (rules/structure.bzl) for the gates that read them: `applicability` and `structure`.

`function`, `unit` and `structure` build a valid document; the cases vary one thing each (tests/differential.py).
"""


def function(name="core_add", **extra):
    document = {"name": name, "key": name, "static": False, "file": "core/core.c", "line": 3, "end_line": 5,
                "body_lines": 3, "split": False, "macro": False, "params": 2, "nesting": 0, "cyclomatic": 1,
                "statements": 1, "calls": [], "indirect": [], "refs": []}
    document.update(extra)
    return {key: value for key, value in document.items() if value is not ...}


def unit(src="core/core.c", **extra):
    document = {"src": src, "files": [file_fact(src), file_fact("core/core.h")], "functions": [function()], "refs": []}
    document.update(extra)
    return {key: value for key, value in document.items() if value is not ...}


def file_fact(path, lines=10, size=100, longest=40):
    return {"path": path, "lines": lines, "bytes": size, "longest_line": longest}


def structure(label="//core:core", kind="c_library", deps=(), units=None, srcs=None, **extra):
    units = [unit()] if units is None else units
    document = {"schema": 1, "label": label, "kind": kind, "deps": list(deps),
                "srcs": [u["src"] for u in units if isinstance(u, dict) and "src" in u] if srcs is None else srcs,
                "units": units}
    document.update(extra)
    return {key: value for key, value in document.items() if value is not ...}


def with_function(**extra):
    return structure(units=[unit(functions=[function(**extra)])])


def with_unit(**extra):
    return structure(units=[unit(**extra)])


CAST = {"file": "core/core.c", "line": 4, "kind": "narrowing", "from": "long", "to": "int"}
POINTER = {"file": "core/core.c", "line": 4, "kind": "byte-to-object", "from": "char *", "to": "int *"}
NAME = {"file": "core/core.c", "line": 3, "name": "core_add", "kind": "function", "scope": "file", "linkage": "external",
        "defined": True}
TYPE = {"file": "core/core.c", "line": 3, "name": "core_add", "where": "return", "type": "int32_t"}
CALL = {"to": "core_sub", "fp_args": False, "line": 4}
VENDOR = dict(CALL, lib="gate//third_party/lvgl:lvgl", passes=["cb"], opaque=False)

DOCUMENT_DEFECTS = {
    "list": [], "extra-key": structure(extra=1), "missing-srcs": structure(srcs=...), "schema-true": structure(schema=True),
    "schema-float": structure(schema=1.0), "schema-2": structure(schema=2), "label-number": structure(label=7),
    "label-bad": structure(label="core:core"), "kind-list": structure(kind=["c_library"]), "kind-third": structure(kind="c_third_party"),
    "deps-dict": structure(deps={}), "deps-bad": structure(deps=["nope"]), "deps-duplicate": structure(deps=["//a:a", "//a:a"]),
    "deps-number": structure(deps=[1]), "srcs-string": structure(srcs="core/core.c"), "units-dict": structure(units={}),
    "units-empty": structure(units=[], srcs=[]), "srcs-missing-one": structure(srcs=[]),
    "srcs-extra": structure(srcs=["core/core.c", "core/x.c"]), "srcs-duplicate": structure(srcs=["core/core.c", "core/core.c"]),
    "srcs-number": structure(srcs=[1]), "srcs-numbers": structure(srcs=[2, 1.5, True]), "srcs-mixed": structure(srcs=[1, "a"]),
    "srcs-mixed-reverse": structure(srcs=["a", 1]), "srcs-none": structure(srcs=[None, None]),
    "srcs-lists": structure(srcs=[[1], ["a"]]), "srcs-lists-ok": structure(srcs=[[2], [1, 3]]),
    "srcs-dicts": structure(srcs=[{}, {}]), "srcs-three": structure(srcs=["b", "a", 3]),
    "srcs-descending": structure(srcs=[3, 2, 1, "x"]),
    "unit-list": structure(units=[[]], srcs=[]), "unit-extra": with_unit(zz=1), "unit-missing-refs": with_unit(refs=...),
    "unit-files-dict": with_unit(files={}), "unit-file-extra": with_unit(files=[dict(file_fact("core/core.c"), x=1)]),
    "unit-file-empty-path": with_unit(files=[file_fact("")]), "unit-file-lines-negative": with_unit(files=[file_fact("core/core.c", -1)]),
    "unit-file-bytes-true": with_unit(files=[file_fact("core/core.c", size=True)]),
    "unit-file-longest-float": with_unit(files=[file_fact("core/core.c", longest=1.0)]),
    "unit-file-twice": with_unit(files=[file_fact("core/core.c"), file_fact("core/core.c")]),
    "unit-src-not-listed": with_unit(files=[file_fact("core/core.h")]), "unit-src-empty": structure(units=[unit(src="")], srcs=[""]),
    "unit-src-number": structure(units=[unit(src=3)], srcs=[3]), "unit-functions-null": with_unit(functions=None),
    "unit-refs-string": with_unit(refs="x"), "unit-ref-extra": with_unit(refs=[{"to": "f", "file": "a", "line": 1, "x": 1}]),
    "unit-ref-no-to": with_unit(refs=[{"file": "a", "line": 1}]), "unit-ref-empty-to": with_unit(refs=[{"to": "", "file": "a", "line": 1}]),
    "unit-ref-bad-type": with_unit(refs=[{"to": "f", "file": "a", "line": 1, "type": "int"}]),
    "unit-ref-type-number": with_unit(refs=[{"to": "f", "file": "a", "line": 1, "type": 5}]),
    "unit-conversions-dict": with_unit(conversions={}),
    "unit-conversion-kind": with_unit(conversions=[{"file": "a", "line": 1, "kind": "weird", "types": None}]),
    "unit-conversion-kind-list": with_unit(conversions=[{"file": "a", "line": 1, "kind": ["cast"], "types": None}]),
    "unit-conversion-types-string": with_unit(conversions=[{"file": "a", "line": 1, "kind": "cast", "types": "int ( )"}]),
    "unit-conversion-type-null": with_unit(conversions=[{"file": "a", "line": 1, "kind": "cast", "types": [None]}]),
    "unit-conversion-type-empty": with_unit(conversions=[{"file": "a", "line": 1, "kind": "cast", "types": [""]}]),
    "unit-conversion-type-before-file": with_unit(conversions=[{"file": "", "line": -1, "kind": "cast", "types": ["x"]}]),
    "unit-conversion-file-before-line": with_unit(conversions=[{"file": "", "line": -1, "kind": "union", "types": ["v ( )"]}]),
    "unit-pointer-cast-kind": with_unit(pointer_casts=[dict(POINTER, kind="narrowing")]),
    "unit-pointer-cast-from": with_unit(pointer_casts=[dict(POINTER, **{"from": ""})]),
    "unit-pointer-cast-to": with_unit(pointer_casts=[dict(POINTER, to=None)]),
    "unit-pointer-cast-missing": with_unit(pointer_casts=[{"file": "a"}]),
    "unit-int-cast-kind": with_unit(int_casts=[dict(CAST, kind=None)]),
    "unit-int-cast-line": with_unit(int_casts=[dict(CAST, line="4")]), "unit-int-casts-string": with_unit(int_casts="x"),
    "unit-union-tagged": with_unit(unions=[{"file": "a", "line": 1, "tagged": 1}]),
    "unit-union-file": with_unit(unions=[{"file": "", "line": 1, "tagged": True}]),
    "unit-name-kind": with_unit(names=[dict(NAME, kind="macro")]), "unit-name-scope": with_unit(names=[dict(NAME, scope=1)]),
    "unit-name-linkage": with_unit(names=[dict(NAME, linkage="weak")]), "unit-name-defined": with_unit(names=[dict(NAME, defined=0)]),
    "unit-name-name": with_unit(names=[dict(NAME, name="")]), "unit-name-order": with_unit(names=[dict(NAME, kind="x", scope="y")]),
    "unit-type-where": with_unit(declared_types=[dict(TYPE, where="global")]),
    "unit-type-name-empty": with_unit(declared_types=[dict(TYPE, name="")]),
    "unit-type-name-number": with_unit(declared_types=[dict(TYPE, name=1)]),
    "unit-type-type": with_unit(declared_types=[dict(TYPE, type="")]),
    "unit-gate-files": with_unit(gate_files=["rt/platform.h", ""]), "unit-gate-files-dict": with_unit(gate_files={}),
    "unit-nulls": with_unit(conversions=None, pointer_casts=None, unions=None, names=None, declared_types=None, gate_files=None, int_casts=None),
    "unit-int-casts-last": with_unit(int_casts=[{}], gate_files=[""]),
    "function-list": with_unit(functions=[[]]), "function-extra": with_function(zz=1), "function-missing": with_function(refs=...),
    "function-static": with_function(static=None), "function-split-string": with_function(split="no"),
    "function-body-null": with_function(body_lines=None), "function-body-zero": with_function(body_lines=0),
    "function-body-negative": with_function(body_lines=-1), "function-body-split": with_function(split=True),
    "function-split-ok": with_function(split=True, body_lines=None), "function-body-float": with_function(body_lines=2.0),
    "function-name": with_function(name=""), "function-key": with_function(key=None), "function-file": with_function(file=1),
    "function-line": with_function(line=-1), "function-end-line": with_function(end_line="5"), "function-macro": with_function(macro=1),
    "function-params": with_function(params=True), "function-nesting": with_function(nesting=-1),
    "function-cyclomatic": with_function(cyclomatic=1.5), "function-statements": with_function(statements=None),
    "function-big-numbers": with_function(line=10 ** 30, params=10 ** 25, body_lines=10 ** 20),
    "function-calls-dict": with_function(calls={}), "function-call-extra": with_function(calls=[dict(CALL, x=1)]),
    "function-call-target": with_function(calls=[dict(CALL, to="")]), "function-call-fp": with_function(calls=[dict(CALL, fp_args=0)]),
    "function-call-line": with_function(calls=[dict(CALL, line=None)]),
    "function-call-partial-vendor": with_function(calls=[dict(CALL, opaque=True, lib="x")]),
    "function-call-vendor": with_function(calls=[VENDOR]), "function-call-passes": with_function(calls=[dict(VENDOR, passes="cb")]),
    "function-call-pass-empty": with_function(calls=[dict(VENDOR, passes=["cb", ""])]),
    "function-call-lib": with_function(calls=[dict(VENDOR, lib="", passes=[1])]),
    "function-call-opaque": with_function(calls=[dict(VENDOR, opaque="no")]),
    "function-call-order": with_function(calls=[dict(CALL, to="", fp_args=1, line=-1)], name=""),
    "function-indirect-extra": with_function(indirect=[{"file": "a", "line": 1, "to": "f"}]),
    "function-indirect-type": with_function(indirect=[{"file": "a", "line": 1, "type": "int ( void"}]),
    "function-indirect-file": with_function(indirect=[{"file": "", "line": 1}]),
    "function-indirect-line": with_function(indirect=[{"file": "a", "line": True}]),
    "function-type-bad": with_function(type="int"), "function-type-ok": with_function(type="(x)"),
    "function-conversions-string": with_function(conversions="x"), "function-pointer-casts": with_function(pointer_casts=[{}]),
    "function-int-casts": with_function(int_casts=[dict(CAST, to="")]), "function-unions": with_function(unions=[{}]),
    "function-side-effect-kind": with_function(side_effects=[{"file": "a", "line": 1, "kind": "x"}]),
    "function-side-effect-file": with_function(side_effects=[{"file": "", "line": 1, "kind": "multiple"}]),
    "function-plain-char-context": with_function(plain_chars=[{"file": "a", "line": 1, "context": "x"}]),
    "function-plain-char-line": with_function(plain_chars=[{"file": "a", "line": -1, "context": "shift"}]),
    "function-type-keys-null": with_function(type=None, conversions=None, pointer_casts=None, int_casts=None, unions=None,
                                             side_effects=None, plain_chars=None),
}
