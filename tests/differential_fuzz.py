"""Edge cases of the `fuzz` gate, recorded in tests/cases/judge.

`fuzz_case` builds a case: the task contract, the plan of grade_fuzz, the policy, the facts of a parser module
(`//p:parse`) and its `c_fuzz` harness (`//p:fz`), the results directory of the runs and optionally the applicability
table and the regressions file. Each case below varies one thing.
"""

import hashlib
import json

from differential_facts import fact, unit

TASK = 'id = "t"\nallowed = ["**"]\n'
AUTHOR = 'id = "t"\nallowed = ["**"]\nrole = "test-author"\n'
PARSE = fact("//p:parse", units=[unit("parse.c.o", defined=["parse_run", "parse_init"])])
FZ = fact("//p:fz", "c_fuzz", ["//p:parse"], [unit("fz.c.o", defined=["LLVMFuzzerTestOneInput"], undefined=["parse_run"])])
OTHER = fact("//q:lib", units=[unit("lib.c.o", defined=["lib_go"])])
POLICY = '[module."//p:parse"]\nfuzz = true\n'
PLAN = {"query": "ok", "targets": ["root//p:fz"], "failed": [], "product_cell": "product"}
INPUTS = {"task": "TASK.toml", "plan": "plan.json", "policy": "policy.toml", "applicability": None, "facts": "facts",
          "results": "results", "regressions": None}
CRASH = b"\x00crash input"
CRASH_SHA = hashlib.sha256(CRASH).hexdigest()
SHAS = [hashlib.sha256(b"corpus %d" % i).hexdigest() for i in range(4)]
REPORT = (b"==1==ERROR: AddressSanitizer: heap-buffer-overflow\n"
          b"    #0 0x55d1 in parse_run product/p/parse.c:9:12\n"
          b"    #1 0x55d2 in LLVMFuzzerTestOneInput product/p/fz.c:11:3\n")


def stats(**extra):
    document = {"corpus_files": 2, "phase": "budget", "replayed": 2, "reproducer_sha256": "", "runs_done": 200000}
    document.update(extra)
    return document


def run(ident="t0", document=None, verdict=b"pass\n", report=b"", replayed=None, crash=None, raw_stats=None):
    """{name: bytes} of one run's files in the results directory."""
    document = stats() if document is None else document
    count = document.get("replayed", 0) if isinstance(document, dict) else 0
    lines = SHAS[:count] if replayed is None and isinstance(count, int) and count <= 4 else replayed or []
    found = {ident + ".stats.json": raw_stats if raw_stats is not None else json.dumps(document).encode(),
             ident + ".verdict": verdict, ident + ".report": report,
             ident + ".replayed": lines if isinstance(lines, bytes) else "".join(s + "\n" for s in lines).encode()}
    if crash is not None:
        found[ident + ".crash"] = crash
    return {name: data for name, data in found.items() if data is not None}


def crashed(phase="budget", report=REPORT, **extra):
    return run(document=stats(phase=phase, reproducer_sha256=CRASH_SHA, **extra), verdict=b"fail rc=1\n", report=report,
               crash=CRASH)


def table(rows):
    return {"schema": "applicability/1", "modules": rows}


def row(kind="c_library", profiles=("parser",), techniques=None, declared=(), facts=(("parser", "F-parser", "parse_run"),)):
    from_profiles = {"parser": ["cproof_no_ub", "fuzz", "model_or_property", "msan", "mutation_zero_survivors", "perf_class",
                                "pseudo_tested_zero", "structure_caps", "tests_release_san"],
                     "pure": ["model_or_property", "msan", "mutation_zero_survivors", "perf_class", "pseudo_tested_zero",
                              "structure_caps", "tests_release_san"]}
    found = techniques if techniques is not None else sorted({t for p in profiles for t in from_profiles.get(p, [])})
    return {"declared": list(declared), "facts": [list(item) for item in facts], "kind": kind, "profiles": list(profiles),
            "techniques": found}


def fuzz_case(plan=PLAN, policy=POLICY, documents=(PARSE, FZ), results=None, index=None, applicability=None,
              regressions=None, task=TASK, inputs=None, files=None, links=None):
    """A `fuzz` case; `results` defaults to one passing run of //p:fz, `index` to {"//p:fz": "t0"}."""
    found = {"TASK.toml": task.encode() if isinstance(task, str) else task,
             "plan.json": plan if isinstance(plan, bytes) else json.dumps(plan).encode(),
             "policy.toml": policy.encode() if isinstance(policy, str) else policy}
    for number, document in enumerate(documents):
        found["facts/%03d.json" % number] = document if isinstance(document, bytes) else json.dumps(document).encode()
    index = {"//p:fz": "t0"} if index is None else index
    found["results/index.json"] = index if isinstance(index, bytes) else json.dumps(index).encode()
    for name, data in (run() if results is None else results).items():
        found["results/" + name] = data
    roles = dict(INPUTS)
    if applicability is not None:
        found["applicability.json"] = applicability if isinstance(applicability, bytes) else json.dumps(applicability).encode()
        roles["applicability"] = "applicability.json"
    if regressions is not None:
        found["regressions.json"] = regressions if isinstance(regressions, bytes) else json.dumps(regressions).encode()
        roles["regressions"] = "regressions.json"
    found.update(files or {})
    case = {"gate": "fuzz", "files": {k: v for k, v in found.items() if v is not None},
            "inputs": dict(roles, **(inputs or {})), "dirs": ["results"]}
    if links:
        case["links"] = links
    return case


def plan_with(**extra):
    return dict(PLAN, **extra)


def frame(text):
    return crashed(report=b"x\n" + text.encode() + b"\nlater\n")


def nested(kind, depth):
    """`x = ...` nested DEPTH deep: arrays around a number (a1) or a string (as), or inline tables (t)."""
    if kind == "t":
        return "x = " + "{a = " * depth + "1" + "}" * depth + "\n"
    return "x = " + "[" * depth + ("1" if kind == "a1" else '"s"') + "]" * depth + "\n"


def depth_cases(prefix, make, bounds):
    return {"%s-%s-%d" % (prefix, kind, depth): make(nested(kind, depth))
            for kind, low in bounds for depth in (low, low + 1)}


CASES = {
    "fuzz-pass": fuzz_case(),
    "fuzz-test-author": fuzz_case(task=AUTHOR),
    "fuzz-test-author-no-plan": fuzz_case(task=AUTHOR, inputs={"plan": None, "policy": None}),
    "fuzz-task-bad-role": fuzz_case(task=TASK + 'role = "boss"\n'),
    "fuzz-task-missing": fuzz_case(task=None),
    "fuzz-task-toml-error": fuzz_case(task=b'id = "t"\nallowed = [\n'),
    "fuzz-query-failed": fuzz_case(plan_with(query="failed"), inputs={"policy": None, "facts": None, "results": None}),
    "fuzz-query-number": fuzz_case(plan_with(query=1)),
    "fuzz-plan-list": fuzz_case([1, 2]),
    "fuzz-plan-string": fuzz_case("ok"),
    "fuzz-plan-null-number": fuzz_case(7),
    "fuzz-plan-no-query": fuzz_case({"targets": []}),
    "fuzz-plan-invalid-json": fuzz_case(b'{"query": "ok",'),
    "fuzz-plan-duplicate-key": fuzz_case(b'{"query": "ok", "query": "ok"}'),
    "fuzz-plan-null": fuzz_case(inputs={"plan": None}),
    "fuzz-plan-no-targets": fuzz_case({"query": "ok", "failed": [], "product_cell": "product"}),
    "fuzz-plan-no-cell": fuzz_case({"query": "ok", "targets": ["x"], "failed": []}),
    "fuzz-plan-no-failed": fuzz_case({"query": "ok", "targets": ["x"], "product_cell": "product"}),
    "fuzz-no-targets": fuzz_case(plan_with(targets=[]), policy="", inputs={"facts": None, "results": None}),
    "fuzz-no-targets-zero": fuzz_case(plan_with(targets=0), policy="[global]\n"),
    "fuzz-no-targets-but-required": fuzz_case(plan_with(targets=[])),
    "fuzz-targets-without-required": fuzz_case(policy=""),
    "fuzz-policy-null": fuzz_case(inputs={"policy": None}),
    "fuzz-policy-missing": fuzz_case(policy=None),
    "fuzz-policy-directory": fuzz_case(policy=None, files={"policy.toml/x": b""}),
    "fuzz-policy-toml-error": fuzz_case(policy="[module\n"),
    "fuzz-policy-bad-utf8": fuzz_case(policy=b'x = "\xff"\n'),
    "fuzz-policy-big-integer": fuzz_case(policy='x = ' + "1" * 4301 + "\n"),
    "fuzz-policy-module-list": fuzz_case(policy="module = [1]\n"),
    "fuzz-policy-module-not-table": fuzz_case(policy='[module]\n"//p:parse" = 1\n'),
    "fuzz-policy-fuzz-string": fuzz_case(policy='[module."//p:parse"]\nfuzz = "yes"\n'),
    "fuzz-policy-runs-zero": fuzz_case(policy=POLICY + "fuzz_runs = 0\n"),
    "fuzz-policy-runs-max": fuzz_case(policy=POLICY + "fuzz_runs = 2000000\n"),
    "fuzz-policy-runs-over": fuzz_case(policy=POLICY + "fuzz_runs = 2000001\n"),
    "fuzz-policy-runs-float": fuzz_case(policy=POLICY + "fuzz_runs = 5.0\n"),
    "fuzz-policy-runs-bool": fuzz_case(policy=POLICY + "fuzz_runs = true\n"),
    "fuzz-policy-runs-huge": fuzz_case(policy=POLICY + "fuzz_runs = 99999999999999999999999\n"),
    "fuzz-policy-runs-short": fuzz_case(policy=POLICY + "fuzz_runs = 300000\n"),
    "fuzz-policy-runs-without-fuzz": fuzz_case(policy='[module."//p:parse"]\nfuzz_runs = 5\n'),
    "fuzz-policy-runs-fuzz-false": fuzz_case(policy='[module."//p:parse"]\nfuzz = false\nfuzz_runs = 5\n'),
    "fuzz-policy-profile-parser": fuzz_case(policy='[module."//p:parse"]\nprofile = "parser"\nfuzz_runs = 7\n'),
    "fuzz-policy-profile-list": fuzz_case(policy='[module."//p:parse"]\nprofile = ["ui", "parser"]\n'),
    "fuzz-policy-profile-other": fuzz_case(policy='[module."//p:parse"]\nprofile = ["ui"]\n'),
    "fuzz-policy-profile-bad": fuzz_case(policy='[module."//p:parse"]\nprofile = 3\n'),
    "fuzz-policy-profile-duplicate": fuzz_case(policy='[module."//p:parse"]\nprofile = ["ui", "ui"]\n'),
    "fuzz-policy-profile-bad-ignored": fuzz_case(policy='[module."//p:parse"]\nfuzz = true\nprofile = 3\n'),
    "fuzz-policy-odd-label": fuzz_case(policy='[module."p:parse"]\nfuzz = true\n'),
    "fuzz-policy-odd-label-not-fuzzed": fuzz_case(policy='[module."p:parse"]\nallow = []\n'),
    "fuzz-policy-no-facts": fuzz_case(policy=POLICY + '[module."//p:gone"]\nfuzz = true\n'),
    "fuzz-policy-two-modules": fuzz_case(policy=POLICY + 'fuzz_runs = 100\n[module."//q:lib"]\nfuzz = true\nfuzz_runs = 300\n',
                                         documents=(PARSE, OTHER, fact("//p:fz", "c_fuzz", ["//p:parse", "//q:lib"],
                                                                        [unit("fz.c.o", undefined=["parse_run"])]))),
    "fuzz-missing": fuzz_case(documents=(PARSE, fact("//p:fz", "c_fuzz", [], [unit("fz.c.o")]))),
    "fuzz-missing-no-harness": fuzz_case(documents=(PARSE,), index={}, results={}),
    "fuzz-harness-no-call": fuzz_case(documents=(PARSE, fact("//p:fz", "c_fuzz", ["//p:parse"], [unit("fz.c.o", undefined=["memcpy"])]))),
    "fuzz-harness-calls-in-other-unit": fuzz_case(documents=(PARSE, fact("//p:fz", "c_fuzz", ["//p:parse"], [
        unit("a.c.o"), unit("b.c.o", undefined=["parse_init"])]))),
    "fuzz-not-run": fuzz_case(index={}, results={}),
    "fuzz-not-run-skipped": fuzz_case(plan_with(failed=["root//p:fz"]), index={}, results={}),
    "fuzz-build-failed-twice": fuzz_case(plan_with(failed=["root//p:fz", "root//p:fz", "//x:y", "rootx//a:b"]), index={}, results={}),
    "fuzz-failed-dict": fuzz_case(plan_with(failed={"root//p:fz": 1}), index={}, results={}),
    "fuzz-failed-string": fuzz_case(plan_with(failed="ab"), index={}, results={}),
    "fuzz-failed-number": fuzz_case(plan_with(failed=3)),
    "fuzz-failed-number-item": fuzz_case(plan_with(failed=["root//p:fz", 3])),
    "fuzz-failed-null-item": fuzz_case(plan_with(failed=[None])),
    "fuzz-failed-list-item": fuzz_case(plan_with(failed=[[1]])),
    "fuzz-not-run-without-deps": fuzz_case(documents=(PARSE, FZ, fact("//p:fz2", "c_fuzz", [], [unit("z.c.o")])),
                                           policy=POLICY),
    "fuzz-short": fuzz_case(results=run(document=stats(runs_done=199999))),
    "fuzz-short-big-runs": fuzz_case(results=run(document=stats(runs_done=10 ** 30))),
    "fuzz-empty-corpus": fuzz_case(results=run(document=stats(corpus_files=0, replayed=0))),
    "fuzz-crash": fuzz_case(results=crashed()),
    "fuzz-crash-replay": fuzz_case(results=crashed(phase="replay", replayed=1)),
    "fuzz-crash-no-crash-file": fuzz_case(results=run(document=stats(reproducer_sha256=CRASH_SHA), verdict=b"fail rc=77\n",
                                                      report=REPORT)),
    "fuzz-crash-empty-crash-file": fuzz_case(results=run(document=stats(), verdict=b"fail rc=1\n", report=REPORT, crash=b"")),
    "fuzz-crash-file-mismatch": fuzz_case(results=run(document=stats(), verdict=b"fail rc=1\n", report=REPORT, crash=b"x")),
    "fuzz-crash-no-report": fuzz_case(results=dict(crashed(), **{"t0.report": None})),
    "fuzz-crash-report-bad-utf8": fuzz_case(results=crashed(report=b"\xff\n")),
    "fuzz-crash-report-no-frame": fuzz_case(results=crashed(report=b"nothing here\n#0 0x1 in f x.c:1\n")),
    "fuzz-pass-no-report": fuzz_case(results=dict(run(), **{"t0.report": None})),
    "fuzz-pass-with-reproducer": fuzz_case(results=run(document=stats(reproducer_sha256=CRASH_SHA))),
    "fuzz-pass-replay-phase": fuzz_case(results=run(document=stats(phase="replay"))),
    "fuzz-pass-partial-replay": fuzz_case(results=run(document=stats(replayed=1))),
    "fuzz-budget-partial-replay": fuzz_case(results=run(document=stats(replayed=1), verdict=b"fail rc=2\n", report=REPORT)),
    "fuzz-verdict-bad": fuzz_case(results=run(verdict=b"passed\n")),
    "fuzz-verdict-newlines": fuzz_case(results=run(verdict=b"pass\n\n\n")),
    "fuzz-verdict-carriage": fuzz_case(results=run(verdict=b"pass\r\n")),
    "fuzz-verdict-fail-no-rc": fuzz_case(results=run(verdict=b"fail rc=\n")),
    "fuzz-verdict-unicode-digit": fuzz_case(results=run(verdict="fail rc=٣\n".encode())),
    "fuzz-verdict-bad-utf8": fuzz_case(results=run(verdict=b"\xc3(\n")),
    "fuzz-verdict-missing": fuzz_case(results=dict(run(), **{"t0.verdict": None})),
    "fuzz-stats-missing": fuzz_case(results=dict(run(), **{"t0.stats.json": None})),
    "fuzz-stats-invalid": fuzz_case(results=run(raw_stats=b"{")),
    "fuzz-stats-nan": fuzz_case(results=run(raw_stats=b'{"runs_done": NaN}')),
    "fuzz-stats-duplicate": fuzz_case(results=run(raw_stats=b'{"phase": 1, "phase": 2}')),
    "fuzz-stats-list": fuzz_case(results=run(raw_stats=b"[]")),
    "fuzz-stats-extra-key": fuzz_case(results=run(document=stats(extra=1))),
    "fuzz-stats-missing-key": fuzz_case(results=run(document={"runs_done": 1})),
    "fuzz-stats-negative": fuzz_case(results=run(document=stats(corpus_files=-1))),
    "fuzz-stats-bool": fuzz_case(results=run(document=stats(runs_done=True))),
    "fuzz-stats-float": fuzz_case(results=run(document=stats(replayed=2.0))),
    "fuzz-stats-phase": fuzz_case(results=run(document=stats(phase="other"))),
    "fuzz-stats-phase-list": fuzz_case(results=run(document=stats(phase=["budget"]))),
    "fuzz-stats-sha-upper": fuzz_case(results=run(document=stats(reproducer_sha256=CRASH_SHA.upper()))),
    "fuzz-stats-sha-number": fuzz_case(results=run(document=stats(reproducer_sha256=0))),
    "fuzz-stats-replayed-exceeds": fuzz_case(results=run(document=stats(replayed=3, corpus_files=2))),
    "fuzz-stats-big-numbers": fuzz_case(results=run(document=stats(replayed=0, corpus_files=10 ** 25, runs_done=10 ** 40),
                                                    verdict=b"fail rc=1\n", report=REPORT)),
    "fuzz-replayed-count": fuzz_case(results=run(replayed=SHAS[:1])),
    "fuzz-replayed-bad-line": fuzz_case(results=run(replayed=[SHAS[0], "x"])),
    "fuzz-replayed-no-final-newline": fuzz_case(results=run(replayed=(SHAS[0] + "\n" + SHAS[1]).encode())),
    "fuzz-replayed-blank-line": fuzz_case(results=run(replayed=(SHAS[0] + "\n\n" + SHAS[1] + "\n").encode())),
    "fuzz-replayed-duplicates": fuzz_case(results=run(replayed=[SHAS[0], SHAS[0]])),
    "fuzz-replayed-big-count": fuzz_case(results=run(document=stats(replayed=10 ** 22, corpus_files=10 ** 22),
                                                     replayed=SHAS[:2])),
    "fuzz-replayed-missing": fuzz_case(results=dict(run(), **{"t0.replayed": None})),
    "fuzz-replayed-bad-utf8": fuzz_case(results=run(replayed=b"\xff\n")),
    "fuzz-results-null": fuzz_case(inputs={"results": None}),
    "fuzz-results-missing": fuzz_case(inputs={"results": "nowhere"}),
    "fuzz-results-file": fuzz_case(inputs={"results": "policy.toml"}),
    "fuzz-index-missing": fuzz_case(index=None, results={}, files={"results/index.json": None}),
    "fuzz-index-invalid": fuzz_case(index=b"{]"),
    "fuzz-index-bad-utf8": fuzz_case(index=b'{"\xff": 1}'),
    "fuzz-index-list": fuzz_case(index=[]),
    "fuzz-index-null": fuzz_case(index=b"null"),
    "fuzz-index-bad-label": fuzz_case(index={"p:fz": "t0"}),
    "fuzz-index-bad-id": fuzz_case(index={"//p:fz": ".t0"}),
    "fuzz-index-number-id": fuzz_case(index={"//p:fz": 1}),
    "fuzz-index-list-id": fuzz_case(index={"//p:fz": "t0", "//p:z": [1]}),
    "fuzz-index-dict-id": fuzz_case(index={"//p:fz": {}}),
    "fuzz-index-duplicate-ids": fuzz_case(index={"//p:fz": "t0", "//p:other": "t0"}),
    "fuzz-index-equal-numbers": fuzz_case(index={"//p:fz": 1, "//p:other": 1.0}),
    "fuzz-index-directory": fuzz_case(files={"results/index.json": None, "results/index.json/x": b""}),
    "fuzz-results-stray-file": fuzz_case(files={"results/zz.txt": b""}),
    "fuzz-results-stray-dir": fuzz_case(files={"results/t0.crash/x": b""}),
    "fuzz-results-symlink": fuzz_case(results=dict(run(), **{"t0.report": None}), links={"results/t0.report": "t0.verdict"}),
    "fuzz-results-dangling-link": fuzz_case(links={"results/t0.crash": "nowhere"}),
    "fuzz-results-other-id-file": fuzz_case(files={"results/t1.report": b""}),
    "fuzz-results-not-a-target": fuzz_case(index={"//p:fz": "t0", "//p:parse": "t1"}, results=dict(run(), **run("t1"))),
    "fuzz-results-unknown-target": fuzz_case(index={"//p:fz": "t0", "//z:z": "t1"}, results=dict(run(), **run("t1"))),
    "fuzz-results-two-errors": fuzz_case(index={"//p:fz": "t0", "//a:a": "t1"}, results=dict(run(verdict=b"x"), **run("t1"))),
    "fuzz-facts-null": fuzz_case(inputs={"facts": None}),
    "fuzz-facts-missing": fuzz_case(inputs={"facts": "nowhere"}),
    "fuzz-facts-bad": fuzz_case(documents=(b"{}",)),
    "fuzz-cell-bad": fuzz_case(plan_with(product_cell="Product")),
    "fuzz-cell-reserved": fuzz_case(plan_with(product_cell="gate")),
    "fuzz-cell-number": fuzz_case(plan_with(product_cell=1.5)),
    "fuzz-cell-root": fuzz_case(plan_with(product_cell="p")),
    "fuzz-regressions": fuzz_case(regressions={"//p:fz": [SHAS[0], SHAS[3]], "//z:gone": [SHAS[1]]}),
    "fuzz-regressions-replay-crash": fuzz_case(results=crashed(phase="replay", replayed=0), regressions={"//p:fz": [SHAS[3]]}),
    "fuzz-regressions-budget-crash": fuzz_case(results=crashed(), regressions={"//p:fz": [SHAS[3], SHAS[0]]}),
    "fuzz-regressions-empty": fuzz_case(regressions={}),
    "fuzz-regressions-list": fuzz_case(regressions=[1]),
    "fuzz-regressions-invalid": fuzz_case(regressions=b"{"),
    "fuzz-regressions-bad-label": fuzz_case(regressions={"p:fz": []}),
    "fuzz-regressions-bad-sha": fuzz_case(regressions={"//p:fz": ["abc"]}),
    "fuzz-regressions-not-list": fuzz_case(regressions={"//p:fz": SHAS[0]}),
    "fuzz-regressions-duplicate": fuzz_case(regressions={"//p:fz": [SHAS[0], SHAS[0]]}),
    "fuzz-regressions-missing": fuzz_case(inputs={"regressions": "nowhere.json"}),
    "fuzz-table": fuzz_case(applicability=table({"//p:parse": row(), "//q:lib": row(profiles=("pure",), facts=())}),
                            policy="", documents=(PARSE, OTHER, FZ)),
    "fuzz-table-adds-module": fuzz_case(applicability=table({"//q:lib": row(facts=())}), documents=(PARSE, OTHER, FZ)),
    "fuzz-table-module-without-facts": fuzz_case(applicability=table({"//z:z": row(facts=())})),
    "fuzz-table-runs-allowed": fuzz_case(applicability=table({"//p:parse": row()}), policy='[module."//p:parse"]\nfuzz_runs = 300000\n'),
    "fuzz-table-missing": fuzz_case(inputs={"applicability": "nowhere.json"}),
    "fuzz-table-invalid": fuzz_case(applicability=b"[1,"),
    "fuzz-table-nan": fuzz_case(applicability=b'{"schema": NaN}'),
    "fuzz-table-list": fuzz_case(applicability=[]),
    "fuzz-table-schema": fuzz_case(applicability={"schema": "applicability/2", "modules": {}}),
    "fuzz-table-extra-key": fuzz_case(applicability=dict(table({}), x=1)),
    "fuzz-table-modules-list": fuzz_case(applicability={"schema": "applicability/1", "modules": []}),
    "fuzz-table-bad-label": fuzz_case(applicability=table({"gate//p:parse": row()})),
    "fuzz-table-label-unicode": fuzz_case(applicability=table({"//p:é": row()})),
    "fuzz-table-row-list": fuzz_case(applicability=table({"//p:parse": []})),
    "fuzz-table-row-keys": fuzz_case(applicability=table({"//p:parse": dict(row(), extra=1)})),
    "fuzz-table-row-kind": fuzz_case(applicability=table({"//p:parse": row(kind="c_fuzz")})),
    "fuzz-table-row-kind-list": fuzz_case(applicability=table({"//p:parse": row(kind=["c_library"])})),
    "fuzz-table-row-unsorted": fuzz_case(applicability=table({"//p:parse": row(declared=("ui", "parser"))})),
    "fuzz-table-row-duplicate": fuzz_case(applicability=table({"//p:parse": row(profiles=("parser", "parser"))})),
    "fuzz-table-row-not-list": fuzz_case(applicability=table({"//p:parse": dict(row(), techniques="fuzz")})),
    "fuzz-table-row-facts-shape": fuzz_case(applicability=table({"//p:parse": row(facts=(("parser", "F-parser"),))})),
    "fuzz-table-row-facts-number": fuzz_case(applicability=table({"//p:parse": row(facts=(("parser", "F", 1),))})),
    "fuzz-table-row-forced": fuzz_case(applicability=table({"//p:parse": row(profiles=("pure",))})),
    "fuzz-table-row-pure-missing": fuzz_case(applicability=table({"//p:parse": row(profiles=("ui",), facts=())})),
    "fuzz-table-row-declared": fuzz_case(applicability=table({"//p:parse": row(declared=("safety",))})),
    "fuzz-table-row-techniques": fuzz_case(applicability=table({"//p:parse": row(techniques=["fuzz"])})),
    "fuzz-table-row-unknown-profile": fuzz_case(applicability=table({"//p:parse": row(profiles=("parser", "zzz"))})),
    "fuzz-table-conditional": fuzz_case(applicability=table({"//p:parse": row(
        profiles=("adapter",), facts=(("adapter", "F-adapter", "x"),),
        techniques=["fault_injection_sweep", "model_or_property", "msan", "mutation_zero_survivors", "perf_class",
                    "pseudo_tested_zero", "real_os_tests", "structure_caps", "tests_release_san"])})),
    "fuzz-frame-outside-cell": fuzz_case(results=frame("    #0 0x1 in parse_run /usr/lib/x.c:3:4")),
    "fuzz-frame-no-position": fuzz_case(results=frame("    #0 0x1 in parse_run product/p/x.c")),
    "fuzz-frame-module": fuzz_case(results=frame("    #0 0x1 in parse_run (/lib/libc.so.6+0x2)")),
    "fuzz-frame-module-nested": fuzz_case(results=frame("    #0 0x1 in f(a) (lib (x)) (y)")),
    "fuzz-frame-module-only": fuzz_case(results=frame("    #0 0x1 in  (x)")),
    "fuzz-frame-two-colons": fuzz_case(results=frame("    #0 0x1 in f product/a:b.c:1:2:3")),
    "fuzz-frame-colon-start": fuzz_case(results=frame("\t#12 0xAbZ in :1:2")),
    "fuzz-frame-colon-only": fuzz_case(results=frame("  #0 0x1 in :1")),
    "fuzz-frame-digits-path": fuzz_case(results=frame("  #0 0x1 in 12:3")),
    "fuzz-frame-cell-only": fuzz_case(results=frame("  #0 0x1 in f product:3")),
    "fuzz-frame-cell-slash": fuzz_case(results=frame("  #0 0x1 in f product/:3")),
    "fuzz-frame-leaves-cell": fuzz_case(results=frame("  #0 0x1 in f product/../x.c:3")),
    "fuzz-frame-dot": fuzz_case(results=frame("  #0 0x1 in f product/./.:3")),
    "fuzz-frame-buck-out": fuzz_case(results=frame("  #0 0x1 in f product/buck-out/gen/x.c:3")),
    "fuzz-frame-buck-out-like": fuzz_case(results=frame("  #0 0x1 in f product/buck-outx/x.c:3")),
    "fuzz-frame-double-slash": fuzz_case(results=frame("  #0 0x1 in f product//x.c:3")),
    "fuzz-frame-normalised": fuzz_case(results=frame("  #0 0x1 in f product/a/../../b.c:3:1")),
    "fuzz-frame-kept-spelling": fuzz_case(results=frame("  #0 0x1 in f product/a/./b/../c.c:3:1")),
    "fuzz-frame-nul": fuzz_case(results=frame("  #0 0x1 in f product/a\x00b.c:3")),
    "fuzz-frame-unicode-space": fuzz_case(results=frame("　\u0085#0 0x1 in f product/x.c:3 product/y.c:4")),
    "fuzz-frame-no-space": fuzz_case(results=frame("#0 0x1 in f product/x.c:3")),
    "fuzz-frame-no-hex": fuzz_case(results=frame(" #0 0x in f x.c:1")),
    "fuzz-frame-carriage": fuzz_case(results=frame(" #0 0x1 in f product/x.c:1\r")),
    "fuzz-frame-long": fuzz_case(results=frame(" #0 0x1 in " + "é" * 290 + " product/" + "a" * 40 + ".c:1:2")),
    "fuzz-frame-long-refused": fuzz_case(results=frame(" #0 0x1 in f product/" + "é/" * 200 + "..:1")),
    "fuzz-frame-empty-function": fuzz_case(results=frame(" #0 0x1 in ")),
    "fuzz-frame-second-line": fuzz_case(results=crashed(report=b" #0 0x1 in\n  #1 0x2 in g product/y.c:2\n")),
    "fuzz-frame-other-cell": fuzz_case(plan_with(product_cell="shop"), results=frame("  #0 0x1 in f shop/x.c:3 product/y.c:4")),
}
# tomllib's frames: TASK.toml is read one frame deeper than by `contract`, the policy two (judge) and three (run) deeper.
CASES.update(depth_cases("fuzz-task-depth", lambda text: fuzz_case(task=TASK + text), (("a1", 493), ("as", 492), ("t", 328))))
CASES.update(depth_cases("fuzz-policy-depth-first", lambda text: fuzz_case(plan_with(targets=[]), policy=text),
                         (("a1", 493), ("as", 492), ("t", 328))))
CASES.update(depth_cases("fuzz-policy-depth-second", lambda text: fuzz_case(policy=POLICY + text), (("a1", 492), ("t", 328))))
