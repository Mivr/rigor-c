"""Edge cases of the `witness-tests` gate (tests/differential.py).

`case` builds one: the task contract, a policy with the impl globs of two modules (`//core:core` and `//util:util`, which
depends on core), the git facts of the changed paths, the planner's plan (the head's layout, the witness manifest digest,
`equals_head`), the witness bundle, the witness build status, and the expected tests, approvals and results of each mode.
By default the change touches core's test, so W is core, the witness is built and its tests pass; the cases below vary
one thing each: the role and the changes (the scope W), the layout's types, the plan, the build and the tests, the policy,
the bundle, and the depth at which each TOML file is parsed.
"""

import json

from differential_facts import lines, record

TASK = 'id = "t"\nallowed = ["**"]\n'
AUTHOR = TASK + 'role = "test-author"\n'
AUDIT = TASK + 'role = "audit"\n'
POLICY = '[module."//core:core"]\nimpl = ["core/core.c"]\nallow = []\n[module."//util:util"]\nimpl = ["util/*.c"]\n'
INPUTS = {"task": "TASK.toml", "policy": "policy.toml", "gitfacts": "gitfacts", "witness": "witness", "plan": "plan.json",
          "status": "status.json", "expected": "expected-tests.json", "approvals": "approvals.resolved.json",
          "release": "results/release", "san": "results/san"}
SHA = "ab" * 32
TARGETS = ["root//core:core_test_results", "root//util:util_test_results"]
STATUS = {"query": "ok", "targets": TARGETS,
          "modes": {mode: {"exit_code": 0, "outcomes": [[t, "built"] for t in TARGETS]} for mode in ("release", "san")}}
RESULTS = lines(record("core/add", status="pass", reason=None), record("util/sum", status="pass", reason=None))
WITNESS_TOML = ('product = "p"\n[module."//core:core"]\norigin = "o"\nwritten_against = "%s"\n'
                '[module."//util:util"]\norigin = "o"\nwritten_against = "%s"\n' % ("0" * 40, "1" * 40))


def layout(**extra):
    document = {"libs": ["//core:core", "//util:util"], "binaries": [], "tests": ["//core:core_test", "//util:util_test"],
                "deps": {"//core:core": [], "//core:core_test": ["//core:core"], "//util:util": ["//core:core"],
                         "//util:util_test": ["//util:util"]},
                "external": [], "links": None, "apart": [], "sourceless": []}
    document.update(extra)
    return {key: value for key, value in document.items() if value is not ...}


def change(path):
    return {"added": [[1, "x"]], "new_blob": "c" * 40, "new_mode": "100644", "old_blob": "d" * 40, "old_mode": "100644",
            "patch_error": None, "path": path, "status": "M"}


def gitfacts(changed):
    return json.dumps({"base": "1" * 40, "changed": [change(p) for p in changed], "frozen": None, "head": "2" * 40,
                       "merge_base": "3" * 40, "tree": [], "version": 1}).encode()


def witness(manifest=WITNESS_TOML, files=None):
    files = files if files is not None else {"core/core.c": b"int core;\n", "util/util.c": b"int util;\n"}
    found = {"witness/witness.toml": manifest.encode() if isinstance(manifest, str) else manifest}
    found.update({"witness/files/" + name: data for name, data in files.items()})
    return found


def plan(lay=None, **extra):
    document = {"layout": layout() if lay is None else lay, "manifest_sha256": SHA, "equals_head": False}
    document.update(extra)
    return {key: value for key, value in document.items() if value is not ...}


def raw(value):
    return value if isinstance(value, bytes) else json.dumps(value).encode()


def case(task=TASK, policy=POLICY, changed=("core/core_test.c",), the_plan=None, status=STATUS, bundle=None, inputs=None,
         results=None, expected=("core/add", "util/sum"), approvals=None, files=None, facts=None, **more):
    found = {"TASK.toml": task.encode() if isinstance(task, str) else task,
             "policy.toml": policy.encode() if isinstance(policy, str) else policy,
             "gitfacts/gitfacts.json": facts if facts is not None else gitfacts(changed),
             "plan.json": raw(the_plan if the_plan is not None else plan()), "status.json": raw(status),
             "expected-tests.json": json.dumps({"ids": list(expected)}).encode(),
             "approvals.resolved.json": raw(approvals if approvals is not None else {"error": None, "problems": [], "valid": []})}
    found.update(witness() if bundle is None else bundle)
    for mode in ("release", "san"):
        found["results/%s/000-t.jsonl" % mode] = (results or {}).get(mode, RESULTS)
    found.update(files or {})
    return dict({"gate": "witness-tests", "files": found, "inputs": dict(INPUTS, **(inputs or {}))}, **more)


def laid(**extra):
    return case(the_plan=plan(layout(**extra)))


def problem(item):
    return case(approvals={"error": None, "problems": [item], "valid": []})


def deep(kind, depth):
    if kind == "arrays":
        return "x = " + "[" * depth + "]" * depth + "\n"
    if kind == "texts":
        return "x = " + "[" * depth + "'a'" + "]" * depth + "\n"
    return "x = " + "{a = " * depth + "1" + "}" * depth + "\n"


KIT = layout(libs=["//core:core", "//kit:kit"], tests=["//core:core_test"],
             deps={"//core:core": [], "//core:core_test": ["//core:core", "//kit:kit"], "//kit:kit": ["//deep:deep"]})
LINKS = {"//core:core": [], "//core:core_test": ["//core:core", "gate//ctest:ctest", "//kit:kit"], "//util:util": ["//core:core"],
         "//util:util_test": ["//util:util"], "//kit:kit": ["//deeper:lib"], "//deeper:lib": [], "gate//ctest:ctest": []}

CASES = {
    "witness-ok": case(),
    "witness-equals-head": case(the_plan=plan(equals_head=True), status=None, inputs={"status": None}),
    "witness-equals-head-one": case(the_plan=plan(equals_head=1)),
    "witness-equals-head-string": case(the_plan=plan(equals_head="no"), inputs={"status": None}),
    "witness-equals-head-empty-list": case(the_plan=plan(equals_head=[])),
    "witness-equals-head-null": case(the_plan=plan(equals_head=None)),
    "witness-equals-head-float": case(the_plan=plan(equals_head=0.0)),
    "witness-equals-head-missing": case(the_plan=plan(equals_head=...)),
    "witness-sha-missing": case(the_plan=plan(manifest_sha256=...)),
    "witness-sha-number": case(the_plan=plan(manifest_sha256=1.5e300, equals_head=True)),
    "witness-sha-null": case(the_plan=plan(manifest_sha256=None)),
    "witness-no-change": case(changed=()),
    "witness-impl-change": case(changed=("core/core.c",)),
    "witness-util-change": case(changed=("util/util_test.c", "util/x.c")),
    "witness-both": case(changed=("util/util_test.c", "core/BUCK")),
    "witness-other-package": case(changed=("docs/readme.md", "app/main.c")),
    "witness-not-utf8": case(changed=("core/ÿ.c",)),
    "witness-not-utf8-mixed": case(changed=("core/Ã©.c", "util/ÿ")),
    "witness-changed-duplicate": case(changed=("core/a.c", "core/a.c")),
    "witness-changed-unsafe": case(changed=("core//a.c",)),
    "witness-changed-dot": case(changed=("z/./a.c", "a/../b")),
    "witness-author": case(task=AUTHOR, changed=("core/core.c",)),
    "witness-author-tests": case(task=AUTHOR, changed=("util/util_test.c", "core/core.c")),
    "witness-author-nothing": case(task=AUTHOR, changed=("docs/x",)),
    "witness-author-glob-star": case(task=AUTHOR, changed=("util/a.c",)),
    "witness-audit": case(task=AUDIT, changed=()),
    "witness-audit-no-tests": case(task=AUDIT, the_plan=plan(layout(tests=["//util:util_test"],
                                                                    deps={"//core:core": [], "//util:util": [], "//util:util_test": ["//util:util"]}))),
    "witness-audit-foreign-test": case(task=AUDIT, the_plan=plan(layout(tests=["//x:core_test"],
                                                                        deps={"//core:core": [], "//util:util": [], "//x:core_test": ["//core:core"]}))),
    "witness-audit-unlisted": case(task=AUDIT, policy='[module."//core:core"]\nimpl = ["core/core.c"]\n'),
    "witness-no-bundle": case(inputs={"witness": None}),
    "witness-no-bundle-no-scope": case(inputs={"witness": None}, changed=()),
    "witness-bundle-partial": case(changed=("util/util_test.c", "core/core_test.c"),
                                   bundle=witness(WITNESS_TOML.split('[module."//util:util"]')[0], {"core/core.c": b""})),
    "witness-impl-missing": case(policy='[module."//core:core"]\nimpl = ["core/core.c"]\n[module."//util:util"]\n'),
    "witness-impl-missing-unlisted-lib": case(policy='[module."//core:core"]\n[module."//util:util"]\n', changed=()),
    "witness-kit": case(the_plan=plan(KIT), changed=("kit/helper.c",)),
    "witness-kit-deep": case(the_plan=plan(KIT), changed=("deep/x.c",)),
    "witness-kit-judged": case(the_plan=plan(KIT), changed=("kit/helper.c",), policy=POLICY + '[module."//kit:kit"]\nimpl = ["kit/k.c"]\n'),
    "witness-links": case(the_plan=plan(layout(links=LINKS, libs=["//core:core", "//util:util", "//kit:kit"],
                                               deps=dict(layout()["deps"], **{"//kit:kit": []}))), changed=("deeper/a.c",)),
    "witness-links-kit": case(the_plan=plan(layout(links=LINKS, libs=["//core:core", "//util:util", "//kit:kit"],
                                                   deps=dict(layout()["deps"], **{"//kit:kit": []}))), changed=("kit/a.c",)),
    "witness-links-missing-test": laid(links={"//core:core": []}),
    "witness-links-number": laid(links=dict(LINKS, **{"//core:core_test": ["//core:core", 7]})),
    "witness-links-null-item": laid(links=dict(LINKS, **{"//core:core_test": [None, "//core:core"]})),
    "witness-links-list-item": laid(links=dict(LINKS, **{"//core:core_test": [["//x:y"]]})),
    "witness-links-dict-item": laid(links=dict(LINKS, **{"//core:core_test": [{"a": 1}]})),
    "witness-links-string": laid(links=dict(LINKS, **{"//core:core_test": "//core:core"})),
    "witness-links-cycle": laid(links=dict(LINKS, **{"//kit:kit": ["//core:core_test", "//kit:kit"], "//core:core": ["//kit:kit"]})),
    "witness-links-list": laid(links=[]),
    "witness-links-value-number": laid(links={"//core:core": 3}),
    "witness-links-missing": laid(links=...),
    "witness-apart": case(the_plan=plan(layout(apart=["//core:core_test"])), task=AUDIT),
    "witness-apart-surface": case(the_plan=plan(KIT | {"apart": ["//core:core_test"]}), changed=("kit/helper.c",)),
    "witness-sourceless": case(the_plan=plan(layout(sourceless=["//core:core"]))),
    "witness-gate-perf": case(the_plan=plan(layout(libs=["//core:core", "//util:util", "//gate-perf:x_perf"],
                                                   deps=dict(layout()["deps"], **{"//gate-perf:x_perf": []}))),
                              policy=POLICY + '[module."//gate-perf:x_perf"]\nimpl = ["gate-perf/x.c"]\n', task=AUDIT),
    "witness-binary": case(the_plan=plan(layout(binaries=["//app:app"], deps=dict(layout()["deps"], **{"//app:app": ["//core:core"]}))),
                           changed=("app/main.c",)),
    "witness-root-package": case(the_plan=plan(layout(libs=["//:root", "//core:core", "//util:util"],
                                                      deps=dict(layout()["deps"], **{"//:root": []}))), changed=("x.c",)),
    "witness-nested-package": case(the_plan=plan(layout(libs=["//core:core", "//core/sub:sub", "//util:util"],
                                                        deps=dict(layout()["deps"], **{"//core/sub:sub": []}))),
                                   changed=("core/sub/a.c", "core/b.c")),
    "witness-plan-list": case(the_plan=[]),
    "witness-plan-invalid": case(the_plan=b"{"),
    "witness-plan-no-layout": case(the_plan={"manifest_sha256": SHA}),
    "witness-layout-list": case(the_plan=plan([1])),
    "witness-layout-string": case(the_plan=plan("x")),
    "witness-layout-null": case(the_plan=plan(None) | {"layout": None}),
    "witness-layout-no-libs": laid(libs=...),
    "witness-layout-no-apart": laid(apart=...),
    "witness-libs-string": laid(libs="//core:core", tests=[], deps={name: [] for name in "/core:core" if name != "e"}),
    "witness-libs-one-char": laid(libs="x", tests=[], deps={"x": []}),
    "witness-libs-number": laid(libs=5),
    "witness-libs-null": laid(libs=None),
    "witness-libs-unhashable": laid(libs=["//core:core", ["//util:util"]]),
    "witness-libs-dict": laid(libs={"//core:core": 1}),
    "witness-libs-int-item": laid(libs=["//core:core", 1]),
    "witness-libs-float-item": laid(libs=[1.5]),
    "witness-libs-bool-item": laid(libs=[True]),
    "witness-libs-null-item": laid(libs=[None]),
    "witness-libs-duplicate": laid(libs=["//core:core", "//core:core", "//util:util"]),
    "witness-libs-bad-label": case(the_plan=plan(layout(libs=["//core:core", "x"], deps=dict(layout()["deps"], x=[]))),
                                   policy=POLICY + '[module.x]\nimpl = ["x/a.c"]\n'),
    "witness-binaries-number": laid(binaries=1.0),
    "witness-tests-missing-deps": laid(tests=["//core:core_test", "//a:t"]),
    "witness-tests-unhashable": laid(tests=[{}]),
    "witness-deps-list": laid(deps=[]),
    "witness-deps-string": laid(deps="x"),
    "witness-deps-value-number": laid(deps=dict(layout()["deps"], **{"//util:util": 3})),
    "witness-deps-value-null": laid(deps=dict(layout()["deps"], **{"//util:util": None})),
    "witness-deps-value-string": laid(deps=dict(layout()["deps"], **{"//util:util": "a"})),
    "witness-deps-value-dict": laid(deps=dict(layout()["deps"], **{"//util:util": {"//core:core": 1}})),
    "witness-deps-item-list": laid(deps=dict(layout()["deps"], **{"//util:util": [["//core:core"]]})),
    "witness-deps-item-number": laid(deps=dict(layout()["deps"], **{"//util:util": [2]})),
    "witness-deps-item-bad": laid(deps=dict(layout()["deps"], **{"//util:util": ["core:core"]})),
    "witness-deps-item-other-cell": laid(deps=dict(layout()["deps"], **{"//util:util": ["gate//x:y"]})),
    "witness-deps-key-bad": laid(deps=dict(layout()["deps"], **{"x": []})),
    "witness-deps-test-twice": laid(deps=dict(layout()["deps"], **{"//core:core_test": ["//core:core", "//core:core"]})),
    "witness-external-number": laid(external=3),
    "witness-external-unhashable": laid(external=[[1]]),
    "witness-sourceless-string": laid(sourceless="abc"),
    "witness-apart-dict": laid(apart={"//core:core_test": None}),
    "witness-status-null": case(inputs={"status": None}),
    "witness-status-missing": case(inputs={"status": "nowhere.json"}),
    "witness-status-query-failed": case(status=dict(STATUS, query="failed")),
    "witness-status-no-targets": case(status=dict(STATUS, targets=[])),
    "witness-status-failed": case(status=dict(STATUS, modes={"release": {"exit_code": 1, "outcomes": [[TARGETS[0], "failed"]]},
                                                            "san": STATUS["modes"]["san"]})),
    "witness-status-exit": case(status=dict(STATUS, modes={"release": {"exit_code": 2, "outcomes": []}, "san": STATUS["modes"]["san"]})),
    "witness-status-list": case(status=[]),
    "witness-status-no-modes": case(status={"query": "ok", "targets": TARGETS}),
    "witness-release-null": case(inputs={"release": None}),
    "witness-san-null": case(inputs={"san": None}),
    "witness-expected-null": case(inputs={"expected": None}),
    "witness-approvals-null": case(inputs={"approvals": None}),
    "witness-release-null-head": case(inputs={"release": None}, the_plan=plan(equals_head=True)),
    "witness-release-null-failed-build": case(inputs={"release": None}, status=dict(STATUS, query="no")),
    "witness-tests-fail": case(results={"san": lines(record("core/add"), record("util/sum", status="pass", reason=None))}),
    "witness-tests-missing": case(results={"release": lines(record("core/add", status="pass", reason=None))}),
    "witness-tests-unexpected": case(expected=("core/add",)),
    "witness-tests-skip": case(results={"release": lines(record("core/add", status="skip", reason="r"),
                                                         record("util/sum", status="pass", reason=None))}),
    "witness-tests-empty-dir": case(results={"release": b""}),
    "witness-tests-results-missing": case(inputs={"san": "nowhere"}),
    "witness-tests-bad-results": case(results={"release": b"nope\n"}),
    "witness-tests-expected-empty": case(expected=()),
    "witness-tests-expected-invalid": case(files={"expected-tests.json": b"[1]"}),
    "witness-tests-approval-problems": case(approvals={"error": None, "problems": [{"rule": "approval-bad", "severity": "error",
                                                                                   "mode": "x", "file": "a"}], "valid": []}),
    "witness-tests-approvals-invalid": case(approvals=b"{"),
    "witness-tests-problem-renamed": problem({"rule": "test-not-pass", "severity": "info"}),
    "witness-tests-problem-no-rule": problem({"severity": "info"}),
    "witness-tests-problem-no-severity": problem({"rule": "x"}),
    "witness-tests-problem-rule-list": problem({"rule": ["x"], "severity": "info"}),
    "witness-tests-problem-rule-dict": problem({"rule": {}, "severity": "info"}),
    "witness-tests-problem-rule-number": problem({"rule": 1.5, "severity": ["error"]}),
    "witness-tests-problem-rule-null": problem({"rule": None, "severity": "error", "nested": {"b": [1, 2**70], "a": "\ud800"}}),
    "witness-tests-problem-string": problem("rule"),
    "witness-tests-problem-list": problem(["rule"]),
    "witness-tests-problem-null": problem(None),
    "witness-tests-problem-number": problem(3),
    "witness-tests-problems-string": case(approvals={"error": None, "problems": "x", "valid": []}),
    "witness-tests-problems-empty-string": case(approvals={"error": None, "problems": "", "valid": []}),
    "witness-tests-problems-number": case(approvals={"error": None, "problems": 1, "valid": []}),
    "witness-tests-approvals-error": case(approvals={"error": "clone", "problems": [], "valid": []}),
    "witness-nul-label": laid(external=["\u0000"], sourceless=["\ud800", "//core:core"]),
    "witness-surrogate-dep": laid(deps=dict(layout()["deps"], **{"//util:util": ["\ud800"]})),
    "witness-dep-newline": laid(deps=dict(layout()["deps"], **{"//util:util": ["//a:b\n"]})),
    "witness-links-surrogate": laid(links=dict(LINKS, **{"//core:core_test": ["\ud800", "//core:core"]})),
    "witness-sha-big": case(the_plan=plan(manifest_sha256=-2**80)),
    "witness-sha-surrogate": case(the_plan=plan(manifest_sha256="\udc80")),
    "witness-no-scope-odd-plan": case(changed=(), the_plan={"layout": layout()}),
    "witness-failed-odd-plan": case(inputs={"witness": None}, the_plan={"layout": layout()}),
    "witness-task-missing": case(inputs={"task": "nowhere.toml"}),
    "witness-task-invalid": case(task="id = 1\n"),
    "witness-task-role-bad": case(task=TASK + 'role = "x"\n'),
    "witness-gitfacts-missing": case(inputs={"gitfacts": "nowhere"}),
    "witness-gitfacts-invalid": case(facts=b"{}"),
    "witness-policy-missing": case(inputs={"policy": "nowhere.toml"}),
    "witness-policy-invalid": case(policy="[module\n"),
    "witness-policy-bad-utf8": case(policy=b"x = '\xff'\n"),
    "witness-policy-module-number": case(policy="module = 1\n"),
    "witness-policy-module-value": case(policy='module = {"//core:core" = 1}\n'),
    "witness-policy-no-modules": case(policy=""),
    "witness-policy-impl-string": case(policy='[module."//core:core"]\nimpl = "core/core.c"\n'),
    "witness-policy-impl-empty": case(policy='[module."//core:core"]\nimpl = []\n'),
    "witness-policy-impl-number": case(policy='[module."//core:core"]\nimpl = ["a", 1]\n'),
    "witness-policy-impl-duplicate": case(policy='[module."//core:core"]\nimpl = ["a", "a"]\n'),
    "witness-policy-impl-bad-glob": case(policy='[module."//core:core"]\nimpl = ["core/../a"]\n'),
    "witness-policy-impl-star-glob": case(policy='[module."//core:core"]\nimpl = ["core/a**"]\n'),
    "witness-policy-label-bad": case(policy='[module.core]\nimpl = ["core/a.c"]\n'),
    "witness-policy-label-bad-no-impl": case(policy=POLICY + '[module.core]\nallow = []\n'),
    "witness-policy-label-quote": case(policy='[module."it\'s"]\nimpl = ["a"]\n'),
    "witness-bundle-missing": case(inputs={"witness": "nowhere"}),
    "witness-bundle-file": case(inputs={"witness": "plan.json"}),
    "witness-bundle-symlink": case(links={"wlink": "witness"}, inputs={"witness": "wlink"}),
    "witness-bundle-extra-entry": case(bundle=dict(witness(), **{"witness/README": b""})),
    "witness-bundle-no-files": case(bundle={"witness/witness.toml": WITNESS_TOML.encode()}),
    "witness-bundle-files-is-file": case(bundle={"witness/witness.toml": WITNESS_TOML.encode(), "witness/files": b""}),
    "witness-bundle-files-link": case(bundle={"witness/witness.toml": WITNESS_TOML.encode(), "elsewhere/a.c": b""},
                                      links={"witness/files": "../elsewhere"}),
    "witness-bundle-manifest-dir": case(bundle={"witness/witness.toml/x": b"", "witness/files/a.c": b""}),
    "witness-bundle-manifest-link": case(bundle={"witness/files/a.c": b"", "w.toml": WITNESS_TOML.encode()},
                                         links={"witness/witness.toml": "../w.toml"}),
    "witness-bundle-quote-entry": case(bundle=dict(witness(), **{"witness/it's": b""})),
    "witness-bundle-empty-files": case(bundle={"witness/witness.toml": WITNESS_TOML.encode()}, dirs=["witness/files"]),
    "witness-bundle-empty-subdir": case(dirs=["witness/files/core/empty"]),
    "witness-bundle-inner-link": case(links={"witness/files/core/l.c": "core.c"}),
    "witness-bundle-invalid-toml": case(bundle=witness("product = \n")),
    "witness-bundle-bad-utf8": case(bundle=witness(b"product = '\xff'\n")),
    "witness-bundle-keys": case(bundle=witness('product = "p"\n')),
    "witness-bundle-extra-key": case(bundle=witness(WITNESS_TOML.replace('product = "p"\n', 'product = "p"\nz = 1\n'))),
    "witness-bundle-product-empty": case(bundle=witness(WITNESS_TOML.replace('product = "p"', 'product = ""'))),
    "witness-bundle-product-list": case(bundle=witness(WITNESS_TOML.replace('product = "p"', "product = []"))),
    "witness-bundle-module-empty": case(bundle=witness('product = "p"\n[module]\n')),
    "witness-bundle-module-number": case(bundle=witness('product = "p"\nmodule = 1\n')),
    "witness-bundle-label-bad": case(bundle=witness(WITNESS_TOML.replace('"//util:util"', '"util"'))),
    "witness-bundle-label-quote": case(bundle=witness(WITNESS_TOML.replace('"//util:util"', '"it\'s"'))),
    "witness-bundle-entry-number": case(bundle=witness('product = "p"\nmodule = {"//a:a" = 1}\n')),
    "witness-bundle-entry-keys": case(bundle=witness(WITNESS_TOML.replace('origin = "o"\n', "", 1))),
    "witness-bundle-origin-empty": case(bundle=witness(WITNESS_TOML.replace('origin = "o"', 'origin = ""', 1))),
    "witness-bundle-origin-number": case(bundle=witness(WITNESS_TOML.replace('origin = "o"', "origin = 1", 1))),
    "witness-bundle-against-upper": case(bundle=witness(WITNESS_TOML.replace("0" * 40, "A" * 40))),
    "witness-bundle-against-short": case(bundle=witness(WITNESS_TOML.replace("0" * 40, "0" * 39))),
    "witness-bundle-against-empty": case(bundle=witness(WITNESS_TOML.replace("0" * 40, ""))),
}

BOUNDARIES = {"task": {"arrays": 494, "tables": 329, "texts": 494}, "policy": {"arrays": 493, "tables": 328, "texts": 493},
              "bundle": {"arrays": 493, "tables": 328, "texts": 493}}
for _kind in ("arrays", "tables", "texts"):
    for _offset in (-2, -1, 0, 1, 2):
        _depth = BOUNDARIES["task"][_kind] + _offset
        CASES["witness-task-%s-%d" % (_kind, _depth)] = case(task=TASK + deep(_kind, _depth))
        _depth = BOUNDARIES["policy"][_kind] + _offset
        CASES["witness-policy-%s-%d" % (_kind, _depth)] = case(policy=POLICY + deep(_kind, _depth))
        _depth = BOUNDARIES["bundle"][_kind] + _offset
        CASES["witness-bundle-%s-%d" % (_kind, _depth)] = case(bundle=witness(WITNESS_TOML + deep(_kind, _depth)))
