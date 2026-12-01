"""Edge cases of the `mode-divergence` gate (tests/differential.py).

`modes_case` builds a case: the planner's plan and one directory per mode (`release`, `san`, `msan`, `tsan`) of facts
files with their `.calls.json` partners. By default every mode has the same two targets; the cases below vary one
thing each.
"""

import json

from differential_facts import fact, site, unit

MODES = ("san", "msan", "tsan")
TARGETS = ("root//core:core_facts", "root//app:app_facts")
INPUTS = {"plan": "plan.json", "release": "modes/release", "san": "modes/san", "msan": "modes/msan", "tsan": "modes/tsan",
          "release_san": None, "release_msan": None, "release_tsan": None}


def calls(label, units):
    return {"label": label, "schema": 1, "units": [{"name": name, "calls": list(found)} for name, found in units]}


def call(name, file="core/core.c", line=3):
    return {"name": name, "file": file, "line": line}


CORE = fact(units=[unit("core.c.o", identifiers=[site("__builtin_expect")])])
APP = fact("//app:app", "c_binary", ["//core:core"], [unit("main.c.o")])
CORE_CALLS = calls("//core:core", [("core.c.o", [call("core_add")])])
APP_CALLS = calls("//app:app", [("main.c.o", [call("core_add", "app/main.c", 7)])])


def directory(*pairs):
    """{name: bytes} of a mode directory: NNN.json and NNN.calls.json for each (facts, calls) pair."""
    found = {}
    for index, (facts, partner) in enumerate(pairs):
        found["%03d.json" % index] = facts if isinstance(facts, bytes) else json.dumps(facts).encode()
        if partner is not None:
            found["%03d.calls.json" % index] = partner if isinstance(partner, bytes) else json.dumps(partner).encode()
    return found


def plan(release=TARGETS, existing=None, blocked=(), built=None, **extra):
    existing = existing if existing is not None else {mode: ["%s_%s" % (label, mode) for label in release] for mode in MODES}
    release = list(release) if isinstance(release, tuple) else release
    built = built if built is not None else dict({"release": release}, **existing)
    document = {"release": release if not isinstance(release, tuple) else list(release), "existing": existing, "msan_blocked": list(blocked), "built": built}
    document.update(extra)
    return document


def modes_case(document=None, release=None, others=None, raw_plan=None, inputs=None, files=None):
    """`release` and `others` ({mode: directory}) default to CORE and APP with their calls in every mode."""
    found = {"plan.json": raw_plan if raw_plan is not None else json.dumps(plan() if document is None else document).encode()}
    default = directory((CORE, CORE_CALLS), (APP, APP_CALLS))
    for name, data in (default if release is None else release).items():
        found["modes/release/" + name] = data
    for mode in MODES:
        for name, data in ((others or {}).get(mode, default)).items():
            found["modes/%s/%s" % (mode, name)] = data
    found.update(files or {})
    return {"gate": "mode-divergence", "files": {k: v for k, v in found.items() if v is not None},
            "inputs": dict(INPUTS, **(inputs or {})), "dirs": ["modes/release", "modes/san", "modes/msan", "modes/tsan"]}


def core_with(**extra):
    return fact(units=[unit("core.c.o", **extra)])


def san_only(facts, partner=CORE_CALLS, modes=("san",)):
    return {mode: directory((facts, partner), (APP, APP_CALLS)) for mode in modes}


THIRD = fact("gate//third_party/lvgl:lvgl", "c_third_party", units=[unit("lv.o")])
THIRD.pop("system_libs")

CASES = {
    "modes-ok": modes_case(),
    "modes-divergent-items": modes_case(others=san_only(core_with(
        pragmas=[{"text": "GCC diagnostic", "file": "core/core.c", "line": 2}],
        attributes=[site("noinline"), site("noinline", line=4)], identifiers=[site("__asm__"), site("__builtin_expect")],
        line_directives=[site("1", file="core/core.h")]), calls("//core:core", [("core.c.o", [call("core_sub"), call("core_add", line=-0)])]),
        modes=("san", "tsan"))),
    "modes-divergent-release-only": modes_case(release=directory((core_with(identifiers=[site("__builtin_expect"), site("x", line=10 ** 30)]),
                                                                  calls("//core:core", [("core.c.o", [call("b"), call("a"), call("a")])])),
                                                                 (APP, APP_CALLS))),
    "modes-no-release": modes_case(plan(release=[], existing={"san": ["x_san", "root//core:core_facts_san"], "msan": [], "tsan": []})),
    "modes-no-release-dict": modes_case(plan(release={}, existing={"san": [], "msan": ["a_msan"], "tsan": ["b_tsan", "c"]})),
    "modes-orphan-twins": modes_case(plan(existing={"san": ["root//core:core_facts_san", "root//app:app_facts_san", "x_san"],
                                                    "msan": ["root//core:core_facts_msan", "root//app:app_facts_msan", "é_msan"],
                                                    "tsan": ["root//core:core_facts_tsan", "root//app:app_facts_tsan", "ts"]})),
    "modes-missing-twins": modes_case(plan(existing={"san": ["root//core:core_facts_san"], "msan": [], "tsan": ["root//app:app_facts_tsan"]})),
    "modes-msan-blocked": modes_case(plan(existing={"san": [t + "_san" for t in TARGETS], "msan": ["root//core:core_facts_msan"],
                                                    "tsan": [t + "_tsan" for t in TARGETS]},
                                          blocked=["root//app:app_facts"]),
                                     others={"msan": directory((CORE, CORE_CALLS))}),
    "modes-msan-blocked-cut": modes_case(plan(existing={"san": [t + "_san" for t in TARGETS], "msan": ["root//core:core_facts_msan"],
                                                        "tsan": [t + "_tsan" for t in TARGETS]},
                                              blocked=["root//app:app_facts"]),
                                         others={"msan": directory((core_with(pragmas=[{"text": "x", "file": "f", "line": 1}]),
                                                                    CORE_CALLS))},
                                         inputs={"release_msan": "modes/cut"},
                                         files={"modes/cut/000.json": json.dumps(CORE).encode(),
                                                "modes/cut/000.calls.json": json.dumps(CORE_CALLS).encode()}),
    "modes-not-built": modes_case(plan(built={"release": ["root//core:core_facts"], "san": [], "tsan": TARGETS})),
    "modes-built-missing-mode": modes_case(plan(built={"release": list(TARGETS), "san": [t + "_san" for t in TARGETS]})),
    "modes-release-string": modes_case(plan(release="ab", existing={m: [] for m in MODES}, built={"release": "ab"})),
    "modes-release-dict": modes_case(plan(release={"root//core:core_facts": 1, "root//app:app_facts": 2})),
    "modes-release-number": modes_case(plan(release=3, existing={m: [] for m in MODES})),
    "modes-release-number-existing": modes_case(plan(release=3, existing={"san": ["a_san"], "msan": [], "tsan": []})),
    "modes-release-ints": modes_case(plan(release=[1, 2], existing={m: ["1_" + m] for m in MODES}, built={"release": [1, 2.0]})),
    "modes-existing-int": modes_case(plan(existing={"san": [1], "msan": [], "tsan": []})),
    "modes-existing-dict-label": modes_case(plan(existing={"san": [{}], "msan": [], "tsan": []})),
    "modes-existing-list-label": modes_case(plan(existing={"san": [["a", "b", "c", "d", "e"]], "msan": [], "tsan": []})),
    "modes-existing-unhashable": modes_case(plan(existing={"san": ["root//core:core_facts_san", ["x"]], "msan": [], "tsan": []})),
    "modes-existing-missing-mode": modes_case(plan(existing={"san": [], "msan": []})),
    "modes-blocked-unhashable": modes_case(plan(blocked=[["x"]])),
    "modes-blocked-missing": modes_case({"release": list(TARGETS), "existing": plan()["existing"], "built": plan()["built"]}),
    "modes-blocked-label-unhashable": modes_case(plan(release=[["x"]], existing={m: [] for m in MODES})),
    "modes-built-list": modes_case(plan(built=[])),
    "modes-plan-no-built": modes_case({"release": [], "existing": {}}),
    "modes-plan-list": modes_case(raw_plan=b"[]"),
    "modes-plan-invalid": modes_case(raw_plan=b"{"),
    "modes-release-null-role": modes_case(inputs={"release": None}),
    "modes-san-null-role": modes_case(inputs={"san": None}),
    "modes-release-side": modes_case(inputs={"release_san": "modes/cut"},
                                     files={"modes/cut/000.json": json.dumps(CORE).encode(),
                                            "modes/cut/000.calls.json": json.dumps(CORE_CALLS).encode()}),
    "modes-release-side-empty-mode": modes_case(plan(existing={"san": [], "msan": [t + "_msan" for t in TARGETS],
                                                               "tsan": [t + "_tsan" for t in TARGETS]}),
                                                inputs={"san": None}),
    "modes-dir-missing": modes_case(inputs={"tsan": "nowhere"}),
    "modes-dir-empty": modes_case(others={"san": {}}),
    "modes-dir-stray": modes_case(others={"san": dict(directory((CORE, CORE_CALLS), (APP, APP_CALLS)), README=b"x")}),
    "modes-dir-subdirectory": modes_case(others={"san": dict(directory((CORE, CORE_CALLS), (APP, APP_CALLS)), **{"x.json/y": b""})}),
    "modes-no-partner": modes_case(others={"msan": directory((CORE, CORE_CALLS), (APP, None))}),
    "modes-extra-partner": modes_case(others={"msan": dict(directory((CORE, CORE_CALLS), (APP, APP_CALLS)),
                                                           **{"009.calls.json": b"{}"})}),
    "modes-second-facts": modes_case(others={"san": directory((CORE, CORE_CALLS), (CORE, CORE_CALLS))}),
    "modes-bad-facts": modes_case(others={"san": directory((b"{", CORE_CALLS), (APP, APP_CALLS))}),
    "modes-facts-shape": modes_case(others={"san": directory((dict(CORE, schema=2), CORE_CALLS), (APP, APP_CALLS))}),
    "modes-third-party": modes_case(release=directory((CORE, CORE_CALLS), (APP, APP_CALLS), (THIRD, b"not json")),
                                    others={m: directory((CORE, CORE_CALLS), (APP, APP_CALLS), (THIRD, b"[]")) for m in MODES}),
    "modes-third-party-one-side": modes_case(release=directory((CORE, CORE_CALLS), (APP, APP_CALLS), (THIRD, b"{}"))),
    "modes-targets-one-side": modes_case(others={"tsan": directory((CORE, CORE_CALLS))}),
    "modes-targets-both-sides": modes_case(others={"san": directory((CORE, CORE_CALLS), (fact("//x:x", units=[unit("x.o")]),
                                                                                         calls("//x:x", [("x.o", [])])))}),
    "modes-units-one-side": modes_case(others={"san": directory((fact(units=[unit("core.c.o"), unit("extra.o"), unit("b.o")]),
                                                                 calls("//core:core", [("core.c.o", [call("core_add")]),
                                                                                       ("b.o", []), ("extra.o", [])])),
                                                                (APP, APP_CALLS))}),
    "modes-calls-invalid": modes_case(others={"san": directory((CORE, b"{"), (APP, APP_CALLS))}),
    "modes-calls-not-utf8": modes_case(others={"san": directory((CORE, b'{"label": "\xff"}'), (APP, APP_CALLS))}),
    "modes-calls-deep": modes_case(others={"san": directory((CORE, b"[" * 100000), (APP, APP_CALLS))}),
    "modes-calls-keys": modes_case(others={"san": directory((CORE, dict(CORE_CALLS, x=1)), (APP, APP_CALLS))}),
    "modes-calls-list": modes_case(others={"san": directory((CORE, b"[]"), (APP, APP_CALLS))}),
    "modes-calls-schema-bool": modes_case(others={"san": directory((CORE, dict(CORE_CALLS, schema=True)), (APP, APP_CALLS))}),
    "modes-calls-schema-float": modes_case(others={"san": directory((CORE, dict(CORE_CALLS, schema=1.0)), (APP, APP_CALLS))}),
    "modes-calls-label": modes_case(others={"san": directory((CORE, dict(CORE_CALLS, label="//app:app")), (APP, APP_CALLS))}),
    "modes-calls-label-number": modes_case(others={"san": directory((CORE, dict(CORE_CALLS, label=[1, None])), (APP, APP_CALLS))}),
    "modes-calls-units-dict": modes_case(others={"san": directory((CORE, dict(CORE_CALLS, units={})), (APP, APP_CALLS))}),
    "modes-calls-unit-keys": modes_case(others={"san": directory((CORE, dict(CORE_CALLS, units=[{"name": "core.c.o"}])), (APP, APP_CALLS))}),
    "modes-calls-unit-duplicate": modes_case(others={"san": directory((CORE, calls("//core:core", [("core.c.o", []), ("core.c.o", [])])),
                                                                      (APP, APP_CALLS))}),
    "modes-release-number-blocked-unhashable": modes_case(plan(release=3, existing={m: [] for m in MODES}, blocked=[[1]])),
    "modes-calls-duplicate-after-bad-call": modes_case(others={"san": directory((CORE, calls("//core:core", [
        ("core.c.o", []), ("b.o", [call("a", line=-1)]), ("core.c.o", [])])), (APP, APP_CALLS))}),
    "modes-calls-duplicate-before-bad-call": modes_case(others={"san": directory((CORE, calls("//core:core", [
        ("b.o", []), ("core.c.o", []), ("b.o", []), ("c.o", [call("a", line=-1)])])), (APP, APP_CALLS))}),
    "modes-calls-duplicate-after-bad-unit": modes_case(others={"san": directory((CORE, dict(CORE_CALLS, units=[
        {"name": "core.c.o", "calls": []}, {"name": 1, "calls": []}, {"name": "core.c.o", "calls": []}])), (APP, APP_CALLS))}),
    "modes-calls-unit-name": modes_case(others={"san": directory((CORE, dict(CORE_CALLS, units=[{"name": 1, "calls": []}])), (APP, APP_CALLS))}),
    "modes-calls-call-line": modes_case(others={"san": directory((CORE, calls("//core:core", [("core.c.o", [call("a", line=-1)])])),
                                                                 (APP, APP_CALLS))}),
    "modes-calls-call-line-bool": modes_case(others={"san": directory((CORE, calls("//core:core", [("core.c.o", [call("a", line=True)])])),
                                                                      (APP, APP_CALLS))}),
    "modes-calls-call-keys": modes_case(others={"san": directory((CORE, calls("//core:core", [("core.c.o", [{"name": "a"}])])),
                                                                 (APP, APP_CALLS))}),
    "modes-calls-call-big-line": modes_case(others={"san": directory((CORE, calls("//core:core", [("core.c.o", [call("core_add", line=10 ** 25)])])),
                                                                     (APP, APP_CALLS))}),
    "modes-calls-no-entry": modes_case(others={"san": directory((CORE, calls("//core:core", [("other.o", [])])), (APP, APP_CALLS))}),
    "modes-calls-extra-units": modes_case(others={"san": directory((CORE, calls("//core:core", [("core.c.o", []), ("z.o", []), ("a.o", [])])),
                                                                   (APP, APP_CALLS))}),
}
