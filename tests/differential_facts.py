"""Edge cases of the gates that read the facts, the symbol policy and the third-party lists, recorded in tests/cases/judge.

`facts_case` builds a case of one of those gates: facts files (documents, or raw bytes), a policy (TOML text, with an
optional ram-budget.toml next to it) and the third-party directory; the cases below vary one thing each.
"""

import json

THIRD = {"third_party/ALLOWED_LABELS": b"gate//third_party/lvgl:lvgl\n",
         "third_party/ALLOWED_TEST_LABELS": b"gate//third_party/peer:peer\n",
         "third_party/RESERVED_PREFIXES": b"lv_\nLV_\n",
         "third_party/lvgl/LIFETIME_EXPORTS": b"lv_obj_delete\n",
         "third_party/lvgl/LIFETIME_TYPES": b"lv_obj_t\n",
         "third_party/lvgl/REGISTRATION_CALLS": b"lv_obj_add_event_cb\n"}
POLICY = ('[global]\ndeny = ["kill", "setjmp", "longjmp"]\ntrusted = ["gate//ctest:ctest"]\n'
          '[module."//core:core"]\nallow = ["memcpy"]\nexports = ["core_add"]\n'
          '[module."//core:core_test"]\nallow = []\n')
INPUTS = {"facts": "facts", "policy": "policy/policy.toml", "third_party": "third_party"}


def unit(name="core.c.o", **extra):
    document = {"attributes": [], "data": [], "defined": [], "guards": [], "identifiers": [], "line_directives": [],
                "mutable": [], "name": name, "pragmas": [], "system_includes": [], "undefined": [], "weak": []}
    document.update(extra)
    return document


def fact(label="//core:core", kind="c_library", deps=(), units=None, **top):
    document = {"deps": list(deps), "kind": kind, "label": label, "schema": 1, "system_libs": [],
                "units": [unit()] if units is None else units}
    document.update(top)
    return document


def site(name, file="core/core.c", line=3, **extra):
    return dict({"name": name, "file": file, "line": line}, **extra)


TEST = fact("//core:core_test", "c_test", ["//core:core", "gate//ctest:ctest"], [unit("core_test.c.o")])
CTEST = fact("gate//ctest:ctest", "c_library", [], [unit("ctest.c.o", defined=["main"])])


def facts_case(gate, documents=None, policy=POLICY, raw=None, files=None, inputs=None, **extra):
    """A case of GATE: the facts files are `documents` (then `raw`, {name: bytes}), the policy and the lists."""
    found = dict(THIRD)
    documents = [fact(), TEST, CTEST] if documents is None else documents
    for index, document in enumerate(documents):
        found["facts/%03d.json" % index] = json.dumps(document).encode()
    found.update({"facts/" + name: data for name, data in (raw or {}).items()})
    if policy is not None:
        found["policy/policy.toml"] = policy.encode() if isinstance(policy, str) else policy
    found.update(files or {})
    case = {"gate": gate, "files": {name: data for name, data in found.items() if data is not None},
            "inputs": dict(INPUTS, **(inputs or {}))}
    case.update(extra)
    return case


def semantic(documents=None, **extra):
    return facts_case("semantic-suppressions", documents, **extra)


def core_unit(**extra):
    return [fact(units=[unit(**extra)]), TEST, CTEST]


def identifiers(*names, kind="c_library", label="//core:core", deps=(), **extra):
    return [fact(label, kind, deps, [unit(identifiers=[site(name, **extra) for name in names])]), TEST, CTEST]


def policy_with(module="", glob='deny = ["kill", "setjmp"]\ntrusted = ["gate//ctest:ctest"]\n', top=""):
    return top + "[global]\n" + glob + '[module."//core:core"]\nallow = ["memcpy"]\n' + module


LOADER_CASES = {
    "facts-missing-dir": semantic(inputs={"facts": "nowhere"}),
    "facts-empty-dir": semantic([], dirs=["facts"]),
    "facts-stray-file": semantic(raw={"README": b"x"}),
    "facts-subdirectory": semantic(raw={"sub.json/x": b"{}"}),
    "facts-symlink": semantic(links={"facts/link.json": "000.json"}),
    "facts-invalid-json": semantic(raw={"bad.json": b'{"schema": 1,}'}),
    "facts-bad-utf8": semantic(raw={"bad.json": b'{"label": "\xff"}'}),
    "facts-duplicate-key": semantic(raw={"bad.json": b'{"a": 1, "a": 2}'}),
    "facts-nan": semantic(raw={"bad.json": b'{"a": NaN}'}),
    "facts-deep": semantic(raw={"deep.json": b"[" * 100000}),
    "facts-document-list": semantic([["system_libs"]]),
    "facts-document-list-plain": semantic([[1, "x"]]),
    "facts-document-string": semantic(["a system_libs b"]),
    "facts-document-string-plain": semantic(["plain"]),
    "facts-document-int": semantic([5]),
    "facts-document-null": semantic([None]),
    "facts-document-true": semantic([True]),
    "facts-document-float": semantic([1.5]),
    "facts-extra-key": semantic([dict(fact(), extra=1)]),
    "facts-missing-key": semantic([{k: v for k, v in fact().items() if k != "deps"}]),
    "facts-schema-2": semantic([fact(schema=2)]),
    "facts-schema-float": semantic([fact(schema=1.0)]),
    "facts-schema-true": semantic([fact(schema=True)]),
    "facts-schema-string": semantic([fact(schema="1")]),
    "facts-bad-label": semantic([fact("core:core")]),
    "facts-label-number": semantic([fact(7)]),
    "facts-label-unicode": semantic([fact("//cöre:core")]),
    "facts-bad-kind": semantic([fact(kind="c_rust")]),
    "facts-kind-list": semantic([fact(kind=["c_library"])]),
    "facts-deps-string": semantic([fact(deps="//a:b")]),
    "facts-deps-bad": semantic([fact(deps=["//a:b", "nolabel"])]),
    "facts-deps-duplicate": semantic([fact(deps=["//a:b", "//a:b"])]),
    "facts-units-dict": semantic([fact(units={})]),
    "facts-unit-no-mutable": semantic([fact(units=[{k: v for k, v in unit().items() if k != "mutable"}])]),
    "facts-unit-list": semantic([fact(units=[[]])]),
    "facts-third-party-bare": semantic([fact("gate//third_party/lvgl:lvgl", "c_third_party",
                                            units=[{k: v for k, v in unit().items() if k not in
                                                    ("mutable", "data", "guards", "system_includes")}])]),
    "facts-third-party-unit-list": semantic([fact("gate//third_party/lvgl:lvgl", "c_third_party", units=[[]])]),
    "facts-no-system-libs": semantic([{k: v for k, v in fact().items() if k != "system_libs"}]),
    "facts-system-libs-unknown": semantic([fact(system_libs=["pthread", "z"])]),
    "facts-system-libs-binary": semantic([fact(kind="c_binary", system_libs=["pthread"])]),
    "facts-system-libs-duplicate": semantic([fact(system_libs=["log", "log"])]),
    "facts-system-libs-bad-name": semantic([fact(system_libs=["a b"])]),
    "facts-weak-undefined": semantic(core_unit(weak=["x"])),
    "facts-mutable-undefined": semantic(core_unit(defined=["a"], mutable=["b"])),
    "facts-defined-duplicate": semantic(core_unit(defined=["a", "a"])),
    "facts-defined-bad": semantic(core_unit(defined=["a-b"])),
    "facts-defined-symbols": semantic(core_unit(defined=["a.b", "x$y", "z@GLIBC_2.2", "é"])),
    "facts-undefined-number": semantic(core_unit(undefined=[1])),
    "facts-data-dict": semantic(core_unit(data={})),
    "facts-data-section": semantic(core_unit(data=[{"name": "x", "size": 1, "section": "text", "local": True}])),
    "facts-data-local": semantic(core_unit(data=[{"name": "x", "size": 1, "section": "bss", "local": 1}])),
    "facts-data-size": semantic(core_unit(data=[{"name": "x", "size": -1, "section": "bss", "local": True}])),
    "facts-data-size-and-section": semantic(core_unit(data=[{"name": "x", "size": -1, "section": "x", "local": True}])),
    "facts-data-name": semantic(core_unit(data=[{"name": "", "size": 1, "section": "bss", "local": True}])),
    "facts-data-keys": semantic(core_unit(data=[{"name": "x"}])),
    "facts-identifiers-dict": semantic(core_unit(identifiers={})),
    "facts-identifier-keys": semantic(core_unit(identifiers=[{"name": "asm"}])),
    "facts-identifier-gate": semantic(core_unit(identifiers=[site("asm", gate=1)])),
    "facts-identifier-gate-and-line": semantic(core_unit(identifiers=[site("asm", line=-1, gate=1)])),
    "facts-identifier-line-bool": semantic(core_unit(identifiers=[site("asm", line=True)])),
    "facts-identifier-line-float": semantic(core_unit(identifiers=[site("asm", line=3.0)])),
    "facts-identifier-line-big": semantic(core_unit(identifiers=[site("asm", line=10 ** 30)])),
    "facts-identifier-line-negative-zero": semantic(raw={"z.json": json.dumps(fact("//z:z", units=[unit(
        identifiers=[site("asm", line=12345)])])).replace("12345", "-0").encode()}),
    "facts-identifier-name-number": semantic(core_unit(identifiers=[site(5)])),
    "facts-pragma-order": semantic(core_unit(pragmas=[{"text": 1, "file": 2, "line": -1}])),
    "facts-pragma-text": semantic(core_unit(pragmas=[{"text": 1, "file": "f", "line": 1}])),
    "facts-pragmas-string": semantic(core_unit(pragmas="x")),
    "facts-attributes-null": semantic(core_unit(attributes=None)),
    "facts-attribute-keys": semantic(core_unit(attributes=[{"text": "x", "file": "f", "line": 1}])),
    "facts-line-directives-int": semantic(core_unit(line_directives=3)),
    "facts-guards-bad": semantic(core_unit(guards=[{"file": "f", "line": 1, "function": None}])),
    "facts-guards-dict": semantic(core_unit(guards={})),
    "facts-includes-bad": semantic(core_unit(system_includes=[{"name": "x", "file": "f"}])),
    "facts-includes-string": semantic(core_unit(system_includes="x")),
    "facts-libc-calls-bad": semantic(core_unit(libc_calls=[{"name": "x", "file": "f", "line": "1"}])),
    "facts-libc-calls-int": semantic(core_unit(libc_calls=1)),
    "facts-stored-bad": semantic(core_unit(stored=[site("member")])),
    "facts-stored-good": semantic(core_unit(stored=[site("member x"), site("typedef _T9")])),
    "facts-stored-list": semantic(core_unit(stored=None)),
    "facts-escapes-bad": semantic(core_unit(escapes=[site("call 9x")])),
    "facts-escapes-good": semantic(core_unit(escapes=[site("return"), site("store"), site("call f")])),
    "facts-escapes-dict": semantic(core_unit(escapes={})),
    "facts-unit-name-number": semantic(core_unit(name=3)),
    "facts-unit-duplicate": semantic([fact(units=[unit(), unit()])]),
    "facts-unit-extra-key": semantic(core_unit(extra=[])),
    "facts-second-file": semantic([fact(), fact()]),
    "facts-order-by-label": semantic([fact("//z:z", units=[unit(pragmas=[{"text": "z", "file": "f", "line": 1}])]),
                                      fact("//a:a", units=[unit(pragmas=[{"text": "a", "file": "f", "line": 1}])])]),
    "policy-missing": semantic(policy=None),
    "policy-bad-toml": semantic(policy="[global\n"),
    "policy-bad-utf8": semantic(policy=b"[global]\ndeny = [\"\xff\"]\n"),
    "policy-top-extra": semantic(policy=policy_with(top="zeta = 1\n")),
    "policy-no-global": semantic(policy='[module."//core:core"]\n'),
    "policy-global-extra": semantic(policy=policy_with(glob='deny = []\nextra = 1\n')),
    "policy-no-deny": semantic(policy=policy_with(glob='trusted = []\n')),
    "policy-deny-bad": semantic(policy=policy_with(glob='deny = ["a b"]\n')),
    "policy-deny-duplicate": semantic(policy=policy_with(glob='deny = ["a", "a"]\n')),
    "policy-trusted-bad": semantic(policy=policy_with(glob='deny = []\ntrusted = ["ctest"]\n')),
    "policy-module-not-table": semantic(policy='[global]\ndeny = []\nmodule = 1\n'),
    "policy-unions-unlisted": semantic(policy=policy_with(glob='deny = []\nallow_unions = ["//x:y"]\n')),
    "policy-unions-listed": semantic(policy=policy_with(glob='deny = []\nallow_unions = ["//core:core"]\n')),
    "policy-unions-string": semantic(policy=policy_with(glob='deny = []\nallow_unions = "//core:core"\n')),
    "policy-cast-module-list": semantic(policy=policy_with(glob='deny = []\ncast_module = ["//core:core"]\n')),
    "policy-cast-module-table": semantic(policy=policy_with(glob='deny = []\ncast_module = {}\n')),
    "policy-cast-module-number": semantic(policy=policy_with(glob='deny = []\ncast_module = 1\n')),
    "policy-cast-module-listed": semantic(policy=policy_with(glob='deny = []\ncast_module = "//core:core"\n')),
    "policy-bad-module-label": semantic(policy=policy_with('[module."core"]\n')),
    "policy-module-not-dict": semantic(policy=policy_with('[module]\n"//x:y" = 1\n')),
    "policy-module-extra-key": semantic(policy=policy_with('zeta = 1\n')),
    "policy-module-flag": semantic(policy=policy_with('allow_mutable_data = 1\n')),
    "policy-module-owns": semantic(policy=policy_with('owns_ui_objects = "yes"\n')),
    "policy-exports-bad": semantic(policy=policy_with('exports = [1]\n')),
    "policy-exempt-not-denied": semantic(policy=policy_with('deny_exempt = ["open", "kill", "abc"]\n')),
    "policy-builtins-unguarded": semantic(policy=policy_with('allow_builtins = ["__builtin_alloca"]\n')),
    "policy-extensions-bad": semantic(policy=policy_with('allow_extensions = ["asm"]\n')),
    "policy-third-party-bad": semantic(policy=policy_with('third_party = ["lvgl"]\n')),
    "policy-system-libs-bad": semantic(policy=policy_with('system_libs = ["z"]\n')),
    "policy-allow-duplicate": semantic(policy='[global]\ndeny = []\n[module."//core:core"]\nallow = ["a", "a"]\n'),
    "policy-guards-negative": semantic(policy=policy_with('guards = -1\n')),
    "policy-guards-bool": semantic(policy=policy_with('guards = true\n')),
    "policy-trusted-and-listed": semantic(policy=policy_with(glob='deny = []\ntrusted = ["//core:core", "//a:b"]\n')),
    "policy-level-key": semantic(policy=policy_with('level = "L2"\n')),
    "policy-perf-not-table": semantic(policy=policy_with('perf = 1\n')),
    "policy-perf-bad-name": semantic(policy=policy_with('[module."//core:core".perf.Lookup]\n')),
    "policy-perf-keys": semantic(policy=policy_with('[module."//core:core".perf.lookup]\nclass = "O(1)"\n')),
    "policy-perf-order": semantic(policy=policy_with('[module."//core:core".perf.zz]\nx = 1\n'
                                                     '[module."//core:core".perf.aa]\ny = 1\n')),
    "policy-perf-class": semantic(policy=policy_with('[module."//core:core".perf.lookup]\nclass = "O(n^2)"\nsizes = [1, 2]\n'
                                                     'seed = 1\nsrcs = {"a.c" = "x"}\n')),
    "policy-perf-srcs-empty": semantic(policy=policy_with('[module."//core:core".perf.lookup]\nclass = "O(1)"\nsizes = [1, 2]\n'
                                                          'seed = 1\nsrcs = {}\n')),
    "policy-perf-src-path": semantic(policy=policy_with('[module."//core:core".perf.lookup]\nclass = "O(1)"\nsizes = [1, 2]\n'
                                                        'seed = 1\nsrcs = {"a/../b.c" = "x"}\n')),
    "policy-perf-src-suffix": semantic(policy=policy_with('[module."//core:core".perf.lookup]\nclass = "O(1)"\nsizes = [1, 2]\n'
                                                          'seed = 1\nsrcs = {"a.h" = "x"}\n')),
    "policy-perf-src-colon": semantic(policy=policy_with('[module."//core:core".perf.lookup]\nclass = "O(1)"\nsizes = [1, 2]\n'
                                                         'seed = 1\nsrcs = {"a:b.c" = "x", "@b.c" = "y"}\n')),
    "policy-perf-src-blank": semantic(policy=policy_with('[module."//core:core".perf.lookup]\nclass = "O(1)"\nsizes = [1, 2]\n'
                                                         'seed = 1\nsrcs = {"a.c" = " \\t\\n\\u3000\\u2028\\u0085"}\n')),
    "policy-perf-src-number": semantic(policy=policy_with('[module."//core:core".perf.lookup]\nclass = "O(1)"\nsizes = [1, 2]\n'
                                                          'seed = 1\nsrcs = {"a.c" = 1}\n')),
    "policy-perf-sizes": semantic(policy=policy_with('[module."//core:core".perf.lookup]\nclass = "O(1)"\nsizes = [2, 2]\n'
                                                     'seed = 1\nsrcs = {"a.c" = "x"}\n')),
    "policy-perf-sizes-zero": semantic(policy=policy_with('[module."//core:core".perf.lookup]\nclass = "O(1)"\nsizes = [0, 2]\n'
                                                          'seed = 1\nsrcs = {"a.c" = "x"}\n')),
    "policy-perf-sizes-big": semantic(policy=policy_with('[module."//core:core".perf.lookup]\nclass = "O(1)"\n'
                                                         'sizes = [1, 99999999999999999999, 999999999999999999999]\n'
                                                         'seed = 18446744073709551615\nsrcs = {"a.c" = "x"}\n')),
    "policy-perf-seed-big": semantic(policy=policy_with('[module."//core:core".perf.lookup]\nclass = "O(1)"\nsizes = [1, 2]\n'
                                                        'seed = 18446744073709551616\nsrcs = {"a.c" = "x"}\n')),
    "policy-perf-seed-bool": semantic(policy=policy_with('[module."//core:core".perf.lookup]\nclass = "O(1)"\nsizes = [1, 2]\n'
                                                         'seed = true\nsrcs = {"a.c" = "x"}\n')),
    "policy-ram-budget": semantic(files={"policy/ram-budget.toml": b'[binary."//core:core"]\nmax_bytes = 8\n'}),
    "policy-ram-budget-extra": semantic(files={"policy/ram-budget.toml": b'x = 1\n'}),
    "policy-ram-budget-label": semantic(files={"policy/ram-budget.toml": b'[binary."core"]\nmax_bytes = 8\n'}),
    "policy-ram-budget-keys": semantic(files={"policy/ram-budget.toml": b'[binary."//a:b"]\nmax_bytes = 8\nmin = 1\n'}),
    "policy-ram-budget-negative": semantic(files={"policy/ram-budget.toml": b'[binary."//a:b"]\nmax_bytes = -8\n'}),
    "policy-ram-budget-binary-list": semantic(files={"policy/ram-budget.toml": b'binary = []\n'}),
    "policy-ram-budget-bad-toml": semantic(files={"policy/ram-budget.toml": b'[binary\n'}),
    "policy-ram-budget-bad-utf8": semantic(files={"policy/ram-budget.toml": b'x = "\xff"\n'}),
    "policy-ram-budget-directory": semantic(files={"policy/ram-budget.toml/x": b''}),
    "policy-nested-494": semantic(policy="x = " + "[" * 494 + "1" + "]" * 494 + "\n"),
    "policy-nested-495": semantic(policy="x = " + "[" * 495 + "1" + "]" * 495 + "\n"),
    "policy-ram-budget-nested-493": semantic(files={"policy/ram-budget.toml": ("x = " + "[" * 493 + "1" + "]" * 493 + "\n").encode()}),
    "policy-ram-budget-nested-494": semantic(files={"policy/ram-budget.toml": ("x = " + "[" * 494 + "1" + "]" * 494 + "\n").encode()}),
    "policy-ram-budget-tables-328": semantic(files={"policy/ram-budget.toml": ("x = " + "{a = " * 328 + "1" + "}" * 328 + "\n").encode()}),
    "policy-ram-budget-tables-329": semantic(files={"policy/ram-budget.toml": ("x = " + "{a = " * 329 + "1" + "}" * 329 + "\n").encode()}),
    "policy-ram-budget-strings-492": semantic(files={"policy/ram-budget.toml": ("x = " + "[" * 492 + '"s"' + "]" * 492 + "\n").encode()}),
    "policy-ram-budget-strings-493": semantic(files={"policy/ram-budget.toml": ("x = " + "[" * 493 + '"s"' + "]" * 493 + "\n").encode()}),
    "policy-ram-budget-empty-tables-493": semantic(files={"policy/ram-budget.toml": ("x = " + "[" * 493 + "{}" + "]" * 493 + "\n").encode()}),
    "policy-ram-budget-empty-tables-492": semantic(files={"policy/ram-budget.toml": ("x = " + "[" * 492 + "{}" + "]" * 492 + "\n").encode()}),
    "policy-big-integer-limit": semantic(policy="x = " + "1" * 4301 + "\n"),
    "policy-ram-budget-big-integer-limit": semantic(files={"policy/ram-budget.toml": ("x = " + "1" * 4301 + "\n").encode()}),
    "policy-ram-budget-big-integer-bad-utf8": semantic(files={"policy/ram-budget.toml": b"x = \"\xff\"\ny = " + b"1" * 4301 + b"\n"}),
    "third-party-missing": semantic(inputs={"third_party": "nowhere"}),
    "third-party-no-allowed": semantic(files={"third_party/ALLOWED_LABELS": None}),
    "third-party-bad-label": semantic(files={"third_party/ALLOWED_LABELS": b"gate//third_party/LV:lv\n"}),
    "third-party-no-newline": semantic(files={"third_party/ALLOWED_LABELS": b"gate//third_party/lvgl:lvgl"}),
    "third-party-blank-line": semantic(files={"third_party/ALLOWED_LABELS": b"\n"}),
    "third-party-empty": semantic(files={"third_party/ALLOWED_LABELS": b""}),
    "third-party-duplicate": semantic(files={"third_party/RESERVED_PREFIXES": b"lv_\nlv_\n"}),
    "third-party-not-utf8": semantic(files={"third_party/RESERVED_PREFIXES": b"\xff\n"}),
    "third-party-bad-prefix": semantic(files={"third_party/RESERVED_PREFIXES": b"lv\n"}),
    "third-party-shared": semantic(files={"third_party/ALLOWED_TEST_LABELS": b"gate//third_party/lvgl:lvgl\n"}),
    "third-party-lifetime-half": semantic(files={"third_party/lvgl/LIFETIME_TYPES": None}),
    "third-party-lifetime-empty": semantic(files={"third_party/lvgl/LIFETIME_TYPES": b""}),
    "third-party-lifetime-bad": semantic(files={"third_party/lvgl/LIFETIME_EXPORTS": b"lv-x\n"}),
    "third-party-registration-empty": semantic(files={"third_party/lvgl/REGISTRATION_CALLS": b""}),
    "third-party-prefixes-directory": semantic(files={"third_party/RESERVED_PREFIXES": None,
                                                      "third_party/RESERVED_PREFIXES/x": b""}),
}

SEMANTIC_CASES = {
    "semantic-pragmas-and-lines": semantic(core_unit(pragmas=[{"text": "GCC optimize", "file": "a.c", "line": 2}],
                                                     line_directives=[site("x.h"), site("y.h", line=10 ** 20)])),
    "semantic-forbidden": semantic(identifiers("asm", "__asm", "__asm__", "_Pragma", "__pragma", "rigor_require",
                                               "#define rigor_require", "#undef rigor_require")),
    "semantic-keywords": semantic(identifiers("register", "restrict", "__restrict", "__restrict__", "_Noreturn", "typeof",
                                              "__typeof", "__typeof__", "__auto_type", "[static")),
    "semantic-keywords-allowed": semantic(identifiers("register", "restrict", "[static", "typeof"),
                                          policy=policy_with('allow_extensions = ["restrict", "static_array"]\n')),
    "semantic-keywords-test": semantic(identifiers("register", "_Noreturn", kind="c_test")),
    "semantic-keywords-trusted": semantic([fact(), TEST, fact("gate//ctest:ctest", units=[unit(
        identifiers=[site("_Noreturn"), site("#macro-shape X"), site("__builtin_trap")])])]),
    "semantic-keywords-gate-owned": semantic(core_unit(identifiers=[site("_Noreturn", gate=True), site("_Noreturn", line=4),
                                                                    site("_Noreturn", line=4, gate=False)])),
    "semantic-keywords-gate-duplicate": semantic(core_unit(identifiers=[site("_Noreturn", gate=False),
                                                                        site("_Noreturn", gate=True)])),
    "semantic-macros": semantic(identifiers("#define _GNU_SOURCE", "#define _FORTIFY_SOURCE", "#undef _POSIX_C_SOURCE",
                                            "#undef X", "#define ", "#define  _GNU_SOURCE", "#include <x.h>",
                                            "#macro-shape X", "#undef-product Y")),
    "semantic-macro-unknown": semantic(identifiers("#define _GNU_SOURCE", "#definefoo")),
    "semantic-builtins": semantic(identifiers("alloca", "__alloca", "_alloca", "__builtin_alloca",
                                              "__builtin_alloca_with_align", "__builtin_trap", "__builtin_offsetof",
                                              "__builtin_add_overflow", "__builtin_va_start", "__builtin_expect",
                                              "__sync_fetch_and_add", "__atomic_load_n", "__rdtsc", "_mm_pause",
                                              "__builtin_setjmp", "__builtin_longjmp")),
    "semantic-builtins-allowed": semantic(identifiers("__builtin_trap", "__atomic_load_n", "__builtin_setjmp",
                                                      "__builtin_longjmp"),
                                          policy=policy_with('allow_builtins = ["__builtin_trap"]\ndeny_exempt = ["setjmp"]\n',
                                                             glob='deny = ["setjmp"]\n')),
    "semantic-builtins-allow-longjmp": semantic(identifiers("__builtin_longjmp", "__builtin_setjmp"),
                                                policy='[global]\ndeny = ["setjmp"]\n[module."//core:core"]\nallow = ["longjmp", "setjmp"]\n'),
    "semantic-vararg-test": semantic(identifiers("__builtin_va_start", "__builtin_va_arg", kind="c_fuzz")),
    "semantic-no-module": semantic(identifiers("__builtin_trap", "__builtin_setjmp", "register", label="//x:y")),
    "semantic-gate-trap": semantic(identifiers("__builtin_trap", file="rt/require.h", deps=["gate//rt:require"], gate=True)),
    "semantic-gate-trap-no-dep": semantic(identifiers("__builtin_trap", file="rt/require.h", gate=True)),
    "semantic-gate-trap-not-gate": semantic(identifiers("__builtin_trap", file="rt/require.h", deps=["gate//rt:require"])),
    "semantic-unknown-identifier": semantic(identifiers("printf")),
    "semantic-unknown-identifier-unicode": semantic(identifiers("é'\"")),
    "semantic-attributes": semantic(core_unit(attributes=[site(n) for n in (
        "packed", "__packed__", "aligned", "__aligned", "cleanup", "noreturn", "__noreturn__", "no_sanitize",
        "__no_sanitize__", "weak", "used", "____", "_____", "__weak__x", "__é__", "visibility", "unused")])),
    "semantic-attributes-allowed": semantic(core_unit(attributes=[site("packed"), site("__aligned__"), site("cleanup")]),
                                            policy=policy_with('allow_extensions = ["packed", "aligned"]\n')),
    "semantic-attributes-test": semantic([fact(), fact("//core:core_test", "c_test", units=[unit(
        attributes=[site("packed"), site("weak")])]), CTEST]),
    "semantic-third-party": semantic([fact(), TEST, CTEST,
                                      fact("gate//third_party/lvgl:lvgl", "c_third_party", units=[unit("lv.o", identifiers=[site("asm")])]),
                                      fact("gate//third_party/peer:peer", "c_third_party", units=[]),
                                      fact("gate//third_party/other:other", "c_third_party", units=[]),
                                      fact("//vendor:x", "c_third_party", units=[]),
                                      fact("gate//rt:require", "c_library", units=[unit("r.o", identifiers=[site("asm")])]),
                                      fact("gate//rt:conv", "c_library", units=[]),
                                      fact("//rt:require", "c_library", units=[unit("r.o", identifiers=[site("asm")])])]),
    "semantic-units-count": semantic([fact(units=[unit("a.o"), unit("b.o"), unit("c.o")]), TEST, CTEST]),
}

CASES = dict(LOADER_CASES, **SEMANTIC_CASES)

LIBC = b"memcpy\nfree\nmalloc\nkill\nsetjmp\npthread_create\nopen\n"
SYMBOLS_INPUTS = {"libc": "libc.symbols", "libc_android": None, "threads": "threads.json"}
DECLARED = {"declared": {"//core:core_test": False}}


def symbols(documents=None, libc=LIBC, threads=DECLARED, inputs=None, files=None, **extra):
    found = {"libc.symbols": libc, "threads.json": threads if isinstance(threads, bytes) else json.dumps(threads).encode()}
    found.update(files or {})
    return facts_case("symbols", documents, files=found, inputs=dict(SYMBOLS_INPUTS, **(inputs or {})), **extra)


def module_policy(*tables, glob='deny = ["kill", "setjmp"]\ntrusted = ["gate//ctest:ctest"]\n'):
    return "[global]\n" + glob + "".join('[module."%s"]\n%s' % table for table in tables)


CORE = ("//core:core", 'allow = ["memcpy"]\nexports = ["core_add"]\n')
CORE_TEST = ("//core:core_test", "allow = []\n")
LVGL = fact("gate//third_party/lvgl:lvgl", "c_third_party", units=[unit("lv.o", defined=["lv_obj_create", "lv_obj_delete"],
                                                                            data=[{"name": "g", "size": 4, "section": "bss",
                                                                                   "local": True}])])
PEER = fact("gate//third_party/peer:peer", "c_third_party", units=[unit("peer.o", defined=["peer_x"], data=[])])


def core(**extra):
    return [fact(units=[unit(**dict({"defined": ["core_add"]}, **extra))]), TEST, CTEST]


SYMBOLS_CASES = {
    "symbols-ok": symbols(core(undefined=["memcpy"]), policy=module_policy(CORE, CORE_TEST)),
    "symbols-collisions": symbols(core(defined=["core_add", "memcpy", "lv_x", "LV_y", "main", "lv_obj_create", "lvx"]),
                                  policy=module_policy(CORE, CORE_TEST)),
    "symbols-collisions-with-libs": symbols(core(defined=["core_add", "lv_obj_create", "peer_x", "main"]) + [LVGL, PEER],
                                            policy=module_policy(CORE, CORE_TEST)),
    "symbols-weak": symbols(core(defined=["core_add", "w"], weak=["w"]), policy=module_policy(CORE, CORE_TEST)),
    "symbols-references": symbols(core(undefined=["kill", "setjmp", "open", "printf", "core_add", "memcpy"],
                                       libc_calls=[site("fopen"), site("memcpy"), site("kill", line=9)]),
                                  policy=module_policy(("//core:core", 'allow = ["memcpy", "open"]\ndeny_exempt = ["setjmp"]\n'
                                                        'exports = ["core_add"]\n'), CORE_TEST)),
    "symbols-dep-exports": symbols([fact(deps=["//util:util"], units=[unit(defined=["core_add"], undefined=["util_a", "util_b"])]),
                                    fact("//util:util", units=[unit("u.o", defined=["util_a"]), unit("v.o", defined=["util_b"])]),
                                    TEST, CTEST],
                                   policy=module_policy(("//core:core", 'allow = ["util_a", "memcpy"]\nexports = ["core_add"]\n'),
                                                        CORE_TEST, ("//util:util", 'exports = ["util_a", "util_b"]\n'))),
    "symbols-unused-allow": symbols([fact(units=[], deps=["//util:util"]), fact("//util:util", units=[unit("u.o", defined=["a"])]),
                                     TEST, CTEST],
                                    policy=module_policy(("//core:core", 'allow = ["a", "b"]\ndeny_exempt = ["kill"]\nexports = []\n'),
                                                         CORE_TEST, ("//util:util", 'exports = ["a"]\n'))),
    "symbols-exports": symbols([fact(units=[unit(defined=["core_add", "x", "y"], mutable=["y"])]),
                                fact("//core:bin", "c_binary", units=[unit("b.o", defined=["main"])]),
                                fact("//core:fuzz", "c_fuzz", units=[unit("f.o", defined=["LLVMFuzzerTestOneInput"])]),
                                TEST, CTEST],
                               policy=module_policy(CORE, CORE_TEST, ("//core:bin", "allow = []\n"), ("//core:fuzz", "allow = []\n"))),
    "symbols-exports-test-listed": symbols([fact(units=[unit(defined=["core_add"])]),
                                            fact("//core:core_test", "c_test", ["//core:core"], [unit("t.o", defined=["main", "x"])]),
                                            CTEST],
                                           policy=module_policy(CORE, ("//core:core_test", 'exports = ["main"]\n'))),
    "symbols-system-libs": symbols([fact(system_libs=["pthread", "log"], units=[unit(defined=["core_add"])]), TEST, CTEST],
                                   policy=module_policy(("//core:core", 'exports = ["core_add"]\nsystem_libs = ["log", "X11"]\n'),
                                                        CORE_TEST)),
    "symbols-mutable-data": symbols(core(data=[{"name": "b", "size": 4, "section": "data", "local": False},
                                               {"name": "a", "size": 10 ** 22, "section": "bss", "local": True},
                                               {"name": "a", "size": 3, "section": "tls", "local": False},
                                               {"name": "a", "size": 3, "section": "bss", "local": True},
                                               {"name": "a", "size": 3, "section": "bss", "local": False},
                                               {"name": "a", "size": 3, "section": "bss", "local": False},
                                               {"name": "r", "size": 1, "section": "ro", "local": True}]),
                                    policy=module_policy(CORE, CORE_TEST)),
    "symbols-mutable-data-allowed": symbols([fact(units=[unit(defined=["core_add"], data=[{"name": "b", "size": 4, "section": "data",
                                                                                          "local": False}])]),
                                             fact("//core:core_test", "c_test", ["//core:core"], [unit("t.o", data=[
                                                 {"name": "t", "size": 4, "section": "data", "local": False}])]), CTEST],
                                            policy=module_policy(("//core:core", 'exports = ["core_add"]\nallow_mutable_data = true\n'),
                                                                 CORE_TEST)),
    "symbols-lifetime": symbols(core(undefined=["lv_obj_delete"], libc_calls=[site("lv_obj_delete")],
                                     stored=[site("member lv_obj_t"), site("object x"), site("typedef lv_obj_t", line=1)])
                                + [LVGL],
                                policy=module_policy(("//core:core", 'exports = ["core_add"]\nthird_party = ["gate//third_party/lvgl:lvgl"]\n'),
                                                     CORE_TEST)),
    "symbols-lifetime-owner": symbols(core(undefined=["lv_obj_delete"], stored=[site("member lv_obj_t")]) + [LVGL],
                                      policy=module_policy(("//core:core", 'exports = ["core_add"]\nowns_ui_objects = true\n'
                                                            'third_party = ["gate//third_party/lvgl:lvgl"]\n'), CORE_TEST)),
    "symbols-escapes": symbols([fact(units=[unit(defined=["core_add"], escapes=[
        site("call lv_obj_add_event_cb", line=7), site("return"), site("store", line=2), site("call memcpy"),
        site("return", line=1)])]), fact("//core:core_test", "c_test", ["//core:core"], [unit("t.o", escapes=[site("return")])]),
        fact("gate//ctest:ctest", units=[unit("c.o", escapes=[site("return")])])],
        policy=module_policy(CORE, CORE_TEST)),
    "symbols-deps": symbols([fact(deps=["gate//third_party/lvgl:lvgl", "gate//third_party/peer:peer", "//missing:x",
                                        "gate//rt:require", "gate//rt:conv", "gate//third_party/other:other", "//rt:require"],
                                  units=[unit(defined=["core_add"], undefined=["lv_obj_create", "peer_x"])]),
                             LVGL, PEER, TEST, CTEST],
                            policy=module_policy(("//core:core", 'exports = ["core_add"]\nthird_party = ["gate//third_party/lvgl:lvgl"]\n'),
                                                 CORE_TEST)),
    "symbols-test-only": symbols([fact(deps=["//core:mid"], units=[unit(defined=["core_add"])]),
                                  fact("//core:mid", "c_library", ["//core:core_test", "gate//third_party/peer:peer"], [unit("m.o")]),
                                  fact("//core:core_test", "c_test", ["gate//third_party/peer:peer", "//core:core"], [unit("t.o")]),
                                  PEER, CTEST],
                                 policy=module_policy(CORE, CORE_TEST, ("//core:mid", "exports = []\n"))),
    "symbols-policy-third-party": symbols(policy=module_policy(("//core:core", 'third_party = ["gate//third_party/zz:zz", '
                                                                '"gate//third_party/aa:aa"]\n'))),
    "symbols-policy-trusted-library": symbols(policy=module_policy(CORE, ("gate//third_party/peer:peer", "allow = []\n"))),
    "symbols-coverage": symbols([fact(), fact("//new:new", units=[]), TEST],
                                policy=module_policy(CORE, ("//gone:gone", "allow = []\n"),
                                                     glob='deny = []\ntrusted = ["gate//ctest:ctest", "gate//x:y"]\n')),
    "symbols-level-key": symbols(policy=module_policy(("//core:core", 'level = "L2"\nexports = ["core_add"]\n'),
                                                      ("//core:core_test", "level = [1, 2.5, true, {a = 'x'}]\n"),
                                                      ("//z:z", "level = -0.0\n"), ("//a:a", "level = 1e300\n"))),
    "symbols-ram": symbols([fact(units=[unit(defined=["core_add"], data=[{"name": "d", "size": 10, "section": "data", "local": True},
                                                                         {"name": "r", "size": 99, "section": "ro", "local": True}])],
                                 deps=["gate//third_party/lvgl:lvgl"]),
                            fact("//app:app", "c_binary", ["//core:core", "//lib:lib", "gate//third_party/peer:peer"], [unit("a.o", data=[
                                {"name": "x", "size": 10 ** 20, "section": "bss", "local": True}])]),
                            fact("//app:small", "c_binary", ["//core:core"], [unit("s.o")]),
                            fact("//app:free", "c_binary", [], [unit("f.o")]),
                            fact("//lib:lib", "c_library", ["//core:core", "//app:small"], [unit("l.o", data=[
                                {"name": "t", "size": 5, "section": "tls", "local": False}])]),
                            LVGL, PEER, TEST, CTEST],
                           policy=module_policy(CORE, CORE_TEST),
                           files={"policy/ram-budget.toml": b'[binary."//app:small"]\nmax_bytes = 9\n'
                                                            b'[binary."//app:free"]\nmax_bytes = 0\n'
                                                            b'[binary."//app:app"]\nmax_bytes = 100000000000000000005\n'}),
    "symbols-ram-no-budget": symbols([fact(), fact("//app:app", "c_binary", ["//core:core"], [unit("a.o")]), TEST, CTEST, PEER]),
    "symbols-android": symbols([fact("//core:core", "c_android_so", units=[unit(defined=["core_add", "memcpy", "ANativeActivity_onCreate"])]),
                                fact("//core:lib", units=[unit("l.o", defined=["memcpy", "ANativeActivity_onCreate"])]), TEST, CTEST],
                               inputs={"libc_android": "android.symbols"}, files={"android.symbols": b"ANativeActivity_onCreate\n"}),
    "symbols-android-without-list": symbols([fact("//core:core", "c_android_so", units=[unit(defined=["memcpy"])]), TEST, CTEST]),
    "symbols-android-missing": symbols(inputs={"libc_android": "nowhere.symbols"}),
    "symbols-libc-empty": symbols(libc=b""),
    "symbols-libc-blank": symbols(libc=b"memcpy\n\n"),
    "symbols-libc-no-newline": symbols(libc=b"memcpy\nfree"),
    "symbols-libc-bad": symbols(libc=b"memcpy\nfoo bar\n"),
    "symbols-libc-not-utf8": symbols(libc=b"memcpy\n\xff\n"),
    "symbols-libc-missing": symbols(inputs={"libc": "nowhere"}),
    "symbols-threads-unread-without-tests": symbols([fact(), CTEST], threads=b"not json"),
    "symbols-threads-invalid": symbols(threads=b"{"),
    "symbols-threads-error": symbols(threads={"error": "buck2 failed"}),
    "symbols-threads-error-list": symbols(threads={"error": [1, "a"]}),
    "symbols-threads-error-null": symbols(threads={"error": None, "declared": {}}),
    "symbols-threads-error-nul": symbols(threads={"error": "a\u0000b"}),
    "symbols-threads-error-surrogate": symbols(threads=b'{"error": "a\\ud800b\\udfff"}'),
    "symbols-policy-big-integer-limit": symbols(policy="x = " + "1" * 4301 + "\n"),
    "symbols-ram-budget-strings-493": symbols(files={"policy/ram-budget.toml": ("x = " + "[" * 493 + '"s"' + "]" * 493 + "\n").encode()}),
    "symbols-threads-list": symbols(threads=["error"]),
    "symbols-threads-list-plain": symbols(threads=["x"]),
    "symbols-threads-string": symbols(threads="an error"),
    "symbols-threads-string-plain": symbols(threads="none"),
    "symbols-threads-number": symbols(threads=3),
    "symbols-threads-no-declared": symbols(threads={"x": 1}),
    "symbols-threads-declared-list": symbols(threads={"declared": ["//core:core_test"]}),
    "symbols-threads-declared-string": symbols(threads={"declared": "//core:core_test"}),
    "symbols-threads-declared-string-other": symbols(threads={"declared": "x"}),
    "symbols-threads-declared-number": symbols(threads={"declared": 0}),
    "symbols-threads-missing": symbols(threads={"declared": {}}),
    "symbols-threads-truthy": symbols([fact(), TEST, CTEST, fact("//core:t2", "c_test", ["//core:core"], [unit("t2.o")]),
                                       fact("//core:t3", "c_test", [], [unit("t3.o")]), fact("//core:t4", "c_test", [], [unit("t4.o")])],
                                      threads={"declared": {"//core:core_test": 1, "//core:t2": "", "//core:t3": [0],
                                                            "//core:t4": {}}}),
    "symbols-threads-reached": symbols([fact(deps=["//os:os"], units=[unit(defined=["core_add"])]),
                                        fact("//os:os", units=[unit("os.o", undefined=["pthread_create@GLIBC_2.34", "thrd_create"])]),
                                        fact("//core:core_test", "c_test", ["//core:core", "//nofacts:x"], [unit("t.o", undefined=[
                                            "thrd_create@@V"])]),
                                        fact("//core:t2", "c_test", ["//os:os"], [unit("t2.o")]),
                                        fact("//core:t3", "c_test", [], [unit("t3.o", undefined=["pthread_createx"])]),
                                        fact("gate//third_party/lvgl:lvgl", "c_third_party", [], [unit("lv.o", undefined=["pthread_create"])]),
                                        fact("//core:t4", "c_test", ["gate//third_party/lvgl:lvgl"], [unit("t4.o")]), CTEST],
                                       threads={"declared": {"//core:core_test": False, "//core:t2": True, "//core:t3": True,
                                                             "//core:t4": False}}),
}

CASES.update(SYMBOLS_CASES)

ARCH = ('[layers]\norder = ["low", "high"]\n[layer.low]\nmodules = ["//core:core"]\n[layer.high]\nmodules = ["//app/**"]\n'
        '[[edge]]\nfrom = "high"\nto = "low"\nkind = "pure"\n')
LAYERING_INPUTS = {"architecture": "architecture.toml"}
APP = fact("//app:app", "c_binary", ["//core:core"], [unit("a.o", undefined=["core_add", "core_sub", "own"], defined=["own"])])
CORE_LIB = fact(units=[unit(defined=["core_add", "core_sub"])])


def layering(architecture=ARCH, documents=None, inputs=None, **extra):
    files = {"architecture.toml": architecture.encode() if isinstance(architecture, str) else architecture}
    documents = [CORE_LIB, APP, TEST, CTEST] if documents is None else documents
    return facts_case("layering", documents, files=files, inputs=dict(LAYERING_INPUTS, **(inputs or {})), **extra)


def arch(edges="", layers='[layers]\norder = ["low", "high"]\n[layer.low]\nmodules = ["//core:core"]\n'
                          '[layer.high]\nmodules = ["//app/**"]\n', extra=""):
    return layers + extra + edges


def edge(source="high", target="low", kind="pure", symbols=None):
    text = '[[edge]]\nfrom = "%s"\nto = "%s"\nkind = "%s"\n' % (source, target, kind)
    return text + ("symbols = %s\n" % json.dumps(symbols) if symbols is not None else "")


LAYERING_CASES = {
    "layering-no-architecture": layering(inputs={"architecture": None, "facts": None, "policy": None, "third_party": None}),
    "layering-no-architecture-with-facts": layering(inputs={"architecture": None}),
    "layering-facts-null": layering(inputs={"facts": None}),
    "layering-ok": layering(),
    "layering-architecture-missing": layering(inputs={"architecture": "nowhere.toml"}),
    "layering-not-utf8": layering(b"[layers]\norder = [\"\xff\"]\n"),
    "layering-bad-toml": layering("[layers\n"),
    "layering-top-extra": layering("zeta = 1\n" + ARCH),
    "layering-no-layers": layering('[layer.low]\nmodules = []\n'),
    "layering-layers-extra": layering('[layers]\norder = ["low"]\nx = 1\n'),
    "layering-order-missing": layering('[layers]\n'),
    "layering-order-bad": layering('[layers]\norder = ["a b"]\n'),
    "layering-order-duplicate": layering('[layers]\norder = ["a", "a"]\n'),
    "layering-order-empty": layering('[layers]\norder = []\n'),
    "layering-tables-mismatch": layering('[layers]\norder = ["a"]\n[layer.b]\nmodules = []\n'),
    "layering-tables-not-table": layering('layer = 1\n[layers]\norder = ["a"]\n'),
    "layering-layer-extra": layering('[layers]\norder = ["a"]\n[layer.a]\nmodules = []\nx = 1\n'),
    "layering-layer-not-table": layering('[layers]\norder = ["a"]\n[layer]\na = 1\n'),
    "layering-modules-missing": layering('[layers]\norder = ["a"]\n[layer.a]\n'),
    "layering-modules-bad": layering('[layers]\norder = ["a"]\n[layer.a]\nmodules = ["//x:y", "x:y", "//x:**"]\n'),
    "layering-modules-patterns": layering('[layers]\norder = ["a"]\n[layer.a]\nmodules = ["//x:y", "//x:*", "//x/**", "//:*", "///**", "//a.b/c+d:e-f"]\n'),
    "layering-modules-duplicate": layering('[layers]\norder = ["a"]\n[layer.a]\nmodules = ["//x:*", "//x:*"]\n'),
    "layering-edge-not-list": layering("edge = 1\n" + arch()),
    "layering-edge-not-table": layering("edge = [1]\n" + arch()),
    "layering-edge-extra": layering(arch('[[edge]]\nfrom = "high"\nto = "low"\nkind = "pure"\nwhy = 1\n')),
    "layering-edge-from-missing": layering(arch('[[edge]]\nto = "low"\nkind = "pure"\n')),
    "layering-edge-from-number": layering(arch('[[edge]]\nfrom = 1.5\nto = "low"\nkind = "pure"\n')),
    "layering-edge-from-list": layering(arch('[[edge]]\nfrom = ["high"]\nto = "low"\nkind = "pure"\n')),
    "layering-edge-to-unknown": layering(arch(edge("high", "middle"))),
    "layering-edge-kind": layering(arch(edge(kind="fast"))),
    "layering-edge-kind-missing": layering(arch('[[edge]]\nfrom = "high"\nto = "low"\n')),
    "layering-edge-symbols-bad": layering(arch(edge(kind="port", symbols=["a b"]))),
    "layering-edge-symbols-duplicate": layering(arch(edge(kind="port", symbols=["a", "a"]))),
    "layering-edge-port-empty": layering(arch(edge(kind="port", symbols=[]))),
    "layering-edge-pure-symbols": layering(arch(edge(kind="pure", symbols=["a"]))),
    "layering-edge-upward": layering(arch(edge("low", "high"))),
    "layering-edge-duplicate": layering(arch(edge() + edge("high", "low", "data") + edge())),
    "layering-edge-second-bad": layering(arch(edge() + edge("x", "low"))),
    "layering-testkit-bad": layering(ARCH + '[testkit]\nmodules = ["core"]\n'),
    "layering-testkit-extra": layering(ARCH + '[testkit]\nx = 1\n'),
    "layering-composition-not-table": layering(ARCH.replace("[layers]", 'composition = []\n[layers]')),
    "layering-stale": layering(arch(edge() + edge("//app:app", "//gone:x", "data") + edge("//app:app", "low", "data"),
                                    layers='[layers]\norder = ["low", "high"]\n[layer.low]\nmodules = ["//core:core", "//old:*", '
                                           '"//old/**"]\n[layer.high]\nmodules = ["//app/**", "//old:*"]\n',
                                    extra='[testkit]\nmodules = ["//kit:*"]\n[composition]\nmodules = ["//old:*", "//app:*"]\n')),
    "layering-two-layers": layering(arch(layers='[layers]\norder = ["low", "high"]\n[layer.low]\nmodules = ["//core:core"]\n'
                                                '[layer.high]\nmodules = ["//core:*"]\n')),
    "layering-ungoverned": layering(documents=[CORE_LIB, APP, fact("//misc:misc", units=[]), TEST, CTEST,
                                              fact("//kit:kit", deps=["//core:core"], units=[]),
                                              fact("gate//third_party/lvgl:lvgl", "c_third_party", units=[]),
                                              fact("gate//rt:conv", units=[])],
                                    architecture=ARCH + '[testkit]\nmodules = ["//kit:*"]\n'),
    "layering-undeclared": layering(arch()),
    "layering-testkit-dep": layering(arch(edge()) + '[testkit]\nmodules = ["//kit:*"]\n',
                                     [CORE_LIB, fact("//app:app", "c_binary", ["//core:core", "//kit:kit", "//core:core_test",
                                                                               "//misc:misc", "gate//ctest:ctest"], [unit("a.o")]),
                                      fact("//kit:kit", units=[]), fact("//misc:misc", units=[]), TEST, CTEST]),
    "layering-upward-allowed-by-label": layering(arch(edge("//core:core", "high", "pure")),
                                                 [fact(deps=["//app:lib"], units=[]), fact("//app:lib", units=[]), TEST, CTEST]),
    "layering-data-edge": layering(arch(edge(kind="data", symbols=None))),
    "layering-port-edge": layering(arch(edge(kind="port", symbols=["core_add"]))),
    "layering-port-and-data": layering(arch(edge(kind="port", symbols=["core_add"]) + edge("//app:app", "//core:core", "data"))),
    "layering-port-covers": layering(arch(edge(kind="port", symbols=["core_add", "core_sub"]) + edge(kind="data"))),
    "layering-composition-denied": layering(arch(edge(kind="composition"))),
    "layering-composition-denied-and-data": layering(arch(edge(kind="composition") + edge(kind="data"))),
    "layering-composition-allowed": layering(arch(edge(kind="composition"), extra='[composition]\nmodules = ["//app/**"]\n')),
    "layering-os-headers": layering(arch(edge()), [fact(units=[unit(system_includes=[
        site("sys/mman.h", line=4), site("stdio.h"), site("pthread.h", line=1), site("unistd.h", "a.c", 1),
        site("X11/Xlib.h"), site("sysx.h"), site("pthread.h", line=1)])]), APP, TEST, CTEST]),
    "layering-os-headers-adapter-layer": layering(arch(edge(kind="port", symbols=["core_add"])),
                                                  [fact(units=[unit(system_includes=[site("unistd.h")])]), APP, TEST, CTEST]),
    "layering-os-headers-adapter-label": layering(arch(edge("high", "//core:core", "port", ["core_add"])),
                                                  [fact(units=[unit(system_includes=[site("unistd.h")])]),
                                                   fact("//app:app", "c_binary", ["//core:core"], [unit("a.o", system_includes=[
                                                       site("fcntl.h")])]), TEST, CTEST]),
    "layering-trusted-skipped": layering(arch(edge()), [CORE_LIB, APP, TEST, fact("gate//ctest:ctest", units=[unit(
        "c.o", system_includes=[site("unistd.h")])])], policy=POLICY),
    "layering-policy-error": layering(policy="[global\n"),
    "layering-nested-493": layering("x = " + "[" * 493 + "1" + "]" * 493 + "\n"),
    "layering-nested-494": layering("x = " + "[" * 494 + "1" + "]" * 494 + "\n"),
    "layering-big-integer-limit": layering("x = " + "1" * 4301 + "\n"),
    "layering-tables-328": layering("x = " + "{a = " * 328 + "1" + "}" * 328 + "\n"),
    "layering-tables-329": layering("x = " + "{a = " * 329 + "1" + "}" * 329 + "\n"),
    "layering-third-party-error": layering(inputs={"third_party": "nowhere"}),
}

CASES.update(LAYERING_CASES)

AUTHOR = 'id = "t"\nallowed = ["**"]\nrole = "test-author"\n'
STUB_INPUTS = {"task": "TASK.toml", "release": "results/release", "san": "results/san", "expected": "expected-tests.json",
               "previous": "previous-tests.json"}


def lines(*records, summary=True):
    text = "".join(json.dumps(record) + "\n" if not isinstance(record, str) else record + "\n" for record in records)
    tests = [r for r in records if isinstance(r, dict) and "id" in r]
    if summary:
        text += json.dumps({"summary": {"total": len(tests), "passed": sum(r.get("status") == "pass" for r in tests)}}) + "\n"
    return text.encode()


def record(test_id="a/new", status="fail", reason="1 of 2 checks failed", **extra):
    found = {"id": test_id, "status": status, "asserts": 2}
    if reason is not None:
        found["reason"] = reason
    found.update(extra)
    return found


def stub(release=None, san=None, expected=("a/old", "a/new"), previous=("a/old",), task=AUTHOR, inputs=None, files=None):
    def ids(value):
        return value if value is None or isinstance(value, bytes) else json.dumps({"ids": list(value)}).encode()
    found = {"TASK.toml": task.encode(), "expected-tests.json": ids(expected), "previous-tests.json": ids(previous)}
    for mode, data in (("release", release), ("san", san)):
        for name, content in (data if data is not None else {"t.jsonl": lines(record())}).items():
            found["results/%s/%s" % (mode, name)] = content
    found.update(files or {})
    return {"gate": "tests-stub", "files": {k: v for k, v in found.items() if v is not None},
            "inputs": dict(STUB_INPUTS, **(inputs or {})), "dirs": ["results/release", "results/san"]}


STUB_CASES = {
    "stub-ok": stub(),
    "stub-records-interleaved": stub(
        release={"b.jsonl": lines(record("a/z"), record(status="skip"), record("a/x", reason="timeout after 3 s"),
                                  record(status="pass")),
                 "a.jsonl": lines(record("a/x", status="pass"), record(reason="timeout after 1 s"), record("a/y"))},
        san={"a.jsonl": lines(record("a/y"), record(reason="no checks executed"), record("a/x"), record("a/y")),
             "b.jsonl": lines(record("a/x", reason="killed by signal 9"), record(reason=None), record("a/z", status="skip"))},
        expected=("a/old", "a/new", "a/x", "a/y", "a/z")),
    "stub-implementer": stub(task='id = "t"\nallowed = []\n'),
    "stub-audit": stub(task='id = "t"\nallowed = []\nrole = "audit"\n', inputs={"release": None}),
    "stub-bad-task": stub(task='id = "t"\nrole = "x"\n'),
    "stub-task-toml-error": stub(task='id = \n'),
    "stub-task-nested-494": stub(task=AUTHOR + "x = " + "[" * 494 + "1" + "]" * 494 + "\n"),
    "stub-task-nested-495": stub(task=AUTHOR + "x = " + "[" * 495 + "1" + "]" * 495 + "\n"),
    "stub-not-run-release": stub(inputs={"release": None}),
    "stub-not-run-san": stub(inputs={"san": None}),
    "stub-no-previous": stub(previous=None),
    "stub-previous-directory": stub(previous=None, files={"previous-tests.json/x": b""}),
    "stub-release-missing": stub(inputs={"release": "nowhere"}),
    "stub-no-expected": stub(expected=None),
    "stub-expected-invalid": stub(expected=b"{"),
    "stub-expected-not-utf8": stub(expected=b'{"ids": ["\xff"]}'),
    "stub-expected-deep": stub(expected=b"[" * 100000),
    "stub-expected-keys": stub(expected=b'{"ids": [], "x": 1}'),
    "stub-expected-list": stub(expected=b'[]'),
    "stub-expected-ids-string": stub(expected=b'{"ids": "a/b"}'),
    "stub-expected-bad-id": stub(expected=("a/b", "nope", 3)),
    "stub-expected-bad-id-number": stub(expected=(3,)),
    "stub-expected-duplicate": stub(expected=("a/b", "a/b")),
    "stub-previous-bad": stub(previous=("x",)),
    "stub-previous-and-expected-bad": stub(expected=("y",), previous=("x",)),
    "stub-no-new-tests": stub(expected=("a/old",)),
    "stub-new-ids-sorted": stub(expected=("z/z", "a/b", "m:n/x.y+z-w", "a/old"),
                                release={"t.jsonl": lines(record("z/z"), record("a/b", reason="no checks executed"),
                                                          record("m:n/x.y+z-w", reason=None))}),
    "stub-passes": stub(release={"t.jsonl": lines(record(), record(status="pass"), record(status="skip"))},
                        san={"t.jsonl": lines(record(status="skip", reason="skipped"))}),
    "stub-missing": stub(release={"t.jsonl": lines(record("a/other"))}, san={}),
    "stub-kinds": stub(expected=("a/a", "a/b", "a/c", "a/d", "a/e", "a/f", "a/g", "a/h"), previous=(),
                       release={"t.jsonl": lines(record("a/a", reason="3 of 4 checks failed; ASan"),
                                                 record("a/b", reason="timeout after 10 s"),
                                                 record("a/b", reason="timeout after 10 s;x"),
                                                 record("a/c", reason="timeout after 10 sx"),
                                                 record("a/d", reason="killed by signal 9: SIGKILL"),
                                                 record("a/e", reason="exited with status 3 after reporting"),
                                                 record("a/f", reason="no checks executed\n"),
                                                 record("a/g", reason="1 of 2 checks failed\nmore"),
                                                 record("a/h", reason=None))},
                       san={"t.jsonl": lines(record("a/a", reason="sanitizer report in a test that looked passing"),
                                             record("a/b", reason="invalid report from the test process"),
                                             record("a/c", reason="exited without reporting"),
                                             record("a/d", reason="exited with status 1 before reportingX"),
                                             record("a/e", reason="x" * 1024), record("a/f", reason="é" * 1024),
                                             record("a/g", reason=""), record("a/h", reason="1 of 2 checks failed"))}),
    "stub-bad-lines": stub(release={"t.jsonl": lines(record(reason="é" * 1025), record(asserts=-1), record(asserts=True),
                                                     record(status="FAIL"), record("bad"), record(extra=1),
                                                     {"id": "a/new", "status": "fail"}, "not json", "[1]", "\xff",
                                                     record(reason=5), "", "  ", record(reason="no checks executed"))}),
    "stub-after-summary": stub(release={"t.jsonl": lines(record(status="pass"), summary=False) +
                                        b'{"summary": {"total": 0, "passed": 0}}\n' + lines(record(), summary=False)}),
    "stub-bad-summary": stub(release={"t.jsonl": lines(summary=False) + b'{"summary": {"total": -1, "passed": 0}}\n' +
                                      lines(record(status="pass"), summary=False)}),
    "stub-summary-extra": stub(release={"t.jsonl": b'{"summary": {"total": 0, "passed": 0}, "x": 1}\n' +
                                        lines(record(status="pass"), summary=False)}),
    "stub-files": stub(release={"b.jsonl": lines(record(status="pass")), "a.jsonl": lines(record()),
                                "c.txt": lines(record(status="skip")), "d.jsonl/x": b"", ".jsonl": lines(record(status="skip"))}),
    "stub-crlf": stub(release={"t.jsonl": lines(record()).replace(b"\n", b"\r\n")}),
    "stub-no-final-newline": stub(release={"t.jsonl": lines(record()).rstrip(b"\n")}),
    "stub-blank-lines": stub(release={"t.jsonl": b"\n\n" + lines(record(status="pass")) + b"\n"}),
}

CASES.update(STUB_CASES)
