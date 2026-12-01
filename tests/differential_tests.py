"""Edge cases of the `tests-release`, `tests-san`, `tests-msan` and `tests-tsan` gates (tests/differential.py).

`tests_case` builds a `tests-release` (or `tests-san`) case and `sanitizer_case` a `tests-msan` or `tests-tsan` one:
the task contract, the expected and previous id lists, the results files, the resolved approvals and, for the
sanitizer modes, the planner's plan and the release results; the cases below vary one thing each.
"""

import json

from differential_facts import AUTHOR, lines, record

IMPLEMENTER = 'id = "t"\nallowed = ["**"]\n'
RESOLVED = {"error": None, "problems": [], "valid": []}
TESTS_INPUTS = {"task": "TASK.toml", "results": "results", "expected": "expected-tests.json",
                "previous": "previous-tests.json", "approvals": "approvals.resolved.json"}


def passing(test_id, **extra):
    return record(test_id, status="pass", reason=None, **extra)


def ids_bytes(value):
    return value if value is None or isinstance(value, bytes) else json.dumps({"ids": list(value)}).encode()


def approval(scope, stem="s" * 64, kind="test-removal", **extra):
    return dict({"kind": kind, "scope": scope, "reason": "r", "repo_sha": "a" * 40, "stem": stem}, **extra)


def resolved(**extra):
    return json.dumps(dict(RESOLVED, **extra)).encode()


def tests_case(results=None, expected=("a/x", "a/y"), previous=None, approvals=None, task=IMPLEMENTER, gate="tests-release",
               inputs=None, files=None):
    found = {"TASK.toml": task.encode() if isinstance(task, str) else task, "expected-tests.json": ids_bytes(expected),
             "previous-tests.json": ids_bytes(previous),
             "approvals.resolved.json": approvals if approvals is not None else resolved()}
    default = {"t.jsonl": lines(passing("a/x"), passing("a/y"))}
    for name, content in (default if results is None else results).items():
        found["results/" + name] = content
    found.update(files or {})
    roles = dict(TESTS_INPUTS, previous="previous-tests.json" if previous is not None else None)
    return {"gate": gate, "files": {k: v for k, v in found.items() if v is not None}, "inputs": dict(roles, **(inputs or {})),
            "dirs": ["results"]}


def removal(approvals, removed=("a/gone",)):
    return tests_case(previous=("a/x",) + tuple(removed), approvals=resolved(valid=approvals))


ATTRIBUTES = {"root//a:a_results": ["//a:a_test", False], "root//b:b_results": ["//b:b_test", True]}
BUILD = {"exit_code": 0, "outcomes": [["root//a:a_results", "built"]], "startup": False}
RELEASE = {"000-root__a_a_results.jsonl": lines(passing("a/x")), "001-root__b_b_results.jsonl": lines(passing("b/y"))}
SANITIZER_INPUTS = {"task": "TASK.toml", "plan": "plan.json", "release": "release", "results": "results",
                    "expected": "expected-tests.json", "approvals": "approvals.resolved.json"}


def plan(attributes=None, blockers=None, build=None, **extra):
    document = {"attributes": ATTRIBUTES if attributes is None else attributes, "blockers": {} if blockers is None else blockers,
                "build": BUILD if build is None else build}
    document.update(extra)
    return document


def sanitizer_case(document=None, gate="tests-msan", release=None, results=None, expected=("a/x", "b/y"), task=IMPLEMENTER,
                   approvals=None, raw_plan=None):
    found = {"TASK.toml": task.encode(), "expected-tests.json": ids_bytes(expected),
             "plan.json": raw_plan if raw_plan is not None else json.dumps(plan() if document is None else document).encode(),
             "approvals.resolved.json": approvals if approvals is not None else resolved()}
    for name, content in (RELEASE if release is None else release).items():
        found["release/" + name] = content
    default = {"t.jsonl": lines(passing("a/x"), passing("b/y"))}
    for name, content in (default if results is None else results).items():
        found["results/" + name] = content
    return {"gate": gate, "files": found, "inputs": dict(SANITIZER_INPUTS), "dirs": ["release", "results"]}


def tsan(document=None, **extra):
    return sanitizer_case(document, "tests-tsan", **extra)


TESTS_CASES = {
    "tests-ok": tests_case(),
    "tests-san-ok": tests_case(gate="tests-san"),
    "tests-statuses": tests_case(expected=("a/x", "a/y", "a/z", "a/w", "a/v"),
                                 results={"t.jsonl": lines(record("a/x"), passing("a/y", asserts=0), record("a/z", status="skip"),
                                                           passing("a/v"), passing("a/v"), passing("b/pass"), record("b/fail"),
                                                           record("b/skip", status="skip"), record("b/dup"), passing("b/dup"))}),
    "tests-author": tests_case(task=AUTHOR, expected=("a/x", "a/y", "a/z"),
                               results={"t.jsonl": lines(record("a/x"), passing("a/y", asserts=0), passing("a/z"), passing("a/z"),
                                                         record("b/fail"), record("b/skip", status="skip"))}),
    "tests-files": tests_case(results={"b.jsonl": lines(passing("a/x")), "a.jsonl": lines(passing("a/y"), summary=False),
                                       "c.txt": b"", "d.jsonl/x": b"", ".jsonl": lines()}),
    "tests-no-results": tests_case(results={}),
    "tests-expected-empty": tests_case(expected=(), results={"t.jsonl": lines()}),
    "tests-results-missing": tests_case(inputs={"results": "nowhere"}),
    "tests-results-file": tests_case(inputs={"results": "TASK.toml"}),
    "tests-malformed": tests_case(results={"t.jsonl": lines(passing("a/x"), passing("a/y"), record(reason="é" * 1025),
                                                            record(asserts=-1), record(asserts=1.0), record(asserts=True),
                                                            record(status="FAIL"), record(status=None), record("bad"),
                                                            record(extra=1), {"id": "a/new", "status": "fail"}, "not json",
                                                            "[1]", "\xff", record(reason=5), "", "  ", '{"a": 1, "a": 2}',
                                                            '{"summary": 1, "id": "a/b"}', '{"summary": {"total": 1}}',
                                                            '{"summary": {"total": 1, "passed": -1}}', '{"summary": []}',
                                                            '{"id": NaN}', "[" * 100000, summary=False)}),
    "tests-after-summary": tests_case(results={"t.jsonl": lines(passing("a/x")) + lines(passing("a/y"), summary=False) +
                                               b'{"summary": {"total": 1, "passed": 1}}\n{"summary": 3}\n'}),
    "tests-summary-mismatch": tests_case(results={"t.jsonl": lines(passing("a/x"), passing("a/y"), summary=False) +
                                                  b'{"summary": {"total": 123456789012345678901234567890, "passed": -0}}\n'}),
    "tests-summary-counts": tests_case(results={"t.jsonl": lines(passing("a/x"), passing("a/y"), record("a/z"), summary=False) +
                                                b'{"summary": {"total": 3, "passed": 3}}\n'}),
    "tests-crlf-and-blank": tests_case(results={"t.jsonl": b"\n" + lines(passing("a/x"), passing("a/y")).replace(b"\n", b"\r\n")}),
    "tests-no-final-newline": tests_case(results={"t.jsonl": lines(passing("a/x"), passing("a/y")).rstrip(b"\n")}),
    "tests-asserts-big": tests_case(results={"t.jsonl": lines(passing("a/x", asserts=10 ** 30), passing("a/y", asserts=-0))}),
    "tests-previous": tests_case(previous=("a/x",)),
    "tests-previous-null": tests_case(previous=None),
    "tests-previous-invalid": tests_case(previous=b"{"),
    "tests-previous-missing": tests_case(previous=None, inputs={"previous": "nowhere.json"}),
    "tests-expected-bad": tests_case(expected=("a/x", "bad")),
    "tests-expected-missing": tests_case(expected=None),
    "tests-removed": removal([], removed=("a/gone", "a/also")),
    "tests-removal-approved": removal([approval("a/gone", "s2"), approval("a/also", "s1"), approval("a/gone", "s0")],
                                      removed=("a/gone", "a/also", "a/third")),
    "tests-removal-other-kind": removal([approval("a/gone", kind="suppression"), approval("a/gone", kind=["test-removal"])]),
    "tests-removal-scope-types": removal([approval(1), approval(["a/gone"]), approval(None)]),
    "tests-removal-stems-numbers": removal([approval("a/gone", 2), approval("a/also", 1), approval("a/third", 1.0)],
                                           removed=("a/gone", "a/also", "a/third")),
    "tests-removal-first-wins": removal([approval("a/gone", "s9"), approval("a/gone", "s1"), approval("a/gone", "s5")]),
    "tests-removal-stems-big": removal([approval("a/gone", 10 ** 30), approval("a/also", 10 ** 30 + 1), approval("a/third", 10 ** 30)],
                                       removed=("a/gone", "a/also", "a/third")),
    "tests-removal-stems-equal": removal([approval("a/gone", 1.0), approval("a/also", True), approval("a/third", 1)],
                                        removed=("a/gone", "a/also", "a/third")),
    "tests-removal-stem-bool": removal([approval("a/gone", True), approval("a/also", 1)], removed=("a/gone", "a/also")),
    "tests-removal-stem-list": removal([approval("a/gone", ["s"])]),
    "tests-removal-stem-dict": removal([approval("a/gone", {"s": 1})]),
    "tests-removal-stem-null": removal([approval("a/gone", None)]),
    "tests-removal-extra-keys": removal([approval("a/gone", extra=1)]),
    "tests-approvals-problems": tests_case(approvals=resolved(problems=[{"rule": "forged-approval", "severity": "error", "file": "x"},
                                                                        {"rule": "note", "severity": "info"}])),
    "tests-approvals-problems-info": tests_case(approvals=resolved(problems=[{"rule": "note", "severity": "info", "x": [1, {}]}])),
    "tests-approvals-problem-string": tests_case(approvals=resolved(problems=["ab"])),
    "tests-approvals-problem-dict-keys": tests_case(approvals=resolved(problems={"severity": "error"})),
    "tests-approvals-problem-error-first": tests_case(approvals=resolved(problems=[{"severity": "error"}, "ab", 3])),
    "tests-approvals-problem-no-severity": tests_case(approvals=resolved(problems=[{"rule": "x"}])),
    "tests-approvals-problems-string": tests_case(approvals=resolved(problems="")),
    "tests-approvals-problems-number": tests_case(approvals=resolved(problems=3)),
    "tests-approvals-problems-null": tests_case(approvals=resolved(problems=None)),
    "tests-approvals-error": tests_case(approvals=resolved(error="resolving failed: ssh-keygen")),
    "tests-approvals-error-values": tests_case(approvals=resolved(error=[1, "a", None, True])),
    "tests-approvals-error-false": tests_case(approvals=resolved(error=False)),
    "tests-approvals-not-dict": tests_case(approvals=b"[]"),
    "tests-approvals-extra-key": tests_case(approvals=resolved(x=1)),
    "tests-approvals-missing-key": tests_case(approvals=b'{"error": null, "valid": []}'),
    "tests-approvals-invalid": tests_case(approvals=b'{"error": null,'),
    "tests-approvals-not-utf8": tests_case(approvals=b'{"error": "\xff"}'),
    "tests-approvals-missing": tests_case(approvals=None, files={"approvals.resolved.json": None},
                                          inputs={"approvals": "nowhere.json"}),
    "tests-approvals-valid-number": tests_case(approvals=resolved(valid=3)),
    "tests-approvals-valid-null": tests_case(approvals=resolved(valid=None)),
    "tests-approvals-valid-string": tests_case(approvals=resolved(valid="ab")),
    "tests-approvals-valid-empty-string": tests_case(approvals=resolved(valid="")),
    "tests-approvals-valid-dict": tests_case(approvals=resolved(valid={"kind": 1})),
    "tests-approvals-valid-list-item": tests_case(approvals=resolved(valid=[["test-removal"]])),
    "tests-approvals-valid-number-item": tests_case(approvals=resolved(valid=[1.5])),
    "tests-approvals-valid-missing-key": tests_case(approvals=resolved(valid=[{"kind": "x", "scope": "y"}])),
    "tests-task-bad": tests_case(task='id = "t"\n'),
    "tests-task-toml-error": tests_case(task='id = \n'),
    "tests-task-not-utf8": tests_case(task=b'id = "\xff"\n'),
    "tests-task-nested-493": tests_case(task=IMPLEMENTER + "x = " + "[" * 493 + "1" + "]" * 493 + "\n"),
    "tests-task-nested-494": tests_case(task=IMPLEMENTER + "x = " + "[" * 494 + "1" + "]" * 494 + "\n"),
    "tests-task-tables-328": tests_case(task=IMPLEMENTER + "x = " + "{a = " * 328 + "1" + "}" * 328 + "\n"),
    "tests-task-tables-329": tests_case(task=IMPLEMENTER + "x = " + "{a = " * 329 + "1" + "}" * 329 + "\n"),
    "tests-order": tests_case(task='id = "t"\n', expected=b"{", approvals=b"{", inputs={"results": "nowhere"}),
    "tests-order-expected": tests_case(expected=b"{", approvals=b"{", inputs={"results": "nowhere"}),
    "tests-order-results": tests_case(approvals=b"{", inputs={"results": "nowhere"}),
}

SANITIZER_CASES = {
    "tests-msan-ok": sanitizer_case(),
    "tests-tsan-ok": tsan(expected=("a/x", "b/y", "b/z"), results={"t.jsonl": lines(passing("b/y"), record("c/q"))}),
    "tests-tsan-no-threads": tsan(plan(attributes={"root//a:a_results": ["//a:a_test", False]}), release={
        "000-root__a_a_results.jsonl": lines(passing("a/x"))}),
    "tests-tsan-truthiness": tsan(plan(attributes={"root//a:a_results": ["m", 1], "root//b:b_results": ["n", ""]})),
    "tests-tsan-blockers-ignored": tsan(plan(blockers=[1])),
    "tests-tsan-no-blockers": tsan({"attributes": ATTRIBUTES, "build": BUILD}),
    "tests-msan-blocked": sanitizer_case(plan(blockers={"//b:b_test": "libfoo.so", "//a:a_test": None}),
                                         expected=("a/x", "b/y", "c/z"), results={"t.jsonl": lines(passing("a/x"), passing("c/z"))}),
    "tests-msan-all-blocked": sanitizer_case(plan(blockers={"//b:b_test": 0, "//a:a_test": [1, "x"]})),
    "tests-msan-module-types": sanitizer_case(plan(attributes={"root//a:a_results": [1, 0], "root//b:b_results": [None, 0]},
                                                   blockers={"1": "x"})),
    "tests-msan-module-list": sanitizer_case(plan(attributes={"root//a:a_results": [["//a"], 0]}),
                                             release={"000-root__a_a_results.jsonl": lines()}),
    "tests-msan-blockers-list": sanitizer_case(plan(blockers=[])),
    "tests-msan-blockers-list-no-labels": sanitizer_case(plan(attributes={}, blockers=[]), release={}),
    "tests-msan-no-targets": sanitizer_case(plan(attributes={}), release={}),
    "tests-msan-pair-short": sanitizer_case(plan(attributes={"root//a:a_results": []}),
                                            release={"000-root__a_a_results.jsonl": lines()}),
    "tests-tsan-pair-short": tsan(plan(attributes={"root//a:a_results": ["x"]}), release={"000-root__a_a_results.jsonl": lines()}),
    "tests-tsan-pair-string": tsan(plan(attributes={"root//a:a_results": "xy"}), release={"000-root__a_a_results.jsonl": lines()}),
    "tests-tsan-pair-dict": tsan(plan(attributes={"root//a:a_results": {"1": True}}),
                                 release={"000-root__a_a_results.jsonl": lines()}),
    "tests-msan-pair-number": sanitizer_case(plan(attributes={"root//a:a_results": 5}),
                                             release={"000-root__a_a_results.jsonl": lines()}),
    "tests-msan-attributes-list": sanitizer_case(plan(attributes=["root//b:b_results", "root//a:a_results"])),
    "tests-msan-attributes-ints": sanitizer_case(plan(attributes=[2, 1])),
    "tests-msan-attributes-number": sanitizer_case(plan(attributes=7)),
    "tests-msan-attributes-string": sanitizer_case(plan(attributes="ab"), release={"000-a.jsonl": lines(), "001-b.jsonl": lines()}),
    "tests-msan-no-attributes": sanitizer_case({"blockers": {}, "build": BUILD}),
    "tests-msan-plan-list": sanitizer_case(raw_plan=b"[]"),
    "tests-msan-plan-invalid": sanitizer_case(raw_plan=b"{"),
    "tests-msan-release-missing": sanitizer_case(release={"000-root__a_a_results.jsonl": lines()}),
    "tests-msan-release-directory": sanitizer_case(release={"000-root__a_a_results.jsonl": lines(),
                                                            "001-root__b_b_results.jsonl/x": b""}),
    "tests-msan-release-bad-lines": sanitizer_case(release={"000-root__a_a_results.jsonl": b"x\n" + lines(record("a/x"), record("a/q")),
                                                            "001-root__b_b_results.jsonl": b""}, expected=("a/x", "b/y", "q/q")),
    "tests-msan-label-names": sanitizer_case(plan(attributes={"root//ü:x y": ["m", False], "r@//a:b+c": ["n", False],
                                                              "root//a:A-z_0.9": ["o", False]}),
                                             release={"000-r___a_b_c.jsonl": lines(), "001-root__a_A-z_0.9.jsonl": lines(),
                                                      "002-root____x_y.jsonl": lines()}, expected=("a/x",),
                                             results={"t.jsonl": lines(passing("a/x"))}),
    "tests-msan-many-labels": sanitizer_case(plan(attributes={"l%02d" % i: ["m", False] for i in range(12)}),
                                             release={"%03d-l%02d.jsonl" % (i, i): lines() for i in range(12)}),
    "tests-msan-startup": sanitizer_case(plan(build={"exit_code": 1, "startup": True, "outcomes": [["x", "failed"]]})),
    "tests-msan-startup-string-zero": sanitizer_case(plan(build={"exit_code": "0", "startup": 1, "outcomes": []})),
    "tests-msan-exit-float-zero": sanitizer_case(plan(build={"exit_code": 0.0, "outcomes": []})),
    "tests-msan-build-failed": sanitizer_case(plan(build={"exit_code": 3, "startup": False,
                                                          "outcomes": [["x", "failed"], ["y", "missing-output"], ["z", "built"]]})),
    "tests-msan-build-exit-only": sanitizer_case(plan(build={"exit_code": 2, "startup": 0, "outcomes": [["x", "built"]]})),
    "tests-msan-build-odd-outcome": sanitizer_case(plan(build={"exit_code": 0, "outcomes": [["x", "odd"]]})),
    "tests-msan-build-null": sanitizer_case({"attributes": ATTRIBUTES, "blockers": {}, "build": None}),
    "tests-msan-build-no-startup": sanitizer_case(plan(build={"exit_code": 1, "outcomes": []})),
    "tests-msan-no-build": sanitizer_case({"attributes": ATTRIBUTES, "blockers": {}}),
    "tests-tsan-build-null-no-threads": tsan({"attributes": {}, "blockers": {}, "build": None}, release={}),
    "tests-msan-author": sanitizer_case(task=AUTHOR, results={"t.jsonl": lines(record("a/x"), record("q/q"))}),
    "tests-msan-task-nested-494": sanitizer_case(task=IMPLEMENTER + "x = " + "[" * 494 + "1" + "]" * 494 + "\n"),
    "tests-msan-task-nested-495": sanitizer_case(task=IMPLEMENTER + "x = " + "[" * 495 + "1" + "]" * 495 + "\n"),
    "tests-msan-task-bad-after-build": sanitizer_case(plan(build={"exit_code": 1, "startup": False, "outcomes": [["x", "failed"]]}),
                                                      task="id = 1\n"),
    "tests-msan-expected-bad": sanitizer_case(expected=("bad",)),
    "tests-msan-approvals-bad": sanitizer_case(approvals=b"[]"),
    "tests-msan-results-empty": sanitizer_case(results={}),
    "tests-msan-label-nul": sanitizer_case(plan(attributes={"root//a:a\u0000": ["m", False]}),
                                           release={"000-root__a_a_.jsonl": lines(passing("a/x"))}, expected=("a/x",),
                                           results={"t.jsonl": lines(passing("a/x"))}),
    "tests-msan-attributes-nulls": sanitizer_case(plan(attributes=[None, None])),
    "tests-msan-attributes-null": sanitizer_case(plan(attributes=[None])),
    "tests-msan-attributes-mixed": sanitizer_case(plan(attributes=["root//a:a_results", 1])),
    "tests-msan-attributes-mixed-run": sanitizer_case(plan(attributes=[3, 2, 1, "a", 0])),
    "tests-msan-attributes-numbers": sanitizer_case(plan(attributes=[2, 1.5, True, 0.5])),
    "tests-msan-attributes-lists": sanitizer_case(plan(attributes=[[2], [1, "a"], [1, 2]])),
    "tests-msan-attributes-dicts": sanitizer_case(plan(attributes=[{}, {}])),
    "tests-tsan-attributes-ascending": tsan(plan(attributes=[1, 2, 3, None, 5])),
}

CASES = dict(TESTS_CASES, **SANITIZER_CASES)
