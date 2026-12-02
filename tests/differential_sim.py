"""Edge cases of the `sim` gate (tests/differential.py).

`sim_case` builds a case: the task contract, the plan of grade_sim, the policy, the facts of a module (`//p:core`) and
its `c_sim` target (`//p:sim`), the results directory of its runs (`run`: twelve seeds derived from the salt and the
world, as the runner does) and optionally the spec, the salt, the regressions file and the applicability table. Each
case below varies one thing.
"""

import hashlib
import json

from differential_facts import fact, unit
from differential_fuzz import AUTHOR, TASK, depth_cases, row, table

CORE = fact("//p:core", units=[unit("core.c.o", defined=["core_go"])])
SIM = fact("//p:sim", "c_sim", ["//p:core"], [unit("sim.c.o", defined=["world_init"], undefined=["core_go"])])
OTHER = fact("//q:lib", units=[unit("lib.c.o", defined=["lib_go"])])
SIM2 = fact("//q:sim", "c_sim", ["//q:lib"], [unit("sim.c.o", defined=["world_init"], undefined=["lib_go"])])
SMALL = "[sim.seeds]\nmerge = 12\nnightly = 12\n"
NO_SOAK = "[sim.soak_days]\nmerge = 0\nnightly = 0\n"
HEAD = '[sim]\nrequired = true\ntarget = "//p:sim"\n'
POLICY = HEAD + SMALL + NO_SOAK
SOAKED = HEAD + SMALL + "[sim.soak_days]\nnightly = 30\n"
MODULE = '[module."//p:core"]\nprofile = ["wiring"]\n'
PROFILED = '[sim]\nprofiles = ["wiring"]\n' + SMALL + NO_SOAK
PLAN = {"query": "ok", "targets": ["root//p:sim"], "failed": [], "tier": "nightly"}
INPUTS = {"task": "TASK.toml", "plan": "plan.json", "policy": "policy.toml", "facts": "facts", "results": "results",
          "spec": None, "regressions": None, "salt": None, "applicability": None}
WORLD = hashlib.sha256(b"world").hexdigest()
EMPTY = hashlib.sha256(b"").hexdigest()
SALT = "0a0b"
SALT_ID = hashlib.sha256(bytes.fromhex(SALT)).hexdigest()
SEEDS = 12
SOAK_INDEX = 1 << 32
ABSENT = object()


def seed_of(index, salt=b"", world=WORLD):
    return hashlib.sha256(b"rigor-sim-v1" + salt + bytes.fromhex(world) + index.to_bytes(8, "little")).hexdigest()[:16]


def hash_line(index, salt=b"", seed=None, trace=None, state="00000000000000aa"):
    return "%d %s %s %s" % (index, seed or seed_of(index, salt), trace or "%016x" % (index + 1), state)


def hashes(indexes=range(SEEDS), salt=b""):
    return "".join(hash_line(index, salt) + "\n" for index in indexes).encode()


def without(document, *keys):
    return {key: value for key, value in document.items() if key not in keys}


def stats(**extra):
    document = {"count": SEEDS, "distinct_hashes": SEEDS, "failures": [], "run_ms": 1000, "salt_sha256": EMPTY,
                "schema": "sim-stats/1", "seeds_run": SEEDS, "shards": 2, "world_sha256": WORLD}
    document.update(extra)
    return {key: value for key, value in document.items() if value is not ABSENT}


def soak(**extra):
    document = {"checked": {"I11": 1, "I12": 2, "I13": 3}, "days": 400, "failures": [], "salt_sha256": EMPTY,
                "schema": "sim-soak/1", "seed": seed_of(SOAK_INDEX), "state_hash": "1" * 16, "trace_hash": "2" * 16,
                "uploads": 9, "world_sha256": WORLD}
    document.update(extra)
    return {key: value for key, value in document.items() if value is not ABSENT}


def raw(value):
    return value if value is None or isinstance(value, bytes) else json.dumps(value).encode()


def run(document=None, ident="t0", verdict=b"pass\n", report=b"fine\n", **files):
    """{name: bytes} of one target's files; `san`, `release`, `trace` and `soaked` replace or add the named ones."""
    san = files.get("san", hashes())
    found = {".stats.json": raw(stats() if document is None else document), ".verdict": verdict, ".report": report,
             ".hashes": san, ".release.hashes": files.get("release", hashes()), ".failure.trace": files.get("trace"),
             ".soak.json": raw(files.get("soaked"))}
    return {ident + name: data for name, data in found.items() if data is not None}


def failed(rows, verdict=b"fail sim-crash\n", san=None, **extra):
    """A run whose seeds of ROWS failed: the hashes file lacks them."""
    gone = {item.get("index") for item in rows if isinstance(item, dict) and isinstance(item.get("index"), int)}
    kept = [index for index in range(SEEDS) if index not in gone]
    return run(stats(**dict({"failures": rows, "distinct_hashes": len(kept)}, **extra)), verdict=verdict, san=hashes(kept) if san is None else san)


def failure(index=3, rule="sim-crash", **extra):
    document = dict({"index": index, "rule": rule, "seed": seed_of(index) if isinstance(index, int) and 0 <= index < 1 << 64 else "0" * 16},
                    **extra)
    return {key: value for key, value in document.items() if value is not ABSENT}


def sim_case(results=None, policy=POLICY, plan=PLAN, documents=(CORE, SIM), index=None, task=TASK, inputs=None, files=None, **extra):
    """A `sim` case; `spec`, `salt`, `regressions` and `applicability` add those inputs, `links` symbolic links."""
    found = {"TASK.toml": raw(task.encode() if isinstance(task, str) else task), "plan.json": raw(plan),
             "policy.toml": policy.encode() if isinstance(policy, str) else policy}
    for number, document in enumerate(documents):
        found["facts/%03d.json" % number] = raw(document)
    found["results/index.json"] = raw({"//p:sim": "t0"} if index is None else index)
    for name, data in (run() if results is None else results).items():
        found["results/" + name] = data
    roles = dict(INPUTS)
    for role, name in (("spec", "sim.toml"), ("salt", "salt"), ("regressions", "regressions.json"), ("applicability", "applicability.json")):
        value = extra.get(role)
        if value is not None:
            found[name] = value.encode() if isinstance(value, str) else raw(value)
            roles[role] = name
    found.update(files or {})
    case = {"gate": "sim", "files": {name: data for name, data in found.items() if data is not None},
            "inputs": dict(roles, **(inputs or {})), "dirs": ["results"]}
    if "links" in extra:
        case["links"] = extra["links"]
    return case


def plan_with(**extra):
    return dict(PLAN, **extra)


def spec_case(spec, **extra):
    return sim_case(run(stats(**extra)), spec=spec)


def soak_case(document, policy=SOAKED, spec=None, **extra):
    return sim_case(run(stats(**extra), soaked=document), policy=policy, spec=spec)


def hashes_case(san):
    return sim_case(run(san=san if isinstance(san, bytes) else san.encode()))


def release_case(release):
    return sim_case(run(release=release))


def row_case(**extra):
    return sim_case(failed([failure(**extra)]))


def two_targets(**extra):
    found = run()
    found.update(run(ident="t1"))
    return sim_case(found, documents=(CORE, SIM, OTHER, SIM2), index={"//q:sim": "t0", "//p:sim": "t1"}, **extra)


CASES = {
    "sim-pass": sim_case(),
    "sim-pass-merge": sim_case(plan=plan_with(tier="merge")),
    "sim-test-author": sim_case(task=AUTHOR),
    "sim-test-author-no-plan": sim_case(task=AUTHOR, inputs={"plan": None, "policy": None}),
    "sim-task-missing": sim_case(task=None),
    "sim-task-toml-error": sim_case(task=b'id = "t"\nallowed = [\n'),
    "sim-query-failed": sim_case(plan=plan_with(query="failed"), inputs={"policy": None, "facts": None, "results": None}),
    "sim-query-number": sim_case(plan=plan_with(query=1)),
    "sim-plan-list": sim_case(plan=[1, 2]),
    "sim-plan-string": sim_case(plan="ok"),
    "sim-plan-no-query": sim_case(plan={"targets": []}),
    "sim-plan-invalid-json": sim_case(plan=b'{"query": "ok",'),
    "sim-plan-null": sim_case(inputs={"plan": None}),
    "sim-plan-no-targets-key": sim_case(plan=without(PLAN, "targets")),
    "sim-plan-no-tier": sim_case(plan=without(PLAN, "tier")),
    "sim-plan-no-failed": sim_case(plan=without(PLAN, "failed")),
    "sim-tier-unknown": sim_case(plan=plan_with(tier="daily's")),
    "sim-tier-number": sim_case(plan=plan_with(tier=1.5)),
    "sim-tier-null": sim_case(plan=plan_with(tier=None)),
    "sim-tier-list": sim_case(plan=plan_with(tier=["merge"])),
    "sim-tier-dict": sim_case(plan=plan_with(tier={})),
    "sim-tier-after-unexercised": sim_case(run(stats(unexercised=1)), plan=plan_with(tier="daily")),
    "sim-tier-after-labels": sim_case(plan=plan_with(tier="daily"), documents=(CORE,)),
    "sim-no-targets": sim_case(plan=plan_with(targets=[]), policy="", inputs={"facts": None, "results": None}),
    "sim-no-targets-no-required": sim_case(plan=plan_with(targets={}), policy="[sim]\n"),
    "sim-no-targets-no-tier": sim_case(plan={"query": "ok", "targets": 0}, policy="[sim]\nrequired = false\n"),
    "sim-no-targets-required": sim_case(plan=plan_with(targets=[]), documents=(CORE,), index={}, results={}),
    "sim-no-targets-policy-null": sim_case(plan=plan_with(targets=[]), inputs={"policy": None}),
    "sim-policy-null": sim_case(inputs={"policy": None}),
    "sim-facts-null": sim_case(inputs={"facts": None}),
    "sim-results-null": sim_case(inputs={"results": None}),
    "sim-results-null-no-tier": sim_case(plan={"query": "ok", "targets": [1]}, inputs={"results": None}),
    "sim-policy-missing": sim_case(policy=None),
    "sim-policy-toml-error": sim_case(policy="[sim\n"),
    "sim-policy-bad-utf8": sim_case(policy=b'x = "\xff"\n'),
    "sim-policy-none": sim_case(policy=""),
    "sim-policy-defaults": sim_case(policy="[sim]\n"),
    "sim-policy-defaults-merge": sim_case(policy="[sim]\n", plan=plan_with(tier="merge")),
    "sim-policy-sim-list": sim_case(policy="sim = [1]\n"),
    "sim-policy-sim-extra": sim_case(policy="[sim]\nseed = 1\n"),
    "sim-policy-required-number": sim_case(policy="[sim]\nrequired = 1\n"),
    "sim-policy-target-empty": sim_case(policy='[sim]\ntarget = ""\n' + SMALL + NO_SOAK),
    "sim-policy-target-number": sim_case(policy="[sim]\ntarget = 1\n"),
    "sim-policy-target-odd": sim_case(policy='[sim]\ntarget = "p:sim"\n'),
    "sim-policy-profiles-string": sim_case(policy='[sim]\nprofiles = "ui"\n'),
    "sim-policy-profiles-number": sim_case(policy='[sim]\nprofiles = ["ui", 1]\n'),
    "sim-policy-profiles-odd": sim_case(policy='[sim]\nprofiles = ["-ui"]\n'),
    "sim-policy-profiles-repeated": sim_case(policy='[sim]\nprofiles = ["ui", "ui"]\n'),
    "sim-policy-seeds-number": sim_case(policy="[sim]\nseeds = 1\n"),
    "sim-policy-seeds-extra": sim_case(policy="[sim.seeds]\ndaily = 1\n"),
    "sim-policy-seeds-zero": sim_case(policy="[sim.seeds]\nmerge = 1\nnightly = 0\n"),
    "sim-policy-seeds-order": sim_case(policy="[sim.seeds]\nnightly = 0\nmerge = 0\n"),
    "sim-policy-seeds-most": sim_case(policy="[sim]\nsoak_days = {nightly = 0}\n[sim.seeds]\nnightly = 1099511627776\n"),
    "sim-policy-seeds-over": sim_case(policy="[sim.seeds]\nnightly = 1099511627777\n"),
    "sim-policy-seeds-float": sim_case(policy="[sim.seeds]\nnightly = 5.0\n"),
    "sim-policy-seeds-bool": sim_case(policy="[sim.seeds]\nnightly = true\n"),
    "sim-policy-seeds-huge": sim_case(policy="[sim.seeds]\nnightly = " + "9" * 30 + "\n"),
    "sim-policy-soak-days-negative": sim_case(policy="[sim.soak_days]\nnightly = -1\n"),
    "sim-policy-soak-days-string": sim_case(policy='soak_days = 1\n[sim]\nsoak_days = "x"\n'),
    "sim-policy-soak-number": sim_case(policy="soak = 1\n"),
    "sim-policy-soak-extra": sim_case(policy="[soak]\nx = 1\n"),
    "sim-policy-capacity-list": sim_case(policy="[soak]\ncapacity = []\n"),
    "sim-policy-capacity-empty": sim_case(policy="[soak.capacity]\n"),
    "sim-policy-capacity-without-sim": sim_case(policy='[soak.capacity.pool]\nevent = "x"\nbound = 1\nrate_per_day = 1\n'),
    "sim-policy-capacity-odd-name": sim_case(policy='[soak.capacity."a b"]\nevent = "x"\n[soak.capacity.zz]\n'),
    "sim-policy-capacity-sorted": sim_case(policy='[soak.capacity.zz]\n[soak.capacity.aa]\nq = 1\n'),
    "sim-policy-capacity-row-number": sim_case(policy="[soak.capacity]\npool = 1\n"),
    "sim-policy-capacity-missing": sim_case(policy='[soak.capacity.pool]\nevent = "x"\nbound = 1\n'),
    "sim-policy-capacity-event-empty": sim_case(policy='[soak.capacity.pool]\nevent = ""\nbound = 1\nrate_per_day = 1\n'),
    "sim-policy-capacity-event-number": sim_case(policy='[soak.capacity.pool]\nevent = 1\nbound = 1\nrate_per_day = 1\n'),
    "sim-policy-capacity-bound-zero": sim_case(policy='[soak.capacity.pool]\nevent = "x"\nbound = 0\nrate_per_day = 0\n'),
    "sim-policy-capacity-rate-zero": sim_case(policy='[soak.capacity.pool]\nevent = "x"\nbound = 1\nrate_per_day = 0\n'),
    "sim-policy-capacity-nul-name": sim_case(policy='[soak.capacity."a\\u0000b"]\n'),
    "sim-policy-capacity-longer": soak_case(soak(days=182), SOAKED + '[soak.capacity.pool]\nevent = "x"\nbound = 131070\nrate_per_day = 1440\n'),
    "sim-policy-capacity-exact": soak_case(soak(days=183), SOAKED + '[soak.capacity.pool]\nevent = "x"\nbound = 131070\nrate_per_day = 1440\n'),
    "sim-policy-capacity-shorter": soak_case(soak(days=29), SOAKED + '[soak.capacity.pool]\nevent = "x"\nbound = 3\nrate_per_day = 2\n'),
    "sim-policy-capacity-most": soak_case(soak(), SOAKED + '[soak.capacity.b]\nevent = "x"\nbound = 1099511627776\nrate_per_day = 3\n'
                                          '[soak.capacity.a]\nevent = "x"\nbound = 1\nrate_per_day = 1099511627776\n'),
    "sim-policy-capacity-no-days": sim_case(policy=POLICY + '[soak.capacity.pool]\nevent = "x"\nbound = 9\nrate_per_day = 1\n'),
    "sim-profiles-reached": sim_case(policy=PROFILED + MODULE),
    "sim-profiles-string": sim_case(policy=PROFILED + '[module."//p:core"]\nprofile = "wiring"\n'),
    "sim-profiles-unreached": sim_case(policy=PROFILED + '[module."//q:lib"]\nprofile = "wiring"\n', documents=(CORE, SIM, OTHER)),
    "sim-profiles-no-facts": sim_case(policy=PROFILED + '[module."//q:lib"]\nprofile = "wiring"\n'),
    "sim-profiles-odd-label": sim_case(policy=PROFILED + '[module."q\'lib"]\nprofile = "wiring"\n'),
    "sim-profiles-odd-label-other": sim_case(policy=PROFILED + '[module."q lib"]\nprofile = "ui"\n'),
    "sim-profiles-number": sim_case(policy=PROFILED + '[module."//q:lib"]\nprofile = 1\n[module."//a:lib"]\nprofile = ["x", 1]\n'),
    "sim-profiles-repeated": sim_case(policy=PROFILED + '[module."//q:lib"]\nprofile = ["x", "x"]\n'),
    "sim-profiles-empty-list": sim_case(policy=PROFILED + '[module."//q:lib"]\nprofile = []\n'),
    "sim-profiles-module-list": sim_case(policy="module = [1]\n" + PROFILED),
    "sim-profiles-module-number": sim_case(policy=PROFILED + "[module]\nx = 1\n"),
    "sim-no-profiles-module-number": sim_case(policy=POLICY + "[module]\nx = 1\n"),
    "sim-profiles-table": sim_case(policy=PROFILED.replace("wiring", "parser"), documents=(CORE, SIM, OTHER),
                                   applicability=table({"//q:lib": row(), "//p:core": row(profiles=("pure",), facts=())})),
    "sim-profiles-table-and-policy": sim_case(policy=PROFILED.replace('["wiring"]', '["parser", "wiring"]') + MODULE, documents=(CORE, SIM, OTHER),
                                              applicability=table({"//q:lib": row(), "//p:core": row()})),
    "sim-profiles-table-no-facts": sim_case(policy=PROFILED.replace("wiring", "parser"), applicability=table({"//q:lib": row()})),
    "sim-table-bad-without-profiles": sim_case(applicability={"schema": 1}),
    "sim-table-missing": sim_case(inputs={"applicability": "nowhere.json"}),
    "sim-unexercised": sim_case(run(stats(unexercised=["//p:core", "//q:lib", "//p:core"])), policy=PROFILED + MODULE),
    "sim-unexercised-not-listed": sim_case(run(stats(unexercised=["//p:core"]))),
    "sim-unexercised-odd": sim_case(run(stats(unexercised=["p"]))),
    "sim-unexercised-null": sim_case(run(stats(unexercised=None))),
    "sim-unexercised-number": sim_case(run(stats(unexercised=["//p:core", 1]))),
    "sim-unexercised-target-missing": sim_case(run(stats(unexercised=1)), policy=POLICY.replace("//p:sim", "//p:gone")),
    "sim-closure-chain": sim_case(policy=PROFILED + '[module."//q:lib"]\nprofile = "wiring"\n',
                                  documents=(fact("//p:core", deps=["//q:lib", "//x:none"]), SIM, fact("//q:lib", deps=["//p:core"]))),
    "sim-missing-target": sim_case(policy=POLICY.replace("//p:sim", "//p:gone")),
    "sim-missing-target-none": sim_case(documents=(CORE,), index={}, results={}),
    "sim-missing-target-no-name": sim_case(policy="[sim]\nrequired = true\n", documents=(CORE,), index={}, results={}),
    "sim-no-target-not-required": sim_case(policy=POLICY.replace("true", "false"), documents=(CORE,), index={}, results={}),
    "sim-target-is-library": sim_case(policy=POLICY.replace("//p:sim", "//p:core")),
    "sim-not-run": sim_case(index={}, results={}),
    "sim-not-run-failed": sim_case(index={}, results={}, plan=plan_with(failed=["root//p:sim"])),
    "sim-not-run-failed-other": sim_case(index={}, results={}, plan=plan_with(failed=["//q:sim", "root//q:sim"])),
    "sim-failed-string": sim_case(plan=plan_with(failed="ab")),
    "sim-failed-dict": sim_case(plan=plan_with(failed={"root//x:y": 1})),
    "sim-failed-null": sim_case(plan=plan_with(failed=None)),
    "sim-failed-number-item": sim_case(plan=plan_with(failed=["a", 1])),
    "sim-results-for-library": sim_case(index={"//p:core": "t0"}),
    "sim-results-for-unknown": sim_case(index={"//zz:sim": "t0"}, regressions={"//p:core": []}),
    "sim-two-targets": two_targets(),
    "sim-two-targets-soak": two_targets(policy=SOAKED),
    "sim-two-targets-soak-all": two_targets(policy='[sim]\n' + SMALL),
    "sim-facts-missing": sim_case(inputs={"facts": "nowhere"}),
    "sim-results-missing": sim_case(inputs={"results": "nowhere"}),
    "sim-results-file": sim_case(inputs={"results": "plan.json"}),
    "sim-index-missing": sim_case(files={"results/index.json": None}),
    "sim-index-null": sim_case(index=b"null"),
    "sim-index-list": sim_case(index=[]),
    "sim-index-string": sim_case(index="x"),
    "sim-index-invalid-json": sim_case(index=b"{"),
    "sim-index-bad-utf8": sim_case(index=b'{"\xff": 1}'),
    "sim-index-duplicate-key": sim_case(index=b'{"//p:sim": "t0", "//p:sim": "t0"}'),
    "sim-index-nan": sim_case(index=b'{"//p:sim": NaN}'),
    "sim-index-unhashable": sim_case(index={"//p:sim": ["t0"]}),
    "sim-index-unhashable-dict": sim_case(index={"//p:sim": 1, "x": {}}),
    "sim-index-number": sim_case(index={"//p:sim": 1}),
    "sim-index-repeated-ids": sim_case(index={"//p:sim": "t0", "//q:sim": "t0"}),
    "sim-index-odd-id": sim_case(index={"//p:sim": "../t0"}),
    "sim-index-odd-label": sim_case(index={"p:sim": "t0"}),
    "sim-results-stray-file": sim_case(files={"results/zz": b""}),
    "sim-results-subdirectory": sim_case(files={"results/t0.soak.json/x": b""}),
    "sim-results-link": sim_case(links={"results/t0.soak.json": "t0.stats.json"}),
    "sim-results-missing-hashes": sim_case({name: data for name, data in run().items() if name != "t0.hashes"}),
    "sim-results-missing-order": sim_case({}, index={"//q:sim": "t1", "//p:sim": "t0"}),
    "sim-results-shared-suffix": sim_case(dict(run(), **run(ident="t0.release", release=None)), index={"//p:sim": "t0", "//q:sim": "t0.release"}),
    "sim-stats-missing-key": sim_case(run(stats(shards=ABSENT))),
    "sim-stats-extra-key": sim_case(run(stats(extra=1))),
    "sim-stats-list": sim_case(run([1])),
    "sim-stats-invalid-json": sim_case(run(b"{,}")),
    "sim-stats-bad-utf8": sim_case(run(b'{"a": "\xff"}')),
    "sim-stats-deep": sim_case(run(b"[" * 100000)),
    "sim-stats-schema": sim_case(run(stats(schema="sim-stats/2"))),
    "sim-stats-schema-list": sim_case(run(stats(schema=["sim-stats/1"]))),
    "sim-stats-part-of-world": sim_case(run(stats(run_ms=ABSENT))),
    "sim-stats-part-of-world-first": sim_case(run(stats(run_ms=ABSENT, count=-1))),
    "sim-stats-count-negative": sim_case(run(stats(count=-1))),
    "sim-stats-count-bool": sim_case(run(stats(count=True))),
    "sim-stats-distinct-float": sim_case(run(stats(distinct_hashes=12.0))),
    "sim-stats-seeds-run-string": sim_case(run(stats(seeds_run="12"))),
    "sim-stats-shards-null": sim_case(run(stats(shards=None))),
    "sim-stats-run-ms-negative": sim_case(run(stats(run_ms=-(10 ** 30)))),
    "sim-stats-run-ms-huge": sim_case(run(stats(run_ms=10 ** 30, shards=10 ** 40))),
    "sim-stats-world-upper": sim_case(run(stats(world_sha256=WORLD.upper()))),
    "sim-stats-salt-number": sim_case(run(stats(salt_sha256=1))),
    "sim-stats-failures-dict": sim_case(run(stats(failures={}))),
    "sim-stats-failures-null": sim_case(run(stats(failures=None))),
    "sim-row-number": sim_case(run(stats(failures=[1]))),
    "sim-row-missing-seed": row_case(seed=ABSENT),
    "sim-row-extra-key": row_case(extra=1),
    "sim-row-extra-target": row_case(target="x"),
    "sim-row-rule-unknown": row_case(rule="sim-vacuous", detail={"a'b": [1.5, None, "é\x00"]}),
    "sim-row-rule-number": row_case(rule=1),
    "sim-row-rule-list": row_case(rule=["sim-crash"]),
    "sim-row-rule-dict": row_case(rule={}),
    "sim-row-seed-short": row_case(seed="abc"),
    "sim-row-seed-null": row_case(seed=None),
    "sim-row-seed-integer": row_case(seed=1234567890123456),
    "sim-row-seed-integer-negative": row_case(seed=-123456789012345),
    "sim-row-seed-float": row_case(seed=1234567890123456.0),
    "sim-row-seed-list": row_case(seed=["0" * 16]),
    "sim-row-seed-wrong": row_case(seed="0" * 16),
    "sim-row-index-negative": row_case(index=-1),
    "sim-row-index-string": row_case(index="3"),
    "sim-row-index-float": row_case(index=3.0),
    "sim-row-index-huge": row_case(index=2 ** 70),
    "sim-row-index-bool": row_case(index=True),
    "sim-row-every-key": row_case(detail=[None, {"b": 1, "a": 1.5}], invariant="I1", step=-5, at_ms=1e300, kind="k", digest="\ud800"),
    "sim-row-infinite-detail": sim_case(run(raw(stats(failures=[failure(detail="X")], distinct_hashes=11)).replace(b'"X"', b"1e999"),
                                            verdict=b"fail sim-crash\n", san=hashes([i for i in range(SEEDS) if i != 3]))),
    "sim-failed-two": sim_case(failed([failure(7), failure(2, "sim-timeout")])),
    "sim-failed-every": sim_case(failed([failure(index) for index in range(SEEDS)], distinct_hashes=99)),
    "sim-failed-all-rules": sim_case(failed([failure(index, rule) for index, rule in enumerate(
        ("sim-invariant-violated", "sim-nondeterministic", "sim-model-divergence", "sim-crash", "sim-deadlock", "sim-timeout",
         "sim-init-failed", "sim-world-error"))])),
    "sim-failed-and-finished": sim_case(failed([failure()], san=hashes())),
    "sim-failed-twice": sim_case(failed([failure(), failure()])),
    "sim-failed-distinct-ignored": sim_case(run(stats(failures=[failure()], distinct_hashes=0), verdict=b"fail sim-crash\n",
                                                san=hashes([i for i in range(SEEDS) if i != 3]))),
    "sim-verdict-no-newline": sim_case(run(verdict=b"pass")),
    "sim-verdict-newlines": sim_case(run(verdict=b"pass\n\n\n")),
    "sim-verdict-space": sim_case(run(verdict=b"pass \n")),
    "sim-verdict-empty": sim_case(run(verdict=b"")),
    "sim-verdict-bad-utf8": sim_case(run(verdict=b"pass\xc3")),
    "sim-verdict-odd-rule": sim_case(run(verdict=b"fail sim-Crash\n")),
    "sim-verdict-pass-with-failures": sim_case(failed([failure()], verdict=b"pass\n")),
    "sim-verdict-rule-not-shown": sim_case(run(verdict=b"fail sim-crash\n")),
    "sim-verdict-rule-not-shown-other": sim_case(failed([failure()], verdict=b"fail sim-timeout\n")),
    "sim-verdict-dashes": sim_case(run(verdict=b"fail sim---\n")),
    "sim-verdict-vacuous": sim_case(run(verdict=b"fail sim-vacuous\n")),
    "sim-verdict-no-seeds": sim_case(run(verdict=b"fail sim-no-seeds\n")),
    "sim-verdict-world-error": sim_case(run(verdict=b"fail sim-world-error\n")),
    "sim-report-bad-utf8": sim_case(run(report=b"abc\xff\n")),
    "sim-trace-limit": sim_case(run(trace=b"x" * 65536)),
    "sim-trace-over": sim_case(run(trace=b"\xff" * 65537)),
    "sim-no-world": sim_case(run(stats(run_ms=ABSENT, salt_sha256=ABSENT, world_sha256=ABSENT), san=b"", release=b"")),
    "sim-no-world-failures": sim_case(run(stats(run_ms=ABSENT, salt_sha256=ABSENT, world_sha256=ABSENT, soak=1, invariants=1, failures=[
        failure(3, seed=1234567890123456), failure(3, rule="sim-timeout", invariant=[1]), failure(2 ** 70)]),
        verdict=b"fail sim-timeout\n", san=b"", release=b"")),
    "sim-other-salt": sim_case(run(stats(salt_sha256=SALT_ID))),
    "sim-salt": sim_case(run(stats(salt_sha256=SALT_ID), san=hashes(salt=b"\x0a\x0b"), release=hashes(salt=b"\x0a\x0b")), salt=SALT + "\n"),
    "sim-salt-not-used": sim_case(salt=SALT),
    "sim-salt-empty": sim_case(salt=""),
    "sim-salt-newline": sim_case(salt="\n"),
    "sim-salt-two-newlines": sim_case(salt="\n\n"),
    "sim-salt-odd-length": sim_case(salt="0a0"),
    "sim-salt-upper": sim_case(salt="0A"),
    "sim-salt-longest": sim_case(run(stats(salt_sha256=hashlib.sha256(b"\xab" * 64).hexdigest()), san=hashes(salt=b"\xab" * 64),
                                     release=hashes(salt=b"\xab" * 64)), salt="ab" * 64 + "\n"),
    "sim-salt-too-long": sim_case(salt="ab" * 65),
    "sim-salt-not-ascii": sim_case(salt=b"0a\n\xc3\xa9"),
    "sim-salt-missing": sim_case(inputs={"salt": "nowhere"}),
    "sim-seeds-short": sim_case(policy=POLICY.replace("nightly = 12", "nightly = 13")),
    "sim-seeds-count-differs": sim_case(run(stats(count=13))),
    "sim-seeds-count-huge": sim_case(run(stats(count=10 ** 30))),
    "sim-seeds-run-less": sim_case(run(stats(seeds_run=11))),
    "sim-seeds-run-more": sim_case(run(stats(seeds_run=13))),
    "sim-seeds-run-zero": sim_case(run(stats(seeds_run=0))),
    "sim-seeds-none": sim_case(run(stats(seeds_run=0, count=0, distinct_hashes=0), san=b"", release=b"")),
    "sim-seeds-gap": hashes_case(hashes([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12])),
    "sim-seeds-huge-index": hashes_case(hashes(range(11)) + (hash_line(0).replace("0 ", "9" * 40 + " ", 1) + "\n").encode()),
    "sim-seeds-reversed": hashes_case(hashes(reversed(range(SEEDS)))),
    "sim-seeds-wrong-seed": hashes_case(hashes(range(10)) + (hash_line(11, seed="1" * 16) + "\n" + hash_line(10, seed="1" * 16) + "\n").encode()),
    "sim-seeds-vacuous": hashes_case(hashes(range(10)) + (hash_line(10, trace="1" * 16) + "\n" + hash_line(11, trace="1" * 16) + "\n").encode()),
    "sim-seeds-vacuous-counted": sim_case(run(stats(distinct_hashes=11), san=hashes(range(10)) + (
        hash_line(10, trace="1" * 16) + "\n" + hash_line(11, trace="1" * 16) + "\n").encode())),
    "sim-seeds-vacuous-failed": sim_case(failed([failure(5)], san=b"".join(
        (hash_line(index, trace="1" * 16) + "\n").encode() for index in range(SEEDS) if index != 5))),
    "sim-seeds-distinct-huge": sim_case(run(stats(distinct_hashes=10 ** 25))),
    "sim-hashes-empty": hashes_case(b""),
    "sim-hashes-bad-utf8": hashes_case(hashes()[:100] + b"\xff\n"),
    "sim-hashes-no-newline": hashes_case(hashes()[:-1]),
    "sim-hashes-blank-line": hashes_case(b"\n" + hashes()),
    "sim-hashes-three-parts": hashes_case("0 %s %s\n" % ("1" * 16, "2" * 16)),
    "sim-hashes-five-parts": hashes_case("0 %s %s %s \n" % ("1" * 16, "2" * 16, "3" * 16)),
    "sim-hashes-negative": hashes_case(b"-" + hashes()),
    "sim-hashes-upper": hashes_case(hashes().replace(b"aa\n", b"AA\n", 1)),
    "sim-hashes-tab": hashes_case(hashes().replace(b" ", b"\t", 1)),
    "sim-hashes-repeated": hashes_case(hashes() + hashes([4])),
    "sim-hashes-repeated-zeros": hashes_case(hashes() + b"00" + hashes([4])),
    "sim-hashes-leading-zeros": hashes_case(b"00" + hashes()),
    "sim-hashes-repeated-before-bad": hashes_case(hashes() + hashes([4]) + b"\xc2\xb2" + hashes([4])),
    "sim-hashes-bad-before-repeated": hashes_case(hashes() + b"\xc2\xb2" + hashes([4]) + hashes([4])),
    "sim-hashes-superscript": hashes_case("²" + hash_line(0) + "\n"),
    "sim-hashes-superscript-long": hashes_case("²" + "1" * 300 + hash_line(0) + "\n"),
    "sim-hashes-superscript-long-after": hashes_case("1" * 5000 + "²" + hash_line(0) + "\n"),
    "sim-hashes-arabic": hashes_case(hashes().replace(b"\n3 ", "\n٣ ".encode()).replace(b"\n11 ", "\n١1 ".encode())),
    "sim-hashes-arabic-repeated": hashes_case(hashes() + "٣".encode() + hashes([3])[1:]),
    "sim-hashes-mathematical-digit": hashes_case(hashes().replace(b"\n7 ", "\n\U0001d7fd ".encode())),
    "sim-hashes-roman-numeral": hashes_case("Ⅷ" + hash_line(0)[1:] + "\n"),
    "sim-hashes-too-many-digits": hashes_case("0" * 4301 + hash_line(0)[1:] + "\n"),
    "sim-hashes-most-digits": hashes_case("0" * 4300 + hash_line(0)[1:] + "\n" + hash_line(0) + "\n"),
    "sim-hashes-too-many-arabic": hashes_case("٣" * 4301 + hash_line(0)[1:] + "\n"),
    "sim-hashes-no-index": hashes_case(hash_line(0)[1:] + "\n"),
    "sim-hashes-quote": hashes_case("it's \"a\" line\\\n"),
    "sim-hashes-carriage-return": hashes_case(hashes().replace(b"\n", b"\r\n")),
    "sim-hashes-old-line-ends": hashes_case(hashes()[:-1].replace(b"\n", b"\r") + b"\n"),
    "sim-hashes-every-line-end": hashes_case(b"".join(hashes([index])[:-1] + end.encode() for index, end in enumerate(
        ("\v", "\f", "\x1c", "\x1d", "\x1e", "\x85", " ", " ", "\r\n", "\n", "\r", "\n")))),
    "sim-hashes-ends-separator": hashes_case(hashes()[:-1] + " ".encode()),
    "sim-hashes-unit-separator": hashes_case(hashes().replace(b"\n", b"\x1f", 1)),
    "sim-hashes-feff": hashes_case(b"\xef\xbb\xbf" + hashes()),
    "sim-release-differs": release_case(hashes().replace(b"aa\n", b"ab\n", 2)),
    "sim-release-missing": release_case(hashes(range(5))),
    "sim-release-empty": release_case(b""),
    "sim-release-bad": release_case(b"x\n"),
    "sim-release-more": release_case(hashes(range(20)).replace(b"\n15 ", b"\n" + b"9" * 50 + b" ")),
    "sim-release-failed-seed": sim_case(dict(failed([failure()]), **{"t0.release.hashes": hashes([0, 1, 2])})),
    "sim-release-trace-differs": release_case((hash_line(0, trace="f" * 16) + "\n").encode() + hashes(range(1, 10))),
    "sim-spec-empty": sim_case(spec=""),
    "sim-spec-missing": sim_case(inputs={"spec": "nowhere.toml"}),
    "sim-spec-toml-error": sim_case(spec="x = \n"),
    "sim-spec-bad-utf8": sim_case(spec=b'x = "\xff"\n'),
    "sim-spec-big-integer": sim_case(spec="x = " + "1" * 4301 + "\n"),
    "sim-spec-extra-key": sim_case(spec="x = 1\n"),
    "sim-spec-table-order": sim_case(spec="constants = 1\nworkload = 1\n"),
    "sim-spec-tables": sim_case(spec="[workload]\nx = 1\n[fault]\n[constants]\ny = 2.5\n"),
    "sim-spec-coverage-number": sim_case(spec="coverage = 1\n"),
    "sim-spec-coverage-extra": sim_case(spec="invariants = 1\n[coverage]\nx = 1\n"),
    "sim-spec-list-number": sim_case(spec="faults = 1\n[coverage]\nmin_checked = 0\n"),
    "sim-spec-list-mixed": sim_case(spec='screens = ["a", 1]\n'),
    "sim-spec-list-odd": sim_case(spec='zero_counters = ["a b"]\n'),
    "sim-spec-list-repeated": sim_case(spec='invariants = ["a", "a"]\nfaults = 1\n'),
    "sim-spec-min-checked-zero": sim_case(spec="[coverage]\nmin_fired = 0\nmin_checked = 0\n"),
    "sim-spec-min-fired-bool": sim_case(spec="[coverage]\nmin_fired = true\n"),
    "sim-invariants-shown": spec_case('invariants = ["I1", "I2"]\n', invariants={"I1": {"checked": 1, "violated": 0}, "I2": {"checked": 5, "violated": 0}}),
    "sim-invariants-missing": spec_case('invariants = ["I2", "I1"]\n'),
    "sim-invariants-short": spec_case('invariants = ["I1"]\n[coverage]\nmin_checked = 5\n', invariants={"I1": {"checked": 4, "violated": 0}}),
    "sim-invariants-null-row": spec_case('invariants = ["I1"]\n', invariants={"I1": None, "I2": None}),
    "sim-invariants-violated": spec_case('invariants = ["I1"]\n', invariants={"I1": {"checked": 9, "violated": 2}, "I2": {"checked": 0, "violated": 10 ** 30}}),
    "sim-invariants-violated-seen": sim_case(failed([failure(rule="sim-invariant-violated", invariant="I1")], verdict=b"fail sim-invariant-violated\n",
                                                   invariants={"I1": {"checked": 9, "violated": 2}, "I2": {"checked": 9, "violated": 1}})),
    "sim-invariants-seen-list": sim_case(failed([failure(invariant=None), failure(4, invariant=["I1"])], invariants=1)),
    "sim-invariants-seen-dict": sim_case(failed([failure(invariant={})])),
    "sim-invariants-seen-number": sim_case(failed([failure(invariant=1.5)], invariants={"1.5": {"checked": 0, "violated": 1}})),
    "sim-invariants-row-number": spec_case("", invariants={"b": {"checked": 0, "violated": 1}, "a\x00": 1}),
    "sim-invariants-row-missing": spec_case("", invariants={"I1": {"checked": 0}}),
    "sim-invariants-row-extra": spec_case("", invariants={"I1": {"checked": 0, "violated": 0, "x": 0}}),
    "sim-invariants-row-negative": spec_case("", invariants={"I1": {"checked": 0, "violated": -1}}),
    "sim-invariants-row-bool": spec_case("", invariants={"I1": {"checked": True, "violated": 0}}),
    "sim-invariants-null": spec_case("", invariants=None),
    "sim-invariants-number": spec_case("", invariants=5),
    "sim-invariants-string": spec_case('invariants = ["I", "J"]\n', invariants="IK"),
    "sim-invariants-list": spec_case('invariants = ["I", "J"]\n', invariants=["I", "K", "I"]),
    "sim-invariants-list-numbers": spec_case("", invariants=[3, 1, 1.0, True, 2.5]),
    "sim-invariants-list-null": spec_case("", invariants=[None, None]),
    "sim-invariants-list-nested": spec_case("", invariants=["I", ["J"]]),
    "sim-invariants-list-dict": spec_case("", invariants=[{}]),
    "sim-faults-shown": spec_case('faults = ["f"]\n', faults={"f": {"fired": 1, "observed": 1}, "g": 5}),
    "sim-faults-missing": spec_case('faults = ["f", "g"]\n', faults={"g": None}),
    "sim-faults-not-fired": spec_case('faults = ["f"]\n[coverage]\nmin_fired = 3\n', faults={"f": {"fired": 2, "observed": 1}}),
    "sim-faults-not-observed": spec_case('faults = ["f"]\n', faults={"f": {"fired": 10 ** 20, "observed": 0}}),
    "sim-faults-order": spec_case('faults = ["z", "a"]\n', faults={"a": 1, "z": []}),
    "sim-faults-list": spec_case('faults = ["f"]\n', faults=["f"]),
    "sim-faults-null-without-spec": spec_case("", faults=None),
    "sim-screens-reached": spec_case('screens = ["home"]\n', screens=["home", "", "home"]),
    "sim-screens-missing": spec_case('screens = ["home", "menu"]\n', screens=["menu"]),
    "sim-screens-absent": spec_case('screens = ["home"]\n'),
    "sim-screens-string": spec_case("", screens="home"),
    "sim-screens-null": spec_case("", screens=None),
    "sim-screens-number": spec_case("", screens=["home", 1]),
    "sim-counters-zero": spec_case('zero_counters = ["a"]\n', counters={"a": 0, "b": 5}),
    "sim-counters-not-zero": spec_case('zero_counters = ["a", "b"]\n', counters={"a": 10 ** 22}),
    "sim-counters-absent": spec_case('zero_counters = ["a"]\n'),
    "sim-counters-negative": spec_case("", counters={"a": -1}),
    "sim-counters-bool": spec_case("", counters={"a": False}),
    "sim-counters-list": spec_case("", counters=[]),
    "sim-stats-first": spec_case("", first={"any": [1]}),
    "sim-soak": soak_case(soak()),
    "sim-soak-no-soak-tier": soak_case(soak(), POLICY),
    "sim-soak-merge-tier": sim_case(run(soaked=soak()), policy=SOAKED, plan=plan_with(tier="merge")),
    "sim-soak-short": soak_case(soak(days=29)),
    "sim-soak-absent": sim_case(policy=SOAKED),
    "sim-soak-days-huge": soak_case(soak(days=10 ** 30)),
    "sim-soak-failures": soak_case(soak(failures=[{"assertion": "pool", "day": 3}, {"assertion": "é", "day": 10 ** 20}])),
    "sim-soak-vacuous": soak_case(soak(checked={"I11": 0, "I12": 0, "I13": 0}), spec='invariants = ["I13", "I11"]\n',
                                  invariants={"I11": {"checked": 1, "violated": 0}, "I13": {"checked": 1, "violated": 0}}),
    "sim-soak-vacuous-capacity": soak_case(soak(checked={"I11": 0, "I12": 0, "I13": 0}),
                                           SOAKED + '[soak.capacity.pool]\nevent = "x"\nbound = 3\nrate_per_day = 2\n'),
    "sim-soak-other-world": soak_case(soak(world_sha256="0" * 64)),
    "sim-soak-other-salt": soak_case(soak(salt_sha256="0" * 64)),
    "sim-soak-other-seed": soak_case(soak(seed="0" * 16)),
    "sim-soak-without-world": sim_case(run(stats(run_ms=ABSENT, salt_sha256=ABSENT, world_sha256=ABSENT), soaked=soak())),
    "sim-soak-other-target": sim_case(run(soaked=soak(days=1)), policy=SOAKED.replace("//p:sim", "//p:gone").replace("true", "false")),
    "sim-soak-missing-key": soak_case(soak(uploads=ABSENT)),
    "sim-soak-extra-key": soak_case(soak(x=1)),
    "sim-soak-list": soak_case([1]),
    "sim-soak-invalid-json": soak_case(b"{"),
    "sim-soak-schema": soak_case(soak(schema="sim-soak/2", days=-1)),
    "sim-soak-days-negative": soak_case(soak(days=-1, uploads=-1)),
    "sim-soak-uploads-float": soak_case(soak(uploads=1.0)),
    "sim-soak-checked-missing": soak_case(soak(checked={"I11": 1, "I12": 1})),
    "sim-soak-checked-list": soak_case(soak(checked=["I11", "I12", "I13"])),
    "sim-soak-checked-negative": soak_case(soak(checked={"I13": -1, "I12": -1, "I11": 1})),
    "sim-soak-hash-short": soak_case(soak(state_hash="1" * 15)),
    "sim-soak-hash-number": soak_case(soak(trace_hash=1)),
    "sim-soak-world-upper": soak_case(soak(world_sha256="A" * 64)),
    "sim-soak-failures-dict": soak_case(soak(failures={})),
    "sim-soak-failure-number": soak_case(soak(failures=[1])),
    "sim-soak-failure-empty": soak_case(soak(failures=[{"assertion": "", "day": 1}])),
    "sim-soak-failure-extra": soak_case(soak(failures=[{"assertion": "a", "day": 1, "x": 1}])),
    "sim-soak-failure-day": soak_case(soak(failures=[{"assertion": "a", "day": -1}])),
    "sim-soak-in-both": soak_case(soak(), soak=None),
    "sim-stats-soak": sim_case(run(stats(soak={"days": 30, "failures": []})), policy=SOAKED),
    "sim-stats-soak-no-tier": sim_case(run(stats(soak={"days": 30, "failures": [{"assertion": "", "day": -5}]}))),
    "sim-stats-soak-null": sim_case(run(stats(soak=None)), policy=SOAKED),
    "sim-stats-soak-short": sim_case(run(stats(soak={"days": 29, "failures": [{"assertion": "a", "day": 1}]})), policy=SOAKED),
    "sim-stats-soak-list": sim_case(run(stats(soak=[]))),
    "sim-stats-soak-extra": sim_case(run(stats(soak={"days": 1, "failures": [], "x": 1}))),
    "sim-stats-soak-days-bool": sim_case(run(stats(soak={"days": True, "failures": []}))),
    "sim-stats-soak-failures-null": sim_case(run(stats(soak={"days": 1, "failures": None}))),
    "sim-stats-soak-failure-day": sim_case(run(stats(soak={"days": 1, "failures": [{"assertion": "a", "day": 1.0}]}))),
    "sim-stats-soak-failure-assertion": sim_case(run(stats(soak={"days": 1, "failures": [{"assertion": 1, "day": 1}]}))),
    "sim-stats-soak-other-target": two_targets(),
    "sim-regressions-ran": sim_case(regressions={"//p:sim": [seed_of(3), seed_of(0)]}),
    "sim-regressions-failed": sim_case(failed([failure()]), regressions={"//p:sim": [seed_of(3)]}),
    "sim-regressions-missing": sim_case(regressions={"//p:sim": ["f" * 16, seed_of(1), "0" * 16]}),
    "sim-regressions-not-run": sim_case(index={}, results={}, regressions={"//p:sim": ["f" * 16]}),
    "sim-regressions-other-target": sim_case(regressions={"//q:sim": [], "//a:sim": []}),
    "sim-regressions-list": sim_case(regressions=[]),
    "sim-regressions-null": sim_case(regressions=b"null"),
    "sim-regressions-invalid-json": sim_case(regressions=b"{"),
    "sim-regressions-odd-label": sim_case(regressions={"it's": []}),
    "sim-regressions-short-seed": sim_case(regressions={"//p:sim": ["f" * 15]}),
    "sim-regressions-repeated": sim_case(regressions={"//p:sim": ["f" * 16, "f" * 16]}),
    "sim-regressions-string": sim_case(regressions={"//p:sim": "f" * 16}),
    "sim-regressions-missing-file": sim_case(inputs={"regressions": "nowhere.json"}),
}
CASES["sim-stats-soak-other-target"] = sim_case(run(stats(soak=1)), policy=POLICY.replace("//p:sim", "//p:gone").replace("true", "false"))
# tomllib's frames: TASK.toml and the spec are read one frame deeper than by `contract`, the policy two (judge) and three (run).
CASES.update(depth_cases("sim-task-depth", lambda text: sim_case(task=TASK + text), (("a1", 493), ("as", 493), ("t", 328))))
CASES.update(depth_cases("sim-policy-depth-first", lambda text: sim_case(plan=plan_with(targets=[]), policy=text),
                         (("a1", 493), ("as", 492), ("t", 328))))
CASES.update(depth_cases("sim-policy-depth-second", lambda text: sim_case(policy=text + POLICY), (("a1", 492), ("as", 492), ("t", 328))))
CASES.update(depth_cases("sim-spec-depth", lambda text: sim_case(spec=text), (("a1", 493), ("as", 493), ("t", 328))))


def nested_detail(depth):
    case = row_case(detail="NEST")
    case["files"]["results/t0.stats.json"] = case["files"]["results/t0.stats.json"].replace(b'"NEST"', b"[" * depth + b"]" * depth)
    return case


# The JSON encoder's recursion limit, met by a finding that copies the detail of a failure row.
CASES.update({"sim-detail-nested-%d" % depth: nested_detail(depth) for depth in (9992, 9993)})
