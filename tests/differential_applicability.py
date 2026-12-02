"""Edge cases of the `applicability` gate (tests/differential.py): facts, structure facts, the policy's profiles and
`level` keys, the third-party lists and the planner's `sourced` list."""

import json

from differential_facts import THIRD, TEST, CTEST, fact, site, unit
import differential_structure_data as sd

POLICY = '[global]\ndeny = []\n[module."//core:core"]\nallow = []\n'
INPUTS = {"facts": "facts", "structure": "structure", "policy": "policy/policy.toml", "third_party": "third_party",
          "plan": "plan.json"}
SOURCED = {"sourced": ["//core:core", "//core:core_test"]}
OUTPUT = ["--output", "table=@WORK@/table.json"]
BYTES = "int ( char * , unsigned_long )"


def case(documents=None, structures=None, policy=POLICY, plan=SOURCED, raw=None, inputs=None, files=None, extra=OUTPUT, **more):
    found = dict(THIRD)
    documents = [fact(), TEST, CTEST] if documents is None else documents
    for index, document in enumerate(documents):
        found["facts/%03d.json" % index] = json.dumps(document).encode()
    structures = [sd.structure()] if structures is None else structures
    for index, document in enumerate(structures):
        found["structure/%03d.json" % index] = document if isinstance(document, bytes) else json.dumps(document).encode()
    if policy is not None:
        found["policy/policy.toml"] = policy.encode() if isinstance(policy, str) else policy
    found["plan.json"] = plan if isinstance(plan, bytes) else json.dumps(plan).encode()
    found.update(raw or {})
    found.update(files or {})
    result = {"gate": "applicability", "files": {name: data for name, data in found.items() if data is not None},
              "inputs": dict(INPUTS, **(inputs or {})), "extra": extra}
    result.update(more)
    return result


def core(**extra):
    return [fact(units=[unit(**extra)]), TEST, CTEST]


def module(text):
    return POLICY + text


def exported(name, kind, defined=True):
    facts = [fact(units=[unit(defined=[name] if defined else [])]), TEST, CTEST]
    return case(facts, [sd.with_function(name=name, key=name, type=kind)])


TYPES = {
    "char-int": "int ( char * , int )", "uchar-ulong": "int ( unsigned_char * , unsigned_long )", "void-bool": "void ( void * , _Bool )",
    "enum": "int ( signed_char * , enum )", "const": "int ( const char * , int )", "no-space": "int (char * , int)",
    "glued": "int ( char* , int )", "double-pointer": "int ( char * * , int )", "int-first": "int ( int , char * )",
    "nested": "int ( int ( * ) ( char * , int ) , long )", "later-pair": "int ( long , int , void * , short )",
    "void": "int ( void )", "empty": "int ( )", "close-twice": "int ( char * , int ) )", "open-only": "int ( char * , int",
    "unicode-space": "int　(　char　*　,　int　)", "nbsp": "int\xa0( char * , int )",
    "commas": "int ( char * , , int )", "struct": "int ( struct * , int )", "trailing-comma": "int ( char * , )",
    "return-pointer": "char * ( char * , long_long )", "two-open": "( ( char * , int )",
}

CASES = {
    "appl-ok": case(),
    "appl-golden-like": case([fact(), fact("//util:util", deps=["//core:core"]), TEST, CTEST],
                             [sd.structure(), sd.structure("//util:util", units=[sd.unit("util/util.c")])],
                             plan={"sourced": ["//core:core", "//util:util"]}),
    "appl-sourced-null": case(plan={"sourced": None}, structures=[]),
    "appl-sourced-null-no-units": case([fact(units=[]), TEST, CTEST], [], plan={"sourced": None}),
    "appl-sourced-missing-module": case(plan={"sourced": ["//core:core"]}, structures=[], dirs=["structure"]),
    "appl-sourced-other": case(plan={"sourced": ["//x:x"]}, structures=[]),
    "appl-sourced-string": case(plan={"sourced": "//core:core"}, structures=[]),
    "appl-sourced-dict": case(plan={"sourced": {"//core:core": 1}}, structures=[]),
    "appl-sourced-number": case(plan={"sourced": 3}),
    "appl-sourced-float": case(plan={"sourced": 1.5}),
    "appl-sourced-true": case(plan={"sourced": True}),
    "appl-sourced-unhashable": case(plan={"sourced": ["//core:core", ["x"]]}),
    "appl-sourced-dict-item": case(plan={"sourced": [{}]}),
    "appl-sourced-mixed": case(plan={"sourced": [1, None, 2.5, "//core:core"]}),
    "appl-plan-no-key": case(plan={}),
    "appl-plan-list": case(plan=[]),
    "appl-plan-string": case(plan="x"),
    "appl-plan-number": case(plan=1),
    "appl-plan-invalid": case(plan=b"{"),
    "appl-plan-missing": case(inputs={"plan": "nowhere.json"}),
    "appl-plan-null-role": case(inputs={"plan": None}),
    "appl-structure-missing-dir": case(inputs={"structure": "nowhere"}, plan={"sourced": None}),
    "appl-structure-empty-dir": case(structures=[], dirs=["structure"]),
    "appl-structure-is-file": case(structures=[], inputs={"structure": "plan.json"}),
    "appl-structure-stray": case(raw={"structure/README": b"x"}),
    "appl-structure-subdir": case(raw={"structure/sub.json/x": b"{}"}),
    "appl-structure-symlink": case(links={"structure/link.json": "000.json"}),
    "appl-structure-invalid": case(structures=[b"{"]),
    "appl-structure-not-utf8": case(structures=[b'{"a": "\xff"}']),
    "appl-structure-nan": case(structures=[b'{"a": NaN}']),
    "appl-structure-deep": case(structures=[b"[" * 5000 + b"]" * 5000]),
    "appl-structure-twice": case(structures=[sd.structure(), sd.structure()]),
    "appl-structure-twice-then-bad": case(structures=[sd.structure(), sd.structure(), b"{"]),
    "appl-structure-bad-then-twice": case(structures=[sd.structure(), b"{", sd.structure()]),
    "appl-structure-other-label": case(structures=[sd.structure("//x:x")]),
    "appl-facts-twice-then-bad": case([fact(), fact(), TEST, CTEST], raw={"facts/009.json": b"{"}),
    "appl-facts-bad-then-twice": case([fact(), TEST, fact()], raw={"facts/001.json": b"{"}),
    "appl-many-modules": case([fact("//m%d:m" % i, units=[unit(undefined=["open"], defined=["p%d" % i])]) for i in range(40)] + [TEST, CTEST],
                              [sd.structure("//m%d:m" % i, units=[sd.unit(functions=[sd.function("p%d" % i, type=BYTES)])]) for i in range(40)],
                              policy="".join('[module."//m%d:m"]\nprofile = ["pure"]\nlevel = %d\n' % (i, i) for i in range(40)),
                              plan={"sourced": ["//m%d:m" % i for i in range(0, 40, 3)]}),
    "appl-facts-missing": case(inputs={"facts": "nowhere"}),
    "appl-facts-before-structure": case(inputs={"facts": "nowhere", "structure": "plan.json"}, structures=[b"{"]),
    "appl-policy-missing": case(policy=None),
    "appl-policy-directory": case(policy=None, inputs={"policy": "policy"}, dirs=["policy"]),
    "appl-policy-invalid": case(policy="[module\n"),
    "appl-policy-not-utf8": case(policy=b'x = "\xff"\n'),
    "appl-policy-big-int": case(policy="x = " + "1" * 4301 + "\n"),
    "appl-policy-before-third": case(policy="[", inputs={"third_party": "nowhere"}),
    "appl-third-missing": case(inputs={"third_party": "nowhere"}),
    "appl-third-before-plan": case(inputs={"third_party": "nowhere"}, plan=b"{"),
    "appl-module-number": case(policy="module = 1\n"),
    "appl-module-value": case(policy='[module]\n"//core:core" = 1\n'),
    "appl-module-array": case(policy='[[module]]\nx = 1\n'),
    "appl-module-missing": case(policy="[global]\n"),
    "appl-module-bad-label": case(policy='[module."core"]\nprofile = "pure"\n'),
    "appl-module-before-sourced": case(policy="module = 1\n", plan={"sourced": 3}),
    "appl-sourced-before-module": case(policy="module = 1\n", plan={}),
    "appl-level": case(policy=module('level = "L2"\n')),
    "appl-level-values": case(policy='[module."//b:b"]\nlevel = 1.5\n[module."//a:a"]\nlevel = [1, "x", true]\n'
                                     '[module."//c:c"]\nlevel = {a = 1}\n[module."//d:d"]\nlevel = inf\n[module."//e:e"]\nlevel = "it\'s"\n'),
    "appl-level-nan-negative": case(policy='[module."//a:a"]\nlevel = -nan\n[module."//b:b"]\nlevel = -0.0\n[module."//c:c"]\nlevel = 1e300\n'),
    "appl-profile-string": case(policy=module('profile = "pure"\n')),
    "appl-profile-list": case(policy=module('profile = ["safety", "pure"]\n')),
    "appl-profile-empty": case(policy=module("profile = []\n")),
    "appl-profile-unknown": case(policy=module('profile = ["zeta", "pure", "alpha"]\n')),
    "appl-profile-duplicate": case(policy=module('profile = ["pure", "pure"]\n')),
    "appl-profile-number": case(policy=module("profile = 1\n")),
    "appl-profile-mixed": case(policy=module('profile = ["pure", 1]\n')),
    "appl-profile-table": case(policy=module("profile = {a = 1}\n")),
    "appl-profile-dup-and-mixed": case(policy=module('profile = ["pure", "pure", 1]\n')),
    "appl-profile-ungraded": case(policy=module('[module."//core:core_test"]\nprofile = 1\n')),
    "appl-adapter": case(core(undefined=["open", "lv_obj_create", "LV_x", "zz", "memcpy"]), policy=module('profile = ["pure"]\n')),
    "appl-adapter-dep": case([fact(deps=["gate//third_party/lvgl:lvgl", "gate//third_party/peer:peer", "//x:x"]), TEST, CTEST]),
    "appl-concurrent": case(core(undefined=["pthread_create", "thrd_join", "mtx_lock", "cnd_wait", "pthread"],
                                 identifiers=[site("__atomic_load_n"), site("__sync_fetch_and_add", line=4),
                                              site("__atomic_load_n", line=9), site("__c11_atomic_init")]),
                            policy=module('profile = ["concurrent"]\n')),
    "appl-ui": case([fact(deps=["gate//third_party/lvgl:lvgl"], units=[unit(undefined=["lv_label_create", "lvgl_init", "lvx"])]),
                     TEST, CTEST], policy=module('profile = ["adapter", "pure"]\n')),
    "appl-wiring": case(core(data=[{"name": "counter", "size": 4, "section": "bss", "local": True},
                                   {"name": "table", "size": 8, "section": "rodata", "local": False},
                                   {"name": "state", "size": 8, "section": "data", "local": False},
                                   {"name": "state", "size": 8, "section": "tls", "local": True}]),
                        policy=module('profile = ["ui", "wiring"]\n')),
    "appl-many-floors": case(core(undefined=["read", "pthread_self", "lv_x"],
                                  data=[{"name": "g", "size": 4, "section": "data", "local": False}], defined=["parse"]),
                             [sd.with_function(name="parse", key="parse", type=BYTES)],
                             policy=module('profile = ["safety"]\n')),
    "appl-binary-sim": case([fact("//app:app", "c_binary", units=[unit("m.o", undefined=["printf"])]),
                             fact("//sim:sim", "c_sim", units=[unit("s.o", undefined=["thrd_create"])]),
                             fact("//so:so", "c_android_so", units=[unit("a.o", undefined=["open"])]), fact(), TEST, CTEST],
                            plan={"sourced": None}),
    "appl-gate-label": case([fact("gate//x:x", units=[unit(undefined=["open"])]), fact(), TEST, CTEST]),
    "appl-cell-label": case([fact("root//x:x", units=[unit(undefined=["open"])]), fact(), TEST, CTEST]),
    "appl-parser-not-exported": exported("parse", BYTES, defined=False),
    "appl-parser-untyped": case(core(defined=["parse"]), [sd.with_function(name="parse", key="parse")]),
    "appl-parser-structure-missing": case(core(defined=["parse"]), [sd.structure("//x:x")]),
    "appl-parser-two-units": case(core(defined=["parse", "scan"]),
                                  [sd.structure(units=[sd.unit(functions=[sd.function("scan", type=BYTES)]),
                                                       sd.unit("core/b.c", functions=[sd.function("parse", type=BYTES),
                                                                                      sd.function("scan", type=BYTES)])])]),
    "appl-outputs-missing": case(extra=[]),
    "appl-outputs-extra": case(extra=OUTPUT + ["--output", "zz=@WORK@/zz"]),
    "appl-outputs-wrong": case(extra=["--output", "tables=@WORK@/t"]),
    "appl-outputs-error-first": case(extra=[], policy="module = 1\n"),
    "appl-policy-arrays-492": case(policy="x = " + "[" * 492 + "]" * 492 + "\n"),
    "appl-policy-tables-327": case(policy="x = " + "{a = " * 327 + "1" + "}" * 327 + "\n"),
    "appl-policy-arrays-493": case(policy="x = " + "[" * 493 + "]" * 493 + "\n"),
    "appl-policy-arrays-494": case(policy="x = " + "[" * 494 + "]" * 494 + "\n"),
    "appl-policy-arrays-495": case(policy="x = " + "[" * 495 + "]" * 495 + "\n"),
    "appl-policy-tables-328": case(policy="x = " + "{a = " * 328 + "1" + "}" * 328 + "\n"),
    "appl-policy-tables-329": case(policy="x = " + "{a = " * 329 + "1" + "}" * 329 + "\n"),
}
CASES.update({"appl-type-" + name: exported("parse", kind) for name, kind in TYPES.items()})
CASES.update({"appl-structure-" + name: case(structures=[document]) for name, document in sd.DOCUMENT_DEFECTS.items()})
