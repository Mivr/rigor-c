"""Edge cases of the `mutants` and `mutants-witness` gates (tests/differential.py).

`case` builds one: the task contract, a policy with two modules (`//core:core` and `//util:util`, which depends on core),
the planner's plan (the layout, what it built), one `c_mutants` report per module, the perf evidence, the approvals and,
for `mutants-witness`, the head's own result. By default every mutant is killed. The cases below vary one thing each: the
layout and what the tests link, the plan's indexes and tier, every field of a report, the runs and their verdicts, the
perf evidence, the approvals and the stems they leave, the reuse of the head's result, odd types, and the depth at which
each TOML file is parsed.
"""

import hashlib
import json
import re

from differential_facts import lines, record
from differential_perf import TASK, bundle, deep, target
from differential_perf import record as perf_record

INPUTS = {"task": "TASK.toml", "policy": "policy.toml", "perf": None, "plan": "plan.json", "reports": "reports",
          "perf_results": "perf", "approvals": "approvals.resolved.json", "head": None}
POLICY = '[module."//core:core"]\nimpl = ["core/core.c"]\n[module."//util:util"]\nimpl = ["util/*.c"]\n'
NAMES = ("a" * 64, "b" * 64, "c" * 64, "d" * 64, "e" * 64, "f" * 64)
BASE, OTHER, THIRD, LOW, LOW2, FOURTH = NAMES
TEST = "core__core_test"
MORE = "core__more_test"
PERF = "//gate-perf:walk_perf"


def label_of(module):
    digest = hashlib.sha256(module.encode("utf-8")).hexdigest()[:8]
    return "//gate-mutants:m_%s_%s" % (re.sub(r"[^A-Za-z0-9_]", "_", module.lstrip("/")), digest)


CORE, UTIL = label_of("//core:core"), label_of("//util:util")


def drop(document):
    return {key: value for key, value in document.items() if value is not ...}


def text(*records, summary=True):
    return lines(*records, summary=summary).decode()


PASS = text(record("core/add", status="pass", reason=""), record("core/sign", status="pass", reason=""))
CHECK = text(record("core/add", reason="1 of 2 checks failed; first: x"), record("core/sign", status="pass", reason=""))
CRASH = text(record("core/add", reason="signal 11"), record("core/sign", status="pass", reason=""))


def run(results=CHECK, rc=1, timed_out=False, **extra):
    return drop(dict({"rc": rc, "timed_out": timed_out, "results": results}, **extra))


OK = run(PASS, 0)
DEAD = run(None, -11)


def digest(value=BASE, status="ok", **extra):
    return drop(dict({"status": status, "hash": value}, **extra))


def source(file="core/core.c", functions=("add",), unmutated=(), definitions=None, skipped=(), hidden=(), base=BASE,
           original=None, low=LOW, **extra):
    names = [{"name": n, "line": 1} for n in functions] + [{"name": n, "line": 2, "reason": "no-mutable-token"} for n in unmutated]
    document = {"file": file, "sha256": "0" * 64, "definitions": len(names) + len(skipped) if definitions is None else definitions,
                "functions": names, "skipped": list(skipped), "hidden": list(hidden), "baseline": digest(base),
                "baseline_o0": digest(low), "original": digest(base if original is None else original)}
    return drop(dict(document, **extra))


def mutant(number=1, object_hash=None, runs=None, function="add", file="core/core.c", low=None, status="ok", **extra):
    info = digest("%064x" % number if object_hash is None else object_hash, status)
    if low is not None:
        info["o0"] = digest(low) if isinstance(low, str) else low
    document = {"id": "%016x" % number, "file": file, "begin_offset": 1, "end_offset": 2, "original": "a + b", "replacement": "a - b",
                "operator": "arithmetic", "function": function, "line": number, "compile": info,
                "runs": {TEST: run()} if runs is None else runs}
    return drop(dict(document, **extra))


def report(mutants=None, sources=None, label=CORE, tests=(TEST,), baseline=None, **extra):
    document = {"schema": 1, "label": label, "tests": list(tests), "sources": [source()] if sources is None else sources,
                "baseline_runs": {t: OK for t in tests} if baseline is None else baseline,
                "mutants": [mutant(1), mutant(2)] if mutants is None else mutants}
    return drop(dict(document, **extra))


SURVIVOR = mutant(3, runs={TEST: OK})
UTIL_REPORT = report([mutant(5, file="util/util.c", function="sum")], [source("util/util.c", ("sum",))], UTIL)


def layout(**extra):
    document = {"libs": ["//core:core", "//util:util"], "binaries": [], "tests": ["//core:core_test", "//util:util_test"],
                "deps": {"//core:core": [], "//core:core_test": ["//core:core"], "//util:util": ["//core:core"],
                         "//util:util_test": ["//util:util"]},
                "external": ["gate//ctest:ctest"], "links": None, "apart": [], "sourceless": []}
    document.update(extra)
    return drop(document)


def linked(links, **extra):
    """A layout whose tests link `links` (core's test links what is given under its label)."""
    full = {"//core:core": [], "//core:core_test": ["//core:core"], "//util:util": ["//core:core"], "//util:util_test": ["//util:util"]}
    full.update(links)
    return layout(links=drop(full), **extra)


def plan(**extra):
    document = {"layout": layout(), "tier": {"tier": "full"}, "product_cell": "product", "modules": ["//core:core", "//util:util"],
                "chunks": [[0, 1]], "built": [0, 1], "perf_failed": []}
    document.update(extra)
    return drop(document)


def raw(value):
    return value if isinstance(value, bytes) else json.dumps(value).encode()


def approvals(*valid, problems=(), error=None):
    return {"error": error, "problems": list(problems) if isinstance(problems, tuple) else problems, "valid": list(valid)}


def approval(scope="%016x" % 3, kind="equivalent-mutant", stem="5" * 64):
    return {"kind": kind, "scope": scope, "reason": "r", "repo_sha": "0" * 40, "stem": stem}


def case(the_plan=None, reports=None, policy=POLICY, task=TASK, approved=None, perf=None, inputs=None, files=None, gate="mutants", **more):
    reports = reports if reports is not None else [report(), UTIL_REPORT]
    reports = reports if isinstance(reports, dict) else {"%03d.json" % i: r for i, r in enumerate(reports)}
    found = {"TASK.toml": task.encode() if isinstance(task, str) else task,
             "policy.toml": policy.encode() if isinstance(policy, str) else policy,
             "plan.json": raw(the_plan if the_plan is not None else plan()),
             "approvals.resolved.json": raw(approved if approved is not None else approvals())}
    found.update({"reports/" + name: raw(value) for name, value in reports.items()})
    found.update({"perf/" + name: raw(value) for name, value in (perf or {}).items()})
    found.update(files or {})
    return dict({"gate": gate, "files": found, "inputs": dict(INPUTS, **(inputs or {}))}, **more)


def planned(**extra):
    return case(plan(**extra))


def laid(*args, **extra):
    return case(plan(layout=linked(*args, **extra) if args else layout(**extra)))


def core_only(**extra):
    """One module, so that a case says only what it varies."""
    return case(plan(modules=["//core:core"], chunks=[[0]], built=[0],
                     layout=layout(libs=["//core:core"], tests=["//core:core_test"],
                                   deps={"//core:core": [], "//core:core_test": ["//core:core"]}), **extra.pop("plan", {})),
                policy='[module."//core:core"]\n', **extra)


def judged(mutants=None, sources=None, **extra):
    more = {key: extra.pop(key) for key in ("approved", "plan", "inputs", "perf") if key in extra}
    return core_only(reports=[report(mutants, sources, **extra)], **more)


def one(**extra):
    return judged([mutant(1, **extra)])


def ran(*runs, tests=(TEST,), **extra):
    return judged([mutant(1, runs=dict(zip(tests, runs)))], tests=tests, **extra)


def lived(results, rc=1, **extra):
    return ran(run(results, rc, **extra))


def skipped(file, reason="header", name="inline_add", **more):
    return judged(sources=[source(skipped=[{"name": name, "file": file, "reason": reason}])], **more)


def hidden(**extra):
    return drop(dict({"function": "add", "macro": "SWAP", "line": 7, "defined_in": "core/swap.h"}, **extra))


# ---- perf: core has the target //gate-perf:walk_perf (O(n)) and a survivor

PERF_LAYOUT = layout(binaries=["//gate-perf:walk"], libs=["//core:core"], tests=["//core:core_test"],
                     deps={"//core:core": [], "//core:core_test": ["//core:core"], "//gate-perf:walk": ["//core:core", "gate//ctest:perf"]})
PERF_POLICY = target()
GOOD = [perf_record(200, 1000, 64), perf_record(800, 4000, 256)]
SLOW = [perf_record(200, 1000, 64), perf_record(800, 9000, 256)]
ID3, ID4 = "%016x" % 3, "%016x" % 4


def evidence(mutants=None, baseline=GOOD, label=CORE, targets=None, **extra):
    targets = targets if targets is not None else {PERF: {"baseline": baseline, "mutants": {ID3: SLOW} if mutants is None else mutants}}
    return drop(dict({"schema": 1, "label": label, "targets": targets}, **extra))


def perf(found=None, mutants=None, policy=PERF_POLICY, lay=PERF_LAYOUT, sources=None, **extra):
    found = evidence() if found is None else found
    return case(plan(layout=lay, modules=["//core:core"], chunks=[[0]], built=[0]),
                [report([mutant(1), SURVIVOR] if mutants is None else mutants, sources)],
                policy=policy, perf=found if isinstance(found, dict) and "000.json" in found else {"000.json": found}, **extra)


# ---- mutants-witness

SUMMARY = {"total": 1, "verdicts": {"killed-assert": 1}, "survivors": [{"id": "x", "at": "a:1", "replacement": "secret", "operator": "o"}]}


def head(modules=None, findings=(), **extra):
    metadata = {"modules": {"//core:core": SUMMARY, "//util:util": SUMMARY} if modules is None else modules, "approvals_used": []}
    metadata.update(extra)
    return {"gate": "mutants", "status": "PASS", "findings": list(findings), "metadata": drop(metadata)}


def witness_plan(**extra):
    return plan(**dict({"judged": ["//core:core", "//util:util"], "same": [], "equals_head": False}, **extra))


def witness(the_plan=None, reports=None, head_result=None, inputs=None, files=None, **extra):
    if head_result is not None:
        files = dict({"head.json": raw(head_result)}, **(files or {}))
        inputs = dict({"head": "head.json"}, **(inputs or {}))
    return case(witness_plan() if the_plan is None else the_plan, reports, gate="mutants-witness", inputs=inputs, files=files, **extra)


def witnessed(head_result=None, **extra):
    return witness(witness_plan(**extra), head_result=head_result)


def equal(head_result, **extra):
    return witness(witness_plan(**dict({"equals_head": True}, **extra)), head_result=head_result, inputs={"reports": None, "approvals": None})


HEAD_SURVIVOR = {"rule": "survived-mutant", "severity": "error", "module": "//core:core", "original": "a", "replacement": "b", "id": "x"}
WITNESS_APPROVAL = approval(kind="witness-equivalent-mutant")
ALIVE = [report([mutant(1), SURVIVOR]), UTIL_REPORT]

CASES = {
    "mutants-ok": case(),
    "mutants-test-author": case(task=TASK + 'role = "test-author"\n', inputs={"plan": None}),
    "mutants-audit": case(task=TASK + 'role = "audit"\n'),
    "mutants-task-invalid": case(task="id = \n"),
    "mutants-task-missing": case(inputs={"task": "nowhere.toml"}),
    "mutants-plan-null": case(inputs={"plan": None}),
    "mutants-plan-missing": case(inputs={"plan": "nowhere.json"}),
    "mutants-plan-invalid": case(b"{"),
    "mutants-plan-list": case([]),
    "mutants-plan-null-document": case(b"null"),
    "mutants-policy-missing": case(inputs={"policy": "nowhere.toml"}),
    "mutants-policy-invalid": case(policy="[module\n"),
    "mutants-policy-module-number": case(policy="module = 1\n"),
    "mutants-policy-module-value": case(policy='module = {"//core:core" = 1}\n'),
    "mutants-policy-empty": case(policy=""),
    "mutants-policy-perf-bad": case(policy='[module."//core:core"]\nperf = 1\n'),
    "mutants-bundle-missing": case(inputs={"perf": "nowhere"}),
    "mutants-bundle-before-policy": case(inputs={"perf": "nowhere"}, policy="[module\n"),
    "mutants-reports-null": case(inputs={"reports": None}),
    "mutants-reports-null-unbuilt": case(plan(built=[]), inputs={"reports": None, "approvals": None}),
    "mutants-approvals-null": case(inputs={"approvals": None}),
    "mutants-approvals-missing": case(inputs={"approvals": "nowhere.json"}),
    "mutants-evidence-null": case(inputs={"perf_results": None}),
    # the layout and the modules chosen from it
    "mutants-layout-missing": planned(layout=...),
    "mutants-layout-list": planned(layout=[]),
    "mutants-layout-no-libs": laid(libs=...),
    "mutants-layout-policy-order": case(plan(layout=layout(libs=5)), policy='module = {"//core:core" = 1}\n'),
    "mutants-libs-empty": case(plan(layout=layout(libs=[]))),
    "mutants-libs-unlisted": laid(libs=["//core:core", "//util:util", "//x:x"], binaries=["//app:app", "//gate-perf:walk", "//x:x"]),
    "mutants-libs-numbers": laid(libs=[3, 1.5, True], binaries=[]),
    "mutants-libs-one-number": laid(libs=[7], binaries=[7.0]),
    "mutants-libs-true-then-one": laid(libs=[True], binaries=[1]),
    "mutants-libs-null-only": laid(libs=[None]),
    "mutants-libs-string": laid(libs="ab"),
    "mutants-binaries-number-only": laid(libs=[], binaries=[2]),
    "mutants-tests-number": laid(tests=[4]),
    "mutants-tests-null": laid(tests=[None]),
    "mutants-tests-no-deps": laid(tests=["//core:core_test", "//a:t"]),
    "mutants-tests-no-deps-nothing-wanted": case(plan(layout=layout(libs=[], tests=["//a:t"])), policy=""),
    "mutants-tests-no-colon": case(plan(layout=layout(tests=["x"], deps={"x": ["//core:core"], "//core:core": []}))),
    "mutants-module-no-colon": case(plan(layout=layout(libs=["core"], tests=["//x:t"], deps={"//x:t": ["core"], "core": []})), policy="[module.core]\n"),
    "mutants-module-empty-label": case(plan(layout=layout(libs=[""], tests=["//x:t"], deps={"//x:t": [None, 1], "": []})), policy='[module.""]\n'),
    "mutants-test-odd-deps": laid(deps=dict(layout()["deps"], **{"//core:core_test": ["//core:core", None, 3, ["x"], {}]})),
    "mutants-sourceless": case(plan(layout=layout(sourceless=["//core:core", "//util:util"])), reports={}),
    "mutants-sourceless-one": case(plan(layout=layout(sourceless=["//util:util", 4]), modules=["//core:core"], chunks=[[0]], built=[0]), [report()]),
    "mutants-without-tests": laid(tests=["//x:t"], deps=dict(layout()["deps"], **{"//x:t": ["//core:core"]})),
    "mutants-apart": laid(apart=["//core:core_test", "//util:util_test"]),
    "mutants-foreign-test": case(plan(layout=layout(tests=["//x:t", "//core:core_test", "//util:util_test"],
                                                    deps=dict(layout()["deps"], **{"//x:t": ["//core:core", "//core:core"]}))), ),
    "mutants-links-unresolved": laid({"//core:core_test": ["//core:core", "//b:b", "//a:a"], "//util:util": ["//core:core", "//a:a"]}),
    "mutants-links-unresolved-numbers": laid({"//core:core_test": [3, 1.5, True, 1, "//core:core"], "//util:util_test": ["//util:util"]}),
    "mutants-links-unresolved-null": laid({"//core:core_test": [None, None]}),
    "mutants-links-perf-kit": laid({"//core:core_test": ["//core:core", "gate//ctest:perf"]}),
    "mutants-links-missing-test": laid({"//core:core_test": ...}),
    "mutants-links-missing-module": laid({"//core:core": ...}),
    "mutants-links-missing-external": laid({"//core:core_test": ["gate//ctest:ctest"]}),
    "mutants-links-missing-library": laid({"//core:core_test": ["//util:util"], "//util:util": ...}),
    "mutants-links-external-number": laid({"//core:core_test": [2]}, external=[2.0]),
    "mutants-links-external-null": laid({"//core:core_test": [None]}, external=[None, "x"]),
    "mutants-links-external-true": laid({"//core:core_test": [True]}, external=[1]),
    "mutants-links-unhashable-list": laid({"//core:core_test": [["x"], "//core:core"]}),
    "mutants-links-unhashable-dict": laid({"//core:core_test": ["//nowhere:x", {}]}),
    "mutants-links-unhashable-after-missing": laid({"//core:core_test": [[], "gate//ctest:ctest"]}),
    "mutants-links-sort-types": laid({"//core:core_test": ["//k:k"], "//k:k": ["//z:z", 1, None], "//z:z": []}, external=["//k:k", "//z:z"]),
    "mutants-links-sort-types-second": laid({"//core:core_test": ["//k:k"], "//k:k": [None, "//a:a"]}, external=["//k:k"]),
    "mutants-links-sort-numbers": laid({"//core:core_test": ["//k:k"], "//k:k": [2, 1]}, external=["//k:k"]),
    "mutants-links-cycle": laid({"//core:core_test": ["//k:k"], "//k:k": ["//j:j"], "//j:j": ["//k:k"]}, external=["//k:k", "//j:j"]),
    "mutants-links-cycle-self": laid({"//core:core_test": ["//k:k"], "//k:k": ["//k:k"]}, external=["//k:k"]),
    "mutants-links-cycle-module": laid({"//core:core_test": ["//k:k"], "//k:k": ["//core:core"]}, external=["//k:k"]),
    "mutants-links-cycle-after-types": laid({"//core:core_test": ["//k:k", "//a:a"], "//k:k": ["//k:k"], "//a:a": [1, "x"]},
                                            external=["//k:k", "//a:a"]),
    "mutants-links-diamond": laid({"//core:core_test": ["//a:a", "//b:b"], "//a:a": ["//c:c", "//b:b"], "//b:b": ["//c:c"], "//c:c": []},
                                  external=["//a:a", "//b:b", "//c:c"]),
    "mutants-links-string": laid({"//core:core_test": "ab"}),
    "mutants-links-list": laid(links=[]),
    "mutants-external-number": laid(external=3),
    # the planner's builds
    "mutants-modules-missing": planned(modules=...),
    "mutants-modules-other": planned(modules=["//core:core", "it's", 1.5, None, {"a": [True]}]),
    "mutants-modules-string": planned(modules="//core:core"),
    "mutants-modules-deep": case(json.dumps(plan(modules="@")).replace('"@"', "[" * 300 + "]" * 300).encode()),
    "mutants-chunks-missing": planned(chunks=...),
    "mutants-chunks-number": planned(chunks=3),
    "mutants-chunks-item-number": planned(chunks=[0, 1]),
    "mutants-chunks-split": planned(chunks=[[1], [], [0]], built=[0]),
    "mutants-chunks-short": planned(chunks=[[0]]),
    "mutants-chunks-twice": planned(chunks=[[0, 1], [1]]),
    "mutants-chunks-bools": planned(chunks=[[False, True]], built=[], perf_failed=[1]),
    "mutants-chunks-float-built": planned(chunks=[[0.0, 1]]),
    "mutants-chunks-float-unbuilt": planned(chunks=[[0.0, 1]], built=[1]),
    "mutants-chunks-float-perf": planned(chunks=[[0, 1.0]], perf_failed=[1]),
    "mutants-chunks-string": planned(chunks=["01"]),
    "mutants-chunks-dict": planned(chunks={"a": 1}),
    "mutants-chunks-mixed": planned(chunks=[[0, "a", None]]),
    "mutants-chunks-lists": planned(chunks=[[[1], [0]]]),
    "mutants-chunks-lists-mixed": planned(chunks=[[[1, "a"], [1, 2]]]),
    "mutants-built-missing": planned(built=...),
    "mutants-built-number": planned(built=1),
    "mutants-built-null": planned(built=None),
    "mutants-built-unhashable": planned(built=[[0]]),
    "mutants-built-empty": planned(built=[]),
    "mutants-built-empty-string": planned(built=""),
    "mutants-built-string": planned(built="0"),
    "mutants-built-dict": planned(built={"0": 1}),
    "mutants-built-float": planned(built=[0.0, 1.0]),
    "mutants-built-null-item": planned(built=[0, 1, None]),
    "mutants-built-out-of-range": planned(built=[0, 1, 2]),
    "mutants-built-negative": planned(built=[-1, 0]),
    "mutants-built-negative-far": planned(built=[-3, 0]),
    "mutants-built-huge": planned(built=[10 ** 30]),
    "mutants-built-bools": planned(built=[True, False]),
    "mutants-built-twice": planned(built=[0, 1, 0, -2]),
    "mutants-built-twice-alias": planned(built=[1, -1]),
    "mutants-built-one": case(plan(built=[1]), [UTIL_REPORT]),
    "mutants-perf-failed": planned(perf_failed=[1, 0]),
    "mutants-perf-failed-missing": planned(perf_failed=...),
    "mutants-perf-failed-null": planned(perf_failed=None),
    "mutants-perf-failed-odd": planned(perf_failed=["x", None, 7]),
    "mutants-product-cell-missing": planned(product_cell=...),
    "mutants-tier-missing": planned(tier=...),
    "mutants-tier-missing-no-modules": case(plan(tier=..., layout=layout(libs=[]))),
    "mutants-tier-null": planned(tier=None),
    "mutants-tier-number": planned(tier=4),
    "mutants-tier-overridden": planned(tier={"modules": 1, "targets": 2, "approvals_used": 3, "z": {"b": 1, "a": [1.5]}}),
    "mutants-tier-pairs": planned(tier=[["a", 1], ["b", 2], ["a", 3], "xy", {"k": 1, "v": 2}]),
    "mutants-tier-empty-string": planned(tier=""),
    "mutants-tier-string": planned(tier="ab"),
    "mutants-tier-pair-number": planned(tier=[["a", 1], 5]),
    "mutants-tier-pair-null": planned(tier=[None]),
    "mutants-tier-pair-short": planned(tier=[["a"]]),
    "mutants-tier-pair-long": planned(tier=[["a", 1], ["a", 1, 2]]),
    "mutants-tier-pair-unhashable": planned(tier=[[[1], 2]]),
    "mutants-tier-key-number": planned(tier=[[1, 2]]),
    "mutants-tier-key-null": planned(tier=[["a", 1], [None, 2]]),
    "mutants-tier-keys-mixed": planned(tier=[["a", 1], ["b", 1], [1, 2], [True, 3], [2.5, 1]]),
    "mutants-tier-key-number-no-modules": case(plan(tier=[[1, 2]], layout=layout(libs=[]))),
    "mutants-tier-key-number-bad-finding": case(plan(tier=[[1, 2]]), approved=approvals(problems=({"rule": "x"},))),
    "mutants-tier-infinity": case(json.dumps(plan(tier="@")).replace('"@"', '{"a": 1e999}').encode()),
    # the reports directory
    "mutants-reports-missing": case(inputs={"reports": "nowhere"}),
    "mutants-reports-file": case(inputs={"reports": "plan.json"}),
    "mutants-reports-empty": case(reports={}, dirs=["reports"]),
    "mutants-reports-other-file": case(reports={"000.json": report(), "readme.txt": b""}),
    "mutants-reports-other-after-bad": case(reports={"000.json": b"{", "readme.txt": b""}),
    "mutants-reports-subdirectory": case(reports={"000.json": report(), "x.json/a": b""}),
    "mutants-reports-link": case(links={"reports/002.json": "000.json"}),
    "mutants-reports-dangling": case(links={"reports/002.json": "nowhere"}),
    "mutants-reports-twice": case(reports=[report(), report()]),
    "mutants-report-missing": case(reports=[report()]),
    "mutants-report-unlisted": case(reports=[report(), UTIL_REPORT, report(label="//x:y")]),
    "mutants-report-not-json": case(reports=[b"{"]),
    "mutants-report-bad-utf8": case(reports=[b'{"a": "\xff"}']),
    "mutants-report-duplicate-key": case(reports=[b'{"a": 1, "a": 2}']),
    "mutants-report-deep": case(reports=[b"[" * 100000]),
    "mutants-report-list": case(reports=[[]]),
    "mutants-report-keys": judged(extra=1),
    "mutants-report-no-label": judged(label=...),
    "mutants-report-schema-2": judged(schema=2),
    "mutants-report-schema-float": judged(schema=1.0),
    "mutants-report-schema-true": judged(schema=True),
    "mutants-report-label-bad": judged(label="core"),
    "mutants-report-label-number": judged(label=3),
    "mutants-report-label-newline": judged(label=CORE + "\n"),
    "mutants-report-tests-empty": judged(tests=()),
    "mutants-report-tests-twice": judged(tests=(TEST, TEST)),
    "mutants-report-tests-upper": judged(tests=("Core",)),
    "mutants-report-tests-number": core_only(reports=[dict(report(), tests=[1])]),
    "mutants-report-tests-string": core_only(reports=[dict(report(), tests="ab")]),
    "mutants-report-baseline-runs-list": judged(baseline=[TEST]),
    "mutants-report-baseline-runs-other": judged(baseline={TEST: OK, "x": OK}),
    "mutants-report-baseline-runs-missing": judged(baseline={}),
    "mutants-report-sources-dict": judged(sources={}),
    "mutants-report-mutants-null": core_only(reports=[dict(report(), mutants=None)]),
    # runs
    "mutants-run-list": judged(baseline={TEST: []}),
    "mutants-run-keys": judged(baseline={TEST: run(extra=1)}),
    "mutants-run-no-rc": judged(baseline={TEST: run(rc=...)}),
    "mutants-run-timed-out-number": judged(baseline={TEST: run(timed_out=0)}),
    "mutants-run-results-number": judged(baseline={TEST: run(5)}),
    "mutants-run-rc-float": judged(baseline={TEST: run(rc=0.0)}),
    "mutants-run-rc-bool": judged(baseline={TEST: run(rc=False)}),
    "mutants-run-killed-by-number": judged(baseline={TEST: {"killed_by": 1}}),
    "mutants-run-killed-by-extra": judged(baseline={TEST: {"killed_by": "x", "rc": 1}}),
    "mutants-run-error-order": judged(baseline={TEST: {"rc": "x", "timed_out": False, "results": 5}}),
    # sources
    "mutants-source-keys": judged(sources=[source(extra=1)]),
    "mutants-source-list": judged(sources=[[]]),
    "mutants-source-baseline-keys": judged(sources=[source(baseline=digest(extra=1))]),
    "mutants-source-baseline-null": judged(sources=[source(baseline=None)]),
    "mutants-source-o0-null": judged(sources=[source(baseline_o0=None)]),
    "mutants-source-original-list": judged(sources=[source(original=..., **{}) | {"original": []}]),
    "mutants-source-functions-null": judged(sources=[source() | {"functions": None}]),
    "mutants-source-digest-status": judged(sources=[source(baseline=digest(status="maybe"))]),
    "mutants-source-digest-status-list": judged(sources=[source(baseline=digest(status=["ok"]))]),
    "mutants-source-digest-hash-number": judged(sources=[source(baseline=digest(5))]),
    "mutants-source-digest-mismatch": judged(sources=[source(baseline=digest("ab"))]),
    "mutants-source-digest-mismatch-unviable": judged(sources=[source(baseline=digest(BASE, "unviable"))]),
    "mutants-source-original-mismatch": judged(sources=[source() | {"original": digest("x")}]),
    "mutants-source-o0-mismatch": judged(sources=[source(baseline_o0=digest("x"))]),
    "mutants-source-unviable": judged(sources=[source(baseline=digest("", "unviable"))]),
    "mutants-source-o0-unviable": judged([mutant(1, BASE, low=LOW)], [source(baseline_o0=digest("", "unviable"))]),
    "mutants-source-file-number": judged(sources=[source(5)]),
    "mutants-source-definitions-float": judged(sources=[source(definitions=1.0)]),
    "mutants-source-definitions-true": judged(sources=[source(definitions=True)]),
    "mutants-source-definitions-huge": judged(sources=[source(definitions=10 ** 40)]),
    "mutants-source-definitions-negative": judged(sources=[source(definitions=-1)]),
    "mutants-source-error-order": judged(sources=[source(5, definitions="x", original="z" * 64)]),
    "mutants-function-string": judged(sources=[source() | {"functions": ["add"]}]),
    "mutants-function-keys": judged(sources=[source() | {"functions": [{"name": "add", "line": 1, "why": 1}]}]),
    "mutants-function-no-line": judged(sources=[source() | {"functions": [{"name": "add", "reason": "no-mutable-token"}]}]),
    "mutants-function-name-number": judged(sources=[source() | {"functions": [{"name": 1, "line": "x"}]}]),
    "mutants-function-line-bool": judged(sources=[source() | {"functions": [{"name": "a", "line": True}]}]),
    "mutants-function-reason-bad": judged(sources=[source() | {"functions": [{"name": "a", "line": 1, "reason": ["no"]}]}]),
    "mutants-skipped-null": judged(sources=[source() | {"skipped": None}]),
    "mutants-skipped-keys": judged(sources=[source() | {"skipped": [{"name": "a"}]}]),
    "mutants-skipped-reason": skipped(5, reason="why"),
    "mutants-skipped-name-number": skipped(5, name=6),
    "mutants-skipped-file-number": skipped(5),
    "mutants-hidden-dict": judged(sources=[source() | {"hidden": {}}]),
    "mutants-hidden-keys": judged(sources=[source(hidden=[hidden(extra=1)])]),
    "mutants-hidden-function-null": judged(sources=[source(hidden=[hidden(function=None)])]),
    "mutants-hidden-macro-null": judged(sources=[source(hidden=[hidden(macro=None, line=None)])]),
    "mutants-hidden-line-float": judged(sources=[source(hidden=[hidden(line=1.0, defined_in=None)])]),
    "mutants-hidden-defined-in": judged(sources=[source(hidden=[hidden(defined_in=3)])]),
    "mutants-hidden": judged(sources=[source(hidden=[hidden(), hidden(line=10 ** 20, macro="é\ud800")])]),
    # mutants
    "mutants-mutant-null": judged([None]),
    "mutants-mutant-keys": one(extra=1),
    "mutants-mutant-no-runs-key": one(runs=...),
    "mutants-mutant-id-number": one(id=5),
    "mutants-mutant-id-bad": one(id="it's \"x\"\n"),
    "mutants-mutant-id-long": one(id="0" * 17),
    "mutants-mutant-compile-null": one() | {"files": one()["files"] | {"reports/000.json": raw(report([mutant() | {"compile": None}]))}},
    "mutants-mutant-compile-keys": judged([mutant() | {"compile": digest(extra=1)}]),
    "mutants-mutant-compile-no-hash": judged([mutant() | {"compile": {"status": "ok", "detail": 1}}]),
    "mutants-mutant-compile-status": judged([mutant(status="é")]),
    "mutants-mutant-compile-hash": judged([mutant(1, "x")]),
    "mutants-mutant-compile-hash-null": judged([mutant() | {"compile": {"status": "ok", "hash": None}}]),
    "mutants-mutant-detail": judged([mutant() | {"compile": digest(OTHER, detail=[1, {"a": 2}])}]),
    "mutants-mutant-o0-null": judged([mutant() | {"compile": digest(OTHER, o0=None)}]),
    "mutants-mutant-o0-keys": judged([mutant() | {"compile": digest(OTHER, o0=digest(detail=1))}]),
    "mutants-mutant-o0-status": judged([mutant() | {"compile": digest(OTHER, o0=digest(status=None))}]),
    "mutants-mutant-o0-hash": judged([mutant() | {"compile": digest(OTHER, o0=digest("y"))}]),
    "mutants-mutant-runs-list": one(runs=[]),
    "mutants-mutant-runs-unknown": one(runs={"x": OK}),
    "mutants-mutant-run-bad": one(runs={TEST: run(5)}),
    "mutants-mutant-run-keys": one(runs={TEST: {}}),
    "mutants-mutant-file-null": one(file=None),
    "mutants-mutant-line-float": one(line=1.5),
    "mutants-mutant-operator-null": one(operator=None),
    "mutants-mutant-function-null": one(function=None),
    "mutants-mutant-original-null": one(original=None),
    "mutants-mutant-replacement-null": one(replacement=None),
    "mutants-mutant-error-order": one(id="x", file=5, runs=5),
    "mutants-mutant-duplicate": judged([mutant(1), mutant(2), mutant(1, OTHER)]),
    "mutants-mutant-same-id-two-files": judged([mutant(1), mutant(1, file="core/b.c", runs={TEST: OK})], [source(), source("core/b.c")]),
    "mutants-mutant-other-file": one(file="core/x.c"),
    "mutants-mutant-duplicate-other-file": judged([mutant(1, file="x"), mutant(1, file="x")]),
}

CASES.update({
    # accounting
    "mutants-no-mutants": judged([]),
    "mutants-no-sources": judged([], []),
    "mutants-no-functions": judged([], [source(functions=())]),
    "mutants-blind-source": judged([mutant(1)], [source(), source("core/b.c", ("other",), definitions=4)]),
    "mutants-account-silent": judged(sources=[source(functions=("add", "zeta", "beta", "beta"))]),
    "mutants-account-stray": judged([mutant(1), mutant(2, function="zz"), mutant(3, function="yy")]),
    "mutants-account-reason": judged(sources=[source(functions=("sub",), unmutated=("add", "idle", "idle"))]),
    "mutants-account-definitions": judged(sources=[source(definitions=7)]),
    "mutants-account-skipped-twice": skipped("core/core.c", "macro", "add"),
    "mutants-account-lost": judged(sources=[source(hidden=[hidden(function="b"), hidden(function="a"), hidden(function="b")])]),
    "mutants-account-all": judged([mutant(1, function="x")], [source(functions=("add", "add"), unmutated=("x",), definitions=0, hidden=[hidden(function="y")])]),
    "mutants-source-twice": judged([mutant(1), mutant(2, OTHER)], [source(base=BASE), source(functions=("sub",), base=OTHER)]),
    "mutants-source-twice-equivalent": judged([mutant(1, BASE, low=LOW), mutant(2, BASE, low=LOW), mutant(3, OTHER, low=LOW), mutant(4, OTHER, low=LOW2)],
                                              [source(base=BASE), source(base=OTHER)]),
    "mutants-harness-mismatch": judged(sources=[source(original=OTHER)]),
    # the baseline
    "mutants-baseline-null": judged(baseline={TEST: run(None, 0)}),
    "mutants-baseline-empty": judged(baseline={TEST: run("", 0)}),
    "mutants-baseline-rc": judged(baseline={TEST: run(PASS, 1)}),
    "mutants-baseline-timeout": judged(baseline={TEST: run(PASS, 0, True)}),
    "mutants-baseline-skipped-run": judged(baseline={TEST: {"killed_by": TEST}}),
    "mutants-baseline-failing": judged(baseline={TEST: run(CHECK, 0)}),
    "mutants-baseline-no-asserts": judged(baseline={TEST: run(text(record("core/add", status="pass", asserts=0)), 0)}),
    "mutants-baseline-garbage": judged(baseline={TEST: run("nope\n", 0)}),
    "mutants-baseline-no-records": judged(baseline={TEST: run(text(), 0)}),
    "mutants-baseline-surrogate": judged(baseline={TEST: run("é\ud800x", 0)}),
    "mutants-baseline-surrogates": judged(baseline={TEST: run("é𐏿\ud801", 0)}),
    "mutants-baseline-low-surrogate": judged(baseline={TEST: run("\udc80", 0)}),
    "mutants-baseline-hangul": judged(baseline={TEST: run("힣 가", 0)}),
    # the outcome of a run
    "mutants-run-survived": lived(PASS, 0),
    "mutants-run-crash": lived(CRASH),
    "mutants-run-dead": ran(DEAD),
    "mutants-run-timeout": lived(CHECK, timed_out=True),
    "mutants-run-rc-two": lived(CHECK, 2),
    "mutants-run-rc-huge": lived(CHECK, 2 ** 80),
    "mutants-run-no-results": lived(None),
    "mutants-run-empty-results": lived("", 0),
    "mutants-run-garbage": lived("nope\n"),
    "mutants-run-blank-line": lived(CHECK.replace("\n", "\n\n")),
    "mutants-run-no-summary": lived(text(record("core/add"), summary=False)),
    "mutants-run-only-summary": lived(text()),
    "mutants-run-skip": lived(text(record("core/add", status="skip"), record("core/sign"))),
    "mutants-run-rc-disagrees": lived(CHECK, 0),
    "mutants-run-rc-disagrees-pass": lived(PASS, 1),
    "mutants-run-other-tests": lived(text(record("core/add", reason="1 of 1 checks failed; first: "))),
    "mutants-run-other-tests-crash": lived(text(record("core/add", reason="x"))),
    "mutants-run-other-tests-bad-baseline": lived(text(record("core/new", reason="1 of 1 checks failed; first: ")), baseline={TEST: DEAD}),
    "mutants-run-more-tests": lived(PASS.replace("core/sign", "core/zzz"), 0),
    "mutants-run-reason-prefix": lived(CHECK.replace("1 of 2", " 1 of 2")),
    "mutants-run-reason-arabic": lived(CHECK.replace("1 of 2", "١ of 2")),
    "mutants-run-reason-missing": lived(text(record("core/add", reason=None), record("core/sign", status="pass"))),
    "mutants-run-reason-of-passing": lived(text(record("core/add", reason="x"), record("core/sign", status="pass", reason="1 of 1 checks failed; first: "))),
    "mutants-run-repeated-id": lived(text(record("core/add", reason="1 of 1 checks failed; first: "), record("core/sign", status="pass"),
                                          record("core/add", status="pass", reason=""))),
    "mutants-run-repeated-id-last": lived(text(record("core/add", reason=""), record("core/sign", status="pass"),
                                               record("core/add", status="pass", reason="22 of 33 checks failed; first: z"))),
    "mutants-run-repeated-id-no-reason": lived(text(record("core/add", reason="1 of 1 checks failed; first: "), record("core/sign", status="pass"),
                                                    record("core/add", reason=None))),
    "mutants-run-surrogate": lived("\ud800"),
    "mutants-run-surrogate-timeout": lived("\ud800", timed_out=True),
    "mutants-run-missing": one(runs={}),
    "mutants-run-two-tests": ran(OK, run(), tests=(TEST, MORE)),
    "mutants-run-two-tests-crash": ran(DEAD, OK, tests=(TEST, MORE)),
    "mutants-run-two-tests-missing": ran(run(), tests=(TEST, MORE)),
    "mutants-run-two-tests-missing-first": judged([mutant(1, runs={MORE: run()})], tests=(TEST, MORE)),
    "mutants-skip-right": ran(run(), {"killed_by": TEST}, tests=(TEST, MORE)),
    "mutants-skip-after-crash": ran(run(CRASH), {"killed_by": TEST}, tests=(TEST, MORE)),
    "mutants-skip-after-bad": ran(run(CHECK, 0), {"killed_by": TEST}, tests=(TEST, MORE)),
    "mutants-skip-itself": ran({"killed_by": TEST}, run(), tests=(TEST, MORE)),
    "mutants-skip-later": ran({"killed_by": MORE}, run(), tests=(TEST, MORE)),
    "mutants-skip-unknown": ran(run(), {"killed_by": "é\ud800"}, tests=(TEST, MORE)),
    "mutants-skip-chain": ran(run(), {"killed_by": TEST}, {"killed_by": MORE}, tests=(TEST, MORE, "third")),
    # verdicts from the objects
    "mutants-unviable": judged([mutant(1), mutant(2), mutant(3), mutant(4, "", status="unviable")]),
    "mutants-unviable-ratio": judged([mutant(1), mutant(2), mutant(4, "", status="unviable"), mutant(5, "x", status="unviable")]),
    "mutants-unviable-all": judged([mutant(4, "", status="unviable"), mutant(5, "", status="unviable")]),
    "mutants-equivalent": judged([mutant(1), mutant(2, BASE, {}, low=LOW)]),
    "mutants-equivalent-only": judged([mutant(2, BASE, {}, low=LOW)]),
    "mutants-equivalent-o2-only": judged([mutant(2, BASE, low=LOW2)]),
    "mutants-equivalent-no-o0": judged([mutant(2, BASE, {})]),
    "mutants-equivalent-o0-failed": judged([mutant(2, BASE, {}, low=digest("", "unviable"))]),
    "mutants-duplicate": judged([mutant(1, OTHER, low=LOW), mutant(2, OTHER, {}, low=LOW)]),
    "mutants-duplicate-no-o0-first": judged([mutant(1, OTHER), mutant(2, OTHER, low=LOW), mutant(3, OTHER, {}, low=LOW)]),
    "mutants-duplicate-other-o0": judged([mutant(1, OTHER, low=LOW), mutant(2, OTHER, low=LOW2), mutant(3, OTHER, {}, low=LOW2)]),
    "mutants-duplicate-of-survivor": judged([mutant(1, OTHER, {TEST: OK}, low=LOW), mutant(2, OTHER, {}, function="sub", low=LOW)],
                                            [source(functions=("add", "sub"))]),
    "mutants-duplicate-of-crash": judged([mutant(1, OTHER, {TEST: DEAD}, low=LOW), mutant(2, OTHER, {}, function="sub", low=LOW)],
                                         [source(functions=("add", "sub"))]),
    "mutants-duplicate-other-file": judged([mutant(1, OTHER, low=LOW), mutant(2, OTHER, file="core/b.c", low=LOW)], [source(), source("core/b.c")]),
    "mutants-duplicate-id-in-other-file": judged([mutant(1, OTHER, low=LOW), mutant(2, OTHER, {}, low=LOW, function="sub"),
                                                  mutant(1, THIRD, {TEST: DEAD}, file="core/b.c")],
                                                 [source(functions=("add", "sub")), source("core/b.c")]),
    "mutants-duplicate-id-of-duplicate": judged([mutant(1, OTHER, low=LOW), mutant(2, OTHER, {}, low=LOW, function="sub"),
                                                 mutant(4, THIRD, file="core/b.c", low=LOW), mutant(1, THIRD, {}, file="core/b.c", low=LOW)],
                                                [source(functions=("add", "sub")), source("core/b.c")]),
    # functions, survivors, approvals
    "mutants-survivor": case(reports=ALIVE),
    "mutants-survivor-texts": judged([mutant(3, runs={TEST: OK}, original="é\ud800\n", replacement="", operator="\u0000", line=-(10 ** 30))]),
    "mutants-crash-only": judged([mutant(1, runs={TEST: DEAD}), mutant(2, runs={TEST: DEAD})]),
    "mutants-crash-ratio": judged([mutant(1)] + [mutant(i, runs={TEST: DEAD}) for i in range(2, 5)]),
    "mutants-crash-ratio-half": judged([mutant(1), mutant(2)] + [mutant(i, runs={TEST: DEAD}) for i in range(3, 5)]),
    "mutants-crash-ratio-few": judged([mutant(1)] + [mutant(i, runs={TEST: DEAD}) for i in range(2, 4)]),
    "mutants-crash-ratio-duplicates": judged([mutant(1), mutant(2, OTHER, {TEST: DEAD}, low=LOW)]
                                             + [mutant(i, OTHER, {}, low=LOW) for i in range(3, 9)]),
    "mutants-crash-ratio-rounding": judged([mutant(i) for i in range(1, 4)] + [mutant(i, runs={TEST: DEAD}) for i in range(4, 9)]),
    "mutants-operators": judged([mutant(i, operator=o) for i, o in enumerate(("b", "a", "b", "é", "", "\ud800"), 1)]),
    "mutants-approved": case(reports=ALIVE, approved=approvals(approval())),
    "mutants-approved-other-kind": case(reports=ALIVE, approved=approvals(approval(kind="witness-equivalent-mutant"))),
    "mutants-approved-twice": case(reports=ALIVE, approved=approvals(approval(stem="b"), approval(stem="a"))),
    "mutants-approved-other-of-stem": case(reports=ALIVE, approved=approvals(approval(stem="b"), approval("x", "suppression", "b"), approval("y", 7, "c"))),
    "mutants-approved-stem-number": case(reports=ALIVE, approved=approvals(approval(stem=1), approval("x", "a", True), approval("y", "a", 1.0))),
    "mutants-approved-stem-nulls": case(reports=ALIVE, approved=approvals(approval(stem=None), approval("x", "equivalent-mutant", None))),
    "mutants-approved-stem-list": case(reports=ALIVE, approved=approvals(approval(stem=[1]))),
    "mutants-approved-stem-list-unused": case(approved=approvals(approval("x", stem={}))),
    "mutants-approved-kind-list": case(reports=ALIVE, approved=approvals(approval(stem="a"), approval("x", ["k"], "a"))),
    "mutants-approved-kind-list-unused": case(reports=ALIVE, approved=approvals(approval(stem="a"), approval("x", ["k"], "b"))),
    "mutants-approved-kind-number": case(reports=ALIVE, approved=approvals(approval(stem="a"), approval("x", 4, "a"))),
    "mutants-approved-kind-number-first": case(reports=ALIVE, approved=approvals(approval("x", None, "a"), approval(stem="a"))),
    "mutants-approvals-error": case(approved=approvals(error="clone")),
    "mutants-approvals-keys": case(approved={}),
    "mutants-approvals-order": case(reports=[b"{"], approved={}),
    "mutants-problem": case(approved=approvals(problems=({"rule": "approval-bad", "severity": "error", "module": CORE},
                                                         {"rule": "approval-bad", "severity": "info", "module": UTIL + "x"}))),
    "mutants-problem-number": case(approved=approvals(problems=(5,))),
    "mutants-problem-null": case(approved=approvals(problems=(None,))),
    "mutants-problem-string": case(approved=approvals(problems=("a module",))),
    "mutants-problem-character": case(approved=approvals(problems="x")),
    "mutants-problem-list": case(approved=approvals(problems=(["module"],))),
    "mutants-problem-list-other": case(approved=approvals(problems=(["x"],))),
    "mutants-problem-module-list": case(approved=approvals(problems=({"module": []},))),
    "mutants-problem-module-null": case(approved=approvals(problems=({"rule": "a", "severity": "x", "module": None},))),
    "mutants-problem-no-severity": case(approved=approvals(problems=({"rule": "a"},))),
    "mutants-problem-before-report": case(approved=approvals(problems=(5,)), reports=[report(baseline={TEST: run("\ud800")})]),
    # functions no mutant reaches
    "mutants-skipped-macro": skipped("core/core.c", "macro"),
    "mutants-skipped-header": skipped("core/inline.h"),
    "mutants-skipped-usr": skipped("/usr/include/stdio.h"),
    "mutants-skipped-usr-macro": skipped("/usr/include/stdio.h", "macro"),
    "mutants-skipped-absolute": skipped("/home/x/buck-out/v2/gen/gate/a/b.h"),
    "mutants-skipped-empty": skipped(""),
    "mutants-skipped-other-cell": skipped("buck-out/v2/gen/gate/third_party/x.h"),
    "mutants-skipped-other-cell-macro": skipped("buck-out/v2/gen/gate/__x__/buck-headers/third_party/x.h", "macro"),
    "mutants-skipped-own-cell": skipped("buck-out/v2/gen/product/core/x.h"),
    "mutants-skipped-own-tree": skipped("buck-out/v2/art/product/abc/__core__/buck-headers/core/x.h"),
    "mutants-skipped-own-package": skipped("buck-out/v2/art/product/abc/buck-headers/gate-mutants/x.h"),
    "mutants-skipped-own-package-itself": skipped("buck-out/v2/art/product/abc/buck-headers/gate-mutants"),
    "mutants-skipped-own-package-prefix": skipped("buck-out/v2/art/product/abc/buck-headers/gate-mutants2/x.h"),
    "mutants-skipped-second-reading": skipped("buck-out/v2/gen/product/buck-headers/a/buck-headers/gate-mutants/x.h"),
    "mutants-skipped-second-reading-macro": skipped("buck-out/v2/gen/product/buck-headers/a/buck-headers/b/x.h", "macro"),
    "mutants-skipped-adjacent-readings": skipped("buck-out/v2/gen/product/buck-headers/buck-headers/x.h", "macro"),
    "mutants-skipped-tree-last": skipped("buck-out/v2/gen/product/a/buck-headers", "macro"),
    "mutants-skipped-tree-slash": skipped("buck-out/v2/gen/product/a/buck-headers/", "macro"),
    "mutants-skipped-tree-prefix": skipped("buck-out/v2/gen/product/my-buck-headers/x.h", "macro"),
    "mutants-skipped-dots": skipped("./x/../buck-out//v2/./gen/product/y/../buck-headers/core/x.h", "macro"),
    "mutants-skipped-dots-out": skipped("buck-out/v2/gen/gate/../../../../core/x.h"),
    "mutants-skipped-cell-only": skipped("buck-out/v2/gen/gate"),
    "mutants-skipped-kind-other": skipped("buck-out/v2/tmp/gate/x.h"),
    "mutants-skipped-version-other": skipped("buck-out/v3/gen/gate/x.h"),
    "mutants-skipped-nul": skipped("buck-out/v2/gen/product/buck-headers/a\u0000b/é\ud800.h", "macro"),
    "mutants-skipped-cell-null": skipped("buck-out/v2/gen/product/core/x.h", plan={"product_cell": None}),
    "mutants-skipped-cell-list": skipped("buck-out/v2/gen/product/core/x.h", plan={"product_cell": ["product"]}),
    "mutants-skipped-cell-other": skipped("buck-out/v2/gen/shop/core/x.h", plan={"product_cell": "shop"}),
    # perf
    "mutants-perf-killed": perf(),
    "mutants-perf-alive": perf(evidence({ID3: GOOD})),
    "mutants-perf-timeout": perf(evidence({ID3: [perf_record(200, 1, status="timeout")]})),
    "mutants-perf-timeout-second": perf(evidence({ID3: [{}, {"status": "timeout"}]})),
    "mutants-perf-crash": perf(evidence({ID3: [perf_record(200, 1, status="crash"), perf_record(800, 1)]})),
    "mutants-perf-empty-records": perf(evidence({ID3: []})),
    "mutants-perf-unavailable-mutant": perf(evidence({ID3: [perf_record(200, 1, counter="x"), perf_record(800, 10 ** 9)]})),
    "mutants-perf-zero-count": perf(evidence({ID3: [perf_record(200, 0), perf_record(800, 10 ** 9)]})),
    "mutants-perf-libc": perf(evidence({ID3: [perf_record(200, 10, 1), perf_record(800, 10, 10 ** 9)]})),
    "mutants-perf-overflow": perf(evidence({ID3: [perf_record(1, 10 ** 400), perf_record(800, 10 ** 401)]})),
    "mutants-perf-missing-record": perf(evidence({})),
    "mutants-perf-missing-target": perf(evidence(targets={})),
    "mutants-perf-no-evidence": perf({"000.json": evidence(label="//x:y")}),
    "mutants-perf-no-directory": perf(inputs={"perf_results": "nowhere"}),
    "mutants-perf-null": perf(inputs={"perf_results": None}),
    "mutants-perf-baseline-unavailable": perf(evidence(baseline=[perf_record(200, 1, counter=None), perf_record(800, 1)])),
    "mutants-perf-baseline-empty": perf(evidence(baseline=[])),
    "mutants-perf-baseline-crash": perf(evidence(baseline=[perf_record(200, 1, status="crash"), perf_record(800, 1)])),
    "mutants-perf-baseline-outside": perf(evidence(baseline=SLOW)),
    "mutants-perf-baseline-outside-no-survivor": perf(evidence(baseline=SLOW), [mutant(1)]),
    "mutants-perf-baseline-overflow-no-survivor": perf(evidence(baseline=[perf_record(1, 10 ** 400), perf_record(800, 1)]), [mutant(1)]),
    "mutants-perf-no-survivor": perf(mutants=[mutant(1)]),
    "mutants-perf-same-id": perf(mutants=[SURVIVOR, mutant(3, file="core/b.c", runs={TEST: OK}, line=9)], sources=[source(), source("core/b.c")]),
    "mutants-perf-same-id-killed": perf(mutants=[SURVIVOR, mutant(3, file="core/b.c")], sources=[source(), source("core/b.c")]),
    "mutants-perf-duplicate": perf(mutants=[mutant(3, OTHER, {TEST: OK}, low=LOW), mutant(4, OTHER, {}, low=LOW, function="sub")],
                                   sources=[source(functions=("add", "sub"))]),
    "mutants-perf-approved": perf(approved=approvals(approval())),
    "mutants-perf-two-targets": perf(evidence(targets={PERF: {"baseline": GOOD, "mutants": {ID3: GOOD}},
                                                       "//gate-perf:aaa_perf": {"baseline": GOOD, "mutants": {ID3: SLOW, ID4: GOOD}},
                                                       "//gate-perf:zzz_perf": {"baseline": GOOD, "mutants": {ID3: SLOW}}}),
                                     policy=PERF_POLICY + target(name="aaa", cost="O(1)") + target(name="zzz"),
                                     lay=dict(PERF_LAYOUT, binaries=["//gate-perf:walk", "//gate-perf:aaa", "//gate-perf:zzz"],
                                              deps=dict(PERF_LAYOUT["deps"], **{"//gate-perf:aaa": [], "//gate-perf:zzz": []}))),
    "mutants-perf-first-missing": perf(evidence(targets={PERF: {"baseline": GOOD, "mutants": {ID3: SLOW}},
                                                         "//gate-perf:aaa_perf": {"baseline": GOOD, "mutants": {}}}),
                                       policy=PERF_POLICY + target(name="aaa"),
                                       lay=dict(PERF_LAYOUT, binaries=["//gate-perf:walk", "//gate-perf:aaa"],
                                                deps=dict(PERF_LAYOUT["deps"], **{"//gate-perf:aaa": []}))),
    "mutants-perf-target-unknown": perf(policy=PERF_POLICY + target(name="aaa") + target(name="zz")),
    "mutants-perf-target-unknown-unresolved": perf(policy=PERF_POLICY + target(name="aaa"),
                                                   lay=dict(PERF_LAYOUT, deps=dict(PERF_LAYOUT["deps"], **{"//core:core_test": ["//core:core", "//n:n"]}))),
    "mutants-perf-binary-no-links": perf(policy=PERF_POLICY + target(name="walk_b"),
                                         lay=dict(PERF_LAYOUT, binaries=["//gate-perf:walk", "//gate-perf:walk_b"],
                                                  deps={k: v for k, v in PERF_LAYOUT["deps"].items() if "gate" not in k})),
    "mutants-perf-binary-links": perf(lay=dict(PERF_LAYOUT, deps=dict(PERF_LAYOUT["deps"], **{"//gate-perf:walk": ["//n:n"]}))),
    "mutants-perf-other-module": perf(policy=PERF_POLICY + target(name="other", module="//other:other")),
    "mutants-perf-bundle": perf(evidence(targets={"//gate-perf:bundle_many_keys_perf": {"baseline": GOOD, "mutants": {ID3: SLOW}}}),
                                policy='[module."//core:core"]\n', inputs={"perf": "bundle"}, files=bundle(),
                                lay=dict(PERF_LAYOUT, binaries=["//gate-perf:bundle_many_keys"],
                                         deps=dict(PERF_LAYOUT["deps"], **{"//gate-perf:bundle_many_keys": []}))),
    # the perf evidence files
    "mutants-evidence-other-file": perf({"000.json": evidence(), "x.txt": b""}),
    "mutants-evidence-link": perf(links={"perf/z.json": "000.json"}),
    "mutants-evidence-invalid": perf({"000.json": b"{"}),
    "mutants-evidence-bad-utf8": perf({"000.json": b'"\xff"'}),
    "mutants-evidence-deep": perf({"000.json": b"[" * 100000}),
    "mutants-evidence-list": perf({"000.json": b"[]"}),
    "mutants-evidence-keys": perf(evidence(extra=1)),
    "mutants-evidence-schema": perf(evidence(schema=1.0)),
    "mutants-evidence-label": perf(evidence(label="x")),
    "mutants-evidence-targets-list": perf(evidence(targets=[])),
    "mutants-evidence-target-label": perf(evidence(targets={"it's": {"baseline": [], "mutants": {}}})),
    "mutants-evidence-target-null": perf(evidence(targets={PERF: None})),
    "mutants-evidence-target-keys": perf(evidence(targets={PERF: {"baseline": []}})),
    "mutants-evidence-mutants-list": perf(evidence(targets={PERF: {"baseline": 5, "mutants": []}})),
    "mutants-evidence-baseline-number": perf(evidence(targets={PERF: {"baseline": 5, "mutants": {"x": 5}}})),
    "mutants-evidence-baseline-item": perf(evidence(baseline=[{}, None])),
    "mutants-evidence-mutant-item": perf(evidence({"anything": [1]})),
    "mutants-evidence-twice": perf({"000.json": evidence(), "001.json": evidence()}),
    "mutants-evidence-unused-bad": case(perf={"000.json": b"{}"}),
    "mutants-evidence-after-approvals": case(perf={"000.json": b"{}"}, approved={}),
})

CASES.update({
    "mutantsw-ok": witness(),
    "mutantsw-survivor": witness(reports=ALIVE),
    "mutantsw-task-unread": witness(task=b"\xff"),
    "mutantsw-plan-null": witness(inputs={"plan": None}),
    "mutantsw-policy-missing": witness(inputs={"policy": "nowhere"}),
    "mutantsw-policy-invalid": witness(policy="[module\n"),
    "mutantsw-policy-module-number": witness(policy="module = 1\n"),
    "mutantsw-bundle-unread": witness(inputs={"perf": "nowhere"}),
    "mutantsw-head-missing": witness(inputs={"head": "nowhere.json"}),
    "mutantsw-head-invalid": witness(head_result=b"{"),
    "mutantsw-head-null": equal(None) | witness(witness_plan(equals_head=True), head_result=b"null"),
    "mutantsw-judged-missing": witnessed(judged=...),
    "mutantsw-judged-empty": witnessed(judged=[], layout=..., tier=...),
    "mutantsw-judged-null": witnessed(judged=None),
    "mutantsw-judged-zero": witnessed(judged=0.0),
    "mutantsw-judged-number": witnessed(judged=3),
    "mutantsw-judged-number-no-modules": witnessed(judged=3, layout=layout(libs=[])),
    "mutantsw-judged-number-nothing": witness(witness_plan(judged=3, layout=layout(libs=["//gate-perf:x"])), policy='[module."//gate-perf:x"]\n'),
    "mutantsw-judged-true": witnessed(judged=True),
    "mutantsw-judged-string": witnessed(judged="x//core:core//util:util"),
    "mutantsw-judged-string-no-modules": witnessed(judged="x", layout=layout(libs=[])),
    "mutantsw-judged-dict": witnessed(judged={"//core:core": 1}, modules=["//core:core"], chunks=[[0]], built=[0]),
    "mutantsw-judged-dict-no-modules": witnessed(judged={"a": 1}, layout=layout(libs=[])),
    "mutantsw-judged-list-null": witnessed(judged=[None], layout=layout(libs=[])),
    "mutantsw-judged-list-odd": witnessed(judged=[["//core:core"], {}, 1]),
    "mutantsw-judged-other": witnessed(judged=["//x:x"], layout=layout(libs=["//core:core", "//x:x"])),
    "mutantsw-judged-unlisted": witnessed(judged=["//core:core", "//x:x"], layout=layout(libs=["//core:core", "//x:x", "//y:y"]),
                                          modules=["//core:core"], chunks=[[0]], built=[0]),
    "mutantsw-judged-one": witness(witness_plan(judged=["//util:util"], modules=["//util:util"], chunks=[[0]], built=[0]), [UTIL_REPORT]),
    "mutantsw-without-tests": witnessed(layout=layout(tests=[])),
    "mutantsw-unresolved": witnessed(layout=linked({"//core:core_test": ["//n:n"], "//util:util_test": [5]})),
    "mutantsw-layout-missing": witnessed(layout=...),
    "mutantsw-tier-missing": witnessed(tier=...),
    "mutantsw-tier-overridden": witnessed(tier={"scope": 1, "equals_head": 2, "equal_to_head": 3, "targets": 4, "head_approvals_accepted": 5}),
    "mutantsw-tier-pairs": witnessed(tier=[["a", 1]]),
    "mutantsw-tier-key-number": witnessed(tier=[["b", 1], [1, 1]]),
    "mutantsw-tier-key-number-equals": equal(head(), tier=[[None, 1]]),
    "mutantsw-tier-after-judged": witnessed(tier=..., judged=3),
    "mutantsw-equals-missing": witnessed(equals_head=...),
    "mutantsw-equals": equal(head(findings=[HEAD_SURVIVOR, {"module": "//x:x"}, {"rule": "other", "severity": "info", "module": "//util:util"}])),
    "mutantsw-equals-no-head": witnessed(equals_head=True),
    "mutantsw-equals-approvals": witnessed(head(approvals_used=["x"]), equals_head=True),
    "mutantsw-equals-approvals-missing": witnessed(head(approvals_used=...), equals_head=True),
    "mutantsw-equals-approvals-string": witnessed(head(approvals_used=""), equals_head=True),
    "mutantsw-equals-partial": witnessed(head({"//core:core": SUMMARY}), equals_head=True),
    "mutantsw-equals-modules-list": witnessed(head(["//core:core", "//util:util"]), equals_head=True),
    "mutantsw-equals-modules-missing": witnessed(head(modules=...), equals_head="yes"),
    "mutantsw-equals-overrides-tier": equal(head(), tier={"executed_actions": 4, "cached_actions": 5, "modules": 1}),
    "mutantsw-equals-head-list": equal([]),
    "mutantsw-equals-head-string": equal("x"),
    "mutantsw-equals-no-metadata": equal({"findings": []}),
    "mutantsw-equals-metadata-list": equal({"metadata": []}),
    "mutantsw-equals-no-findings": equal({k: v for k, v in head().items() if k != "findings"}),
    "mutantsw-equals-findings-number": equal(dict(head(), findings=3)),
    "mutantsw-equals-findings-string": equal(dict(head(), findings="x")),
    "mutantsw-equals-findings-empty-string": equal(dict(head(), findings="")),
    "mutantsw-equals-finding-null": equal(head(findings=[None])),
    "mutantsw-equals-finding-module-list": equal(head(findings=[{"module": ["//core:core"]}])),
    "mutantsw-equals-finding-no-rule": equal(head(findings=[{"module": "//core:core"}])),
    "mutantsw-equals-finding-rule-list": equal(head(findings=[{"module": "//core:core", "rule": []}])),
    "mutantsw-equals-finding-rule-number": equal(head(findings=[{"module": "//core:core", "rule": 5, "severity": 6}])),
    "mutantsw-equals-finding-no-severity": equal(head(findings=[{"module": "//core:core", "rule": 5}])),
    "mutantsw-equals-summary-null": equal(head({"//core:core": None, "//util:util": SUMMARY})),
    "mutantsw-equals-summary-list": equal(head({"//core:core": [], "//util:util": SUMMARY})),
    "mutantsw-equals-summary-no-survivors": equal(head({"//core:core": {}, "//util:util": SUMMARY})),
    "mutantsw-equals-survivors-number": equal(head({"//core:core": {"survivors": 1}, "//util:util": SUMMARY})),
    "mutantsw-equals-survivors-string": equal(head({"//core:core": {"survivors": "a"}, "//util:util": SUMMARY})),
    "mutantsw-equals-survivors-empty-dict": equal(head({"//core:core": {"survivors": {}}, "//util:util": SUMMARY})),
    "mutantsw-equals-survivor-list": equal(head({"//core:core": {"survivors": [["a"]]}, "//util:util": SUMMARY})),
    "mutantsw-same-missing": witnessed(same=...),
    "mutantsw-same-number": witnessed(same=5),
    "mutantsw-same-no-head": witness(witness_plan(same=["//core:core"]), ALIVE, approved=approvals(approval(stem="head"))),
    "mutantsw-same-witness-kind": witness(witness_plan(same=["//core:core"]), ALIVE,
                                          approved=approvals(approval(stem="head"), approval(kind="witness-equivalent-mutant", stem="w"))),
    "mutantsw-same-both-used": witness(witness_plan(same=["//core:core"]),
                                       [report([SURVIVOR, mutant(4, runs={TEST: OK}), mutant(6, runs={TEST: OK})]), UTIL_REPORT],
                                       approved=approvals(approval(stem="z"), approval(ID4, "witness-equivalent-mutant", "y"),
                                                          approval("%016x" % 6, "witness-equivalent-mutant", "b"), approval("n", "a", "y"))),
    "mutantsw-approved": witness(reports=ALIVE, approved=approvals(WITNESS_APPROVAL)),
    "mutantsw-approved-head-kind": witness(reports=ALIVE, approved=approvals(approval())),
    "mutantsw-same-skipped": witness(witness_plan(same=["//core:core"], modules=["//util:util"], chunks=[[0]], built=[0]), [UTIL_REPORT], head()),
    "mutantsw-same-all-skipped": witnessed(head(), same=["//core:core", "//util:util"], modules=..., chunks=...),
    "mutantsw-same-string": witness(witness_plan(same="//core:core", modules=["//util:util"], chunks=[[0]], built=[0]), [UTIL_REPORT], head()),
    "mutantsw-same-head-without-module": witness(witness_plan(same=["//core:core"]), head_result=head({"//util:util": None})),
    "mutantsw-same-head-no-modules": witness(witness_plan(same=["//core:core"]), head_result=head(modules=...)),
    "mutantsw-same-head-list": witnessed([], same=[]),
    "mutantsw-same-head-metadata-null": witnessed({"metadata": None}, same=[]),
    "mutantsw-modules-other": witnessed(modules=["//core:core"]),
    "mutantsw-chunks-other": witnessed(chunks=[[1]]),
    "mutantsw-built-empty": witnessed(built=[]),
    "mutantsw-built-missing": witnessed(built=...),
    "mutantsw-built-twice": witnessed(built=[0, 0]),
    "mutantsw-perf-policy": witness(policy=POLICY + target()),
    "mutantsw-problem-rule": witness(approved=approvals(problems=({"rule": "survived-mutant", "severity": "info", "original": 1, "replacement": 2, "b": 3},))),
    "mutantsw-problem-no-rule": witness(approved=approvals(problems=({"severity": "info"},))),
    "mutantsw-problem-rule-dict": witness(approved=approvals(problems=({"rule": {}, "severity": "info"},))),
    "mutantsw-problem-list": witness(approved=approvals(problems=(["x"],))),
    "mutantsw-problem-string": witness(approved=approvals(problems="x")),
    "mutantsw-problem-relabelled-first": witness(approved=approvals(problems=({"severity": "info"}, 5))),
})


def chain(length):
    """A layout in which core's test links a chain of LENGTH libraries: the judge's `visit` calls itself once per library."""
    names = ["//chain:c%04d" % i for i in range(length)]
    links = {name: names[i + 1:i + 2] for i, name in enumerate(names)}
    return linked(dict(links, **{"//core:core_test": ["//core:core", names[0]]}), external=names)


# tomllib's and the judge's own Python frames, counted from the depth each is called at.
for _kind, _task, _policy, _bundle in (("arrays", 493, 491, 492), ("tables", 328, 327, 327)):
    for _offset in (0, 1):
        CASES["mutants-task-%s-%d" % (_kind, _task + _offset)] = case(task=TASK + deep(_kind, _task + _offset))
        CASES["mutants-policy-%s-%d" % (_kind, _policy + _offset)] = case(policy=POLICY + deep(_kind, _policy + _offset))
        CASES["mutantsw-policy-%s-%d" % (_kind, _task + _offset)] = witness(policy=POLICY + deep(_kind, _task + _offset))
        CASES["mutants-bundle-%s-%d" % (_kind, _bundle + _offset)] = case(inputs={"perf": "bundle"},
                                                                         files=bundle(deep(_kind, _bundle + _offset).encode()))
for _length in (988, 989):
    CASES["mutants-links-chain-%d" % _length] = case(plan(layout=chain(_length)))
    CASES["mutantsw-links-chain-%d" % _length] = witness(witness_plan(layout=chain(_length)))
for _depth in (9992, 9993):
    CASES["mutantsw-judged-nested-%d" % _depth] = witness(json.dumps(witness_plan(judged="@", layout=layout(libs=[]))).replace(
        '"@"', "[" * _depth + "]" * _depth).encode())
    _found = equal(head(findings=[dict(HEAD_SURVIVOR, nested="@")]))
    _found["files"]["head.json"] = _found["files"]["head.json"].replace(b'"@"', b"[" * _depth + b"]" * _depth)
    CASES["mutantsw-equals-finding-nested-%d" % _depth] = _found
