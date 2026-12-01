"""Edge cases of the gates that read the facts, the symbol policy and the third-party lists (tests/differential.py).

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
