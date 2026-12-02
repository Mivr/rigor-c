"""Edge cases of the `perf` gate (tests/differential.py).

`case` builds one: a task contract, a policy with one perf target (`//gate-perf:walk_perf`, class O(n), sizes 200 and
800), the planner's plan naming its copied `perf.jsonl` and the records in it, and optionally a perf bundle. The cases
below vary one thing each: the records and their counts, the plan, the policy's perf tables, the bundle and its
`perf.toml`, the task, and the depth at which each TOML file is parsed.
"""

import json

TASK = 'id = "c"\nallowed = ["**"]\n'
SOURCE = "'''\nint main(void) { return 0; }\n'''"
INPUTS = {"task": "TASK.toml", "policy": "policy.toml", "perf": None, "plan": "plan.json", "results": "results"}
LABEL = "//gate-perf:walk_perf"


def target(name="walk", cost="O(n)", sizes="[200, 800]", seed="1", srcs=None, module="//core:core", extra=""):
    srcs = srcs if srcs is not None else '"walk.c" = %s\n' % SOURCE
    head = '[module."%s".perf.%s]\n' % (module, name)
    return (head + 'class = "%s"\nsizes = %s\nseed = %s\n%s' % (cost, sizes, seed, extra)
            + '[module."%s".perf.%s.srcs]\n%s' % (module, name, srcs))


POLICY = '[module."//core:core"]\nallow = ["memcpy"]\n' + target()


def record(n, instructions, libc=0, status="ok", counter="perf_event_open", **extra):
    document = {"name": "walk", "seed": 1, "n": n, "status": status, "counter": counter, "errno": 0, "input_len": n,
                "instructions": instructions, "libc_bytes": libc, "cpu": "Model X"}
    document.update(extra)
    return {key: value for key, value in document.items() if value is not ...}


def lines(*records):
    return b"".join(item if isinstance(item, bytes) else json.dumps(item).encode() + b"\n" for item in records)


GOOD = lines(record(200, 1000, 64), record(800, 4000, 256))


def bundle_toml(targets=None, product='"p"', version="1"):
    targets = targets if targets is not None else [bundle_target()]
    return ("version = %s\nproduct = %s\n" % (version, product) + "".join("[[target]]\n" + t for t in targets)).encode()


def bundle_target(ident='"many-keys"', module='"//core:core"', srcs='["gen/keys.c"]', sizes="[1000, 4000]", seed="1",
                  cost='"linear"', extra=""):
    return 'id = %s\nmodule = %s\nsrcs = %s\nsizes = %s\nseed = %s\nclass = %s\n%s' % (ident, module, srcs, sizes, seed, cost, extra)


def bundle(manifest=None, files=None):
    found = {"bundle/perf.toml": manifest if manifest is not None else bundle_toml()}
    found.update({"bundle/" + name: data for name, data in (files if files is not None else {"gen/keys.c": b"int x;\n"}).items()})
    return found


def case(policy=POLICY, task=TASK, outputs=None, records=GOOD, plan=None, inputs=None, files=None, **more):
    outputs = outputs if outputs is not None else {LABEL: "000.jsonl"}
    found = {"TASK.toml": task.encode() if isinstance(task, str) else task,
             "policy.toml": policy.encode() if isinstance(policy, str) else policy,
             "plan.json": plan if isinstance(plan, bytes) else json.dumps(plan if plan is not None else {"outputs": outputs}).encode(),
             "results/000.jsonl": records}
    found.update(files or {})
    return dict({"gate": "perf", "files": found, "inputs": dict(INPUTS, **(inputs or {}))}, **more)


def with_bundle(manifest=None, files=None, outputs=None, **more):
    outputs = outputs if outputs is not None else {LABEL: "000.jsonl", "//gate-perf:bundle_many_keys_perf": "001.jsonl"}
    extra = dict(bundle(manifest, files), **{"results/001.jsonl": lines(record(1000, 5000), record(4000, 30000))})
    return case(outputs=outputs, files=extra, inputs={"perf": "bundle"}, **more)


def counts(c1, c2, cost="O(n)", n1=200, n2=800, libc=(0, 0)):
    return case(policy=POLICY.replace('"O(n)"', '"%s"' % cost), records=lines(record(n1, c1, libc[0]), record(n2, c2, libc[1])))


def nested(depth):
    """Two good records whose `cpu` is a list DEPTH levels deep: the JSON writer has a recursion limit of its own."""
    return GOOD.replace(b'"Model X"', b"[" * depth + b"]" * depth)


def deep(kind, depth):
    if kind == "arrays":
        return "x = " + "[" * depth + "]" * depth + "\n"
    return "x = " + "{a = " * depth + "1" + "}" * depth + "\n"


CASES = {
    "perf-ok": case(),
    "perf-exceeded": counts(1000, 4417),
    "perf-at-limit": counts(1000, 4416),
    "perf-exceeded-both": counts(1000, 9000, libc=(100, 1000)),
    "perf-exceeded-libc": counts(1000, 1000, libc=(10, 1000)),
    "perf-zero-counts": counts(0, 0, libc=(0, 0)),
    "perf-zero-first": counts(0, 17),
    "perf-zero-first-slack": counts(0, 16),
    "perf-constant": counts(1000, 1117, "O(1)"),
    "perf-constant-ok": counts(1000, 1116, "O(1)"),
    "perf-log-additive": counts(100, 181, "O(log n)"),
    "perf-log-additive-ok": counts(100, 180, "O(log n)"),
    "perf-log-ratio": counts(100000, 150017, "O(log n)"),
    "perf-log-tenth": counts(10000, 11017, "O(log n)"),
    "perf-nlogn": counts(1000, 5800, "O(n log n)"),
    "perf-nlogn-ok": counts(1000, 5000, "O(n log n)"),
    "perf-nlogn-n1-one": counts(1000, 99999, "O(n log n)", n1=1, n2=4),
    "perf-nlogn-n1-two": counts(1000, 99999, "O(n log n)", n1=2, n2=9),
    "perf-ratio-half": counts(1600, 7400, "O(n)"),
    "perf-ratio-rounding": counts(3, 20000, "O(1)"),
    "perf-ratio-third": counts(3000, 13001, "O(n)"),
    "perf-odd-sizes": counts(1000, 9000, "O(n)", n1=3, n2=7),
    "perf-big-counts": counts(10 ** 30, 10 ** 31),
    "perf-big-ok": counts(10 ** 30, 4 * 10 ** 30),
    "perf-big-uneven": counts(3 * 10 ** 25 + 7, 10 ** 27 + 1),
    "perf-big-log": counts(10 ** 22, 2 * 10 ** 22, "O(log n)"),
    "perf-count-too-big": counts(10 ** 400, 10 ** 401),
    "perf-count-inf-product": counts(10 ** 308, 10 ** 308),
    "perf-sizes-overflow": counts(10, 10, "O(1)", n1=1, n2=10 ** 400),
    "perf-sizes-big": counts(1000, 9000, "O(n log n)", n1=10 ** 20, n2=4 * 10 ** 20),
    "perf-sizes-huge": counts(1000, 9000, "O(n log n)", n1=10 ** 320, n2=4 * 10 ** 320),
    "perf-one-record": case(records=lines(record(200, 1000))),
    "perf-empty-file": case(records=b""),
    "perf-blank-lines": case(records=b"\n\n" + GOOD.replace(b"\n", b"\n\n") + b"\r\n"),
    "perf-no-newline": case(records=GOOD.rstrip(b"\n")),
    "perf-status-crash": case(records=lines(record(200, 1000, status="crash"), record(800, 4000))),
    "perf-status-weird": case(records=lines(record(200, 1000), record(800, 4000, status="weird"))),
    "perf-status-missing": case(records=lines(record(200, 1000, status=...), record(800, 4000))),
    "perf-status-number": case(records=lines(record(200, 1000, status=1), record(800, 4000))),
    "perf-status-middle": case(records=lines(record(200, 1000), record(400, 1, status="timeout"), record(..., 4000))),
    "perf-status-all-ok-bad-n": case(records=lines(record(200, 1000), record(0, 4000))),
    "perf-n-float": case(records=lines(record(200.0, 1000), record(800, 4000))),
    "perf-n-bool": case(records=lines(record(True, 1000), record(800, 4000))),
    "perf-n-string": case(records=lines(record(200, 1000), record("800", 4000))),
    "perf-n-decreasing": case(records=lines(record(800, 1000), record(200, 4000))),
    "perf-n-equal": case(records=lines(record(800, 1000), record(800, 4000))),
    "perf-unavailable": case(records=lines(record(200, 0, counter="none", errno=13), record(800, 0, counter="none"))),
    "perf-unavailable-last": case(records=lines(record(200, 1, errno=[1]), record(800, 0, counter=None))),
    "perf-unavailable-missing": case(records=lines(record(200, 1, counter=..., errno=...), record(800, 0))),
    "perf-count-missing": case(records=lines(record(200, ...), record(800, 4000))),
    "perf-count-negative": case(records=lines(record(200, 1000), record(800, -1))),
    "perf-count-float": case(records=lines(record(200, 1000.0), record(800, 4000))),
    "perf-count-bool": case(records=lines(record(200, 1000, libc=False), record(800, 4000))),
    "perf-count-unavailable-first": case(records=lines(record(200, ..., counter="x"), record(800, 4000))),
    "perf-summary-odd": case(records=lines(record(200, 1000, status="ok", cpu=None, libc=[1]), {"n": "x"}, record(800, 4000))),
    "perf-cpu-missing": case(records=lines(record(200, 1000, cpu=...), record(800, 4000, cpu=...))),
    "perf-cpu-object": case(records=lines(record(200, 1000, cpu={"model": 1.5}), record(800, 4000))),
    "perf-floats-kept": case(records=lines(record(200, 1000, extra=1e-7), {"n": 1e16, "status": 0.1, "instructions": -0.0},
                                           record(800, 4000))),
    "perf-not-json": case(records=GOOD + b"{\n"),
    "perf-not-json-first": case(records=b"nope\n" + GOOD),
    "perf-record-list": case(records=b"[1]\n" + GOOD),
    "perf-record-string": case(records=GOOD + b'"x"\n'),
    "perf-record-bad-utf8": case(records=b'{"a": "\xff"}\n' + GOOD),
    "perf-record-nan": case(records=b'{"a": NaN}\n' + GOOD),
    "perf-record-duplicate": case(records=b'{"a": 1, "a": 2}\n' + GOOD),
    "perf-record-big-int": case(records=b'{"a": ' + b"9" * 5000 + b"}\n" + GOOD),
    "perf-record-deep": case(records=b"[" * 100000 + b"]" * 100000 + b"\n"),
    "perf-plan-null": case(inputs={"plan": None}),
    "perf-results-null": case(inputs={"results": None}),
    "perf-results-null-build-failed": case(outputs={LABEL: None}, inputs={"results": None}),
    "perf-plan-list": case(plan=[]),
    "perf-plan-no-outputs": case(plan={"x": 1}),
    "perf-plan-invalid": case(plan=b"{"),
    "perf-plan-missing": case(inputs={"plan": "nowhere.json"}),
    "perf-outputs-list": case(plan={"outputs": [LABEL]}),
    "perf-outputs-string": case(plan={"outputs": "x"}),
    "perf-outputs-null": case(plan={"outputs": None}),
    "perf-outputs-empty": case(outputs={}),
    "perf-output-null": case(outputs={LABEL: None}),
    "perf-output-number": case(outputs={LABEL: 0}),
    "perf-output-list": case(outputs={LABEL: ["000.jsonl"]}),
    "perf-output-false": case(outputs={LABEL: False}),
    "perf-output-empty": case(outputs={LABEL: ""}),
    "perf-output-missing-file": case(outputs={LABEL: "nope.jsonl"}),
    "perf-output-absolute": case(outputs={LABEL: "/dev/null"}),
    "perf-output-nul": case(outputs={LABEL: "000\u0000.jsonl"}),
    "perf-output-subdir": case(outputs={LABEL: "sub/a.jsonl"}, files={"results/sub/a.jsonl": GOOD}),
    "perf-results-missing-dir": case(inputs={"results": "nowhere"}),
    "perf-no-targets": case(policy='[module."//core:core"]\nallow = []\n', task=b"\xff", inputs={"plan": None}),
    "perf-no-targets-no-policy-module": case(policy="", task=b"", inputs={"plan": None, "results": None}),
    "perf-test-author": case(task=TASK + 'role = "test-author"\n', inputs={"plan": None}),
    "perf-audit": case(task=TASK + 'role = "audit"\n'),
    "perf-task-missing": case(inputs={"task": "nowhere.toml"}),
    "perf-task-invalid": case(task="id = \n"),
    "perf-task-bad-utf8": case(task=b"id = '\xff'\n"),
    "perf-task-no-allowed": case(task='id = "c"\n'),
    "perf-policy-missing": case(inputs={"policy": "nowhere.toml"}),
    "perf-policy-directory": case(inputs={"policy": "results"}),
    "perf-policy-invalid": case(policy="[module\n"),
    "perf-policy-bad-utf8": case(policy=b"x = '\xff'\n"),
    "perf-policy-module-number": case(policy="module = 1\n"),
    "perf-policy-module-list": case(policy="module = [1]\n"),
    "perf-policy-module-not-table": case(policy='module = {"//a:a" = 1}\n' ),
    "perf-policy-perf-number": case(policy='[module."//core:core"]\nperf = 1\n'),
    "perf-policy-perf-empty": case(policy='[module."//core:core".perf]\n', inputs={"plan": None}),
    "perf-policy-entry-number": case(policy='[module."//core:core".perf]\nwalk = 1\n'),
    "perf-policy-name-bad": case(policy=POLICY.replace("perf.walk", 'perf."Walk"')),
    "perf-policy-name-digit": case(policy=POLICY.replace("perf.walk", "perf.9walk")),
    "perf-policy-keys": case(policy=target(extra="extra = 1\n")),
    "perf-policy-class-bad": case(policy=target(cost="O(n^2)")),
    "perf-policy-class-number": case(policy=target().replace('"O(n)"', "1")),
    "perf-policy-srcs-empty": case(policy=target(srcs="")),
    "perf-policy-srcs-not-table": case(policy=target().split("[module.\"//core:core\".perf.walk.srcs]")[0] + "srcs = 1\n"),
    "perf-policy-src-dot": case(policy=target(srcs='"a/../b.c" = "x"\n')),
    "perf-policy-src-header": case(policy=target(srcs='"a.h" = "x"\n')),
    "perf-policy-src-colon": case(policy=target(srcs='"a:b.c" = "x"\n')),
    "perf-policy-src-at": case(policy=target(srcs='"@a.c" = "x"\n')),
    "perf-policy-src-blank": case(policy=target(srcs='"a.c" = " \\n\\t\\u3000"\n')),
    "perf-policy-src-number": case(policy=target(srcs='"a.c" = 1\n')),
    "perf-policy-src-quote": case(policy=target(srcs='"\'\\"x.h" = "x"\n')),
    "perf-policy-sizes-one": case(policy=target(sizes="[1]")),
    "perf-policy-sizes-nine": case(policy=target(sizes=str(list(range(1, 10))))),
    "perf-policy-sizes-flat": case(policy=target(sizes="[2, 2]")),
    "perf-policy-sizes-down": case(policy=target(sizes="[3, 2]")),
    "perf-policy-sizes-zero": case(policy=target(sizes="[0, 2]")),
    "perf-policy-sizes-bool": case(policy=target(sizes="[true, 2]")),
    "perf-policy-sizes-float": case(policy=target(sizes="[1.0, 2]")),
    "perf-policy-sizes-many": case(policy=target(sizes="[200, 300, 400, 800]")),
    "perf-policy-sizes-big": case(policy=target(sizes="[200, %d]" % 10 ** 30)),
    "perf-policy-seed-big": case(policy=target(seed=str(2 ** 64))),
    "perf-policy-seed-max": case(policy=target(seed=str(2 ** 64 - 1))),
    "perf-policy-seed-negative": case(policy=target(seed="-1")),
    "perf-policy-seed-bool": case(policy=target(seed="true")),
    "perf-policy-second-module": case(policy=POLICY + target(name="aaa", module="//b:b", cost="O(1)"),
                                      outputs={LABEL: "000.jsonl", "//gate-perf:aaa_perf": None}),
    "perf-policy-label-order": case(policy=POLICY + target(name="walk_b") + target(name="a", module="//z:z"),
                                    outputs={LABEL: "000.jsonl", "//gate-perf:walk_b_perf": "000.jsonl"}),
    "perf-policy-module-table-number": case(policy='[module]\n"//a:a" = 1\n' + target()),
    "perf-ratio-exact": counts(30060, 1535461358686695087895471980562, "O(n)", 48, 2228940458989940079758097709),
    "perf-ratio-exact-verdict": counts(1, int("1635211108849930566808247739678698630270769535845951418045640139328738792519918661161318787505566284866903239"
                                              "0414371561708453905"), "O(n log n)", 127469682997509,
                                       int("190536410541747572716161940294993060653600960856016305594430966774009505543198585212421026798308836130360530"
                                           "463953040948208494609331560382463")),
    "perf-ratio-nan": counts(0, 0, "O(n)", 1, 17 * 10 ** 307),
    "perf-sizes-beyond-float": counts(1000, 10 ** 30, "O(n log n)", 7 ** 400, 5 * 7 ** 401),
    "perf-cpu-deep": case(records=nested(9993)),
    "perf-cpu-too-deep": case(records=nested(9994)),
    "perf-bundle": with_bundle(),
    "perf-bundle-nlogn": with_bundle(bundle_toml([bundle_target(cost='"nlogn"'), bundle_target(ident='"a"', srcs='["b.c"]')]),
                                     {"gen/keys.c": b"", "b.c": b"x"}),
    "perf-bundle-build-failed": with_bundle(outputs={LABEL: "000.jsonl"}),
    "perf-bundle-only": with_bundle(policy="", outputs={"//gate-perf:bundle_many_keys_perf": "001.jsonl"}),
    "perf-bundle-name-clash": with_bundle(policy=POLICY + target(name="bundle_many_keys")),
    "perf-bundle-missing": case(inputs={"perf": "nowhere"}),
    "perf-bundle-file": case(inputs={"perf": "plan.json"}),
    "perf-bundle-symlink": case(inputs={"perf": "link"}, links={"link": "results"}),
    "perf-bundle-no-manifest": case(inputs={"perf": "results"}),
    "perf-bundle-empty-root": case(inputs={"perf": "empty"}, dirs=["empty"]),
    "perf-bundle-empty-sub": with_bundle(dirs=["bundle/gen/empty"]),
    "perf-bundle-link-inside": with_bundle(links={"bundle/gen/link.c": "keys.c"}),
    "perf-bundle-dir-link": with_bundle(links={"bundle/zz": "gen"}),
    "perf-bundle-extra": with_bundle(files={"gen/keys.c": b"", "extra.c": b"", "a/b.c": b""}),
    "perf-bundle-unnamed-missing": with_bundle(bundle_toml([bundle_target(srcs='["gen/keys.c", "z.c", "a.c"]')])),
    "perf-bundle-invalid-toml": with_bundle(b"version = \n"),
    "perf-bundle-bad-utf8": with_bundle(b"product = '\xff'\n"),
    "perf-bundle-keys": with_bundle(b"version = 1\n"),
    "perf-bundle-version-float": with_bundle(bundle_toml(version="1.0")),
    "perf-bundle-version-bool": with_bundle(bundle_toml(version="true")),
    "perf-bundle-version-two": with_bundle(bundle_toml(version="2")),
    "perf-bundle-product-empty": with_bundle(bundle_toml(product='""')),
    "perf-bundle-product-number": with_bundle(bundle_toml(product="1")),
    "perf-bundle-target-table": with_bundle(b'version = 1\nproduct = "p"\n[target]\nid = "x"\n'),
    "perf-bundle-targets-empty": with_bundle(b'version = 1\nproduct = "p"\ntarget = []\n'),
    "perf-bundle-target-number": with_bundle(b'version = 1\nproduct = "p"\ntarget = [1]\n'),
    "perf-bundle-target-keys": with_bundle(bundle_toml([bundle_target(extra="zz = 1\n")])),
    "perf-bundle-id-upper": with_bundle(bundle_toml([bundle_target(ident='"Keys"')])),
    "perf-bundle-id-number": with_bundle(bundle_toml([bundle_target(ident="7")])),
    "perf-bundle-id-empty": with_bundle(bundle_toml([bundle_target(ident='""')])),
    "perf-bundle-module-bad": with_bundle(bundle_toml([bundle_target(module='"core:core"')])),
    "perf-bundle-module-list": with_bundle(bundle_toml([bundle_target(module='["//a:a"]')])),
    "perf-bundle-seed-bool": with_bundle(bundle_toml([bundle_target(seed="false")])),
    "perf-bundle-seed-negative": with_bundle(bundle_toml([bundle_target(seed="-1")])),
    "perf-bundle-seed-big": with_bundle(bundle_toml([bundle_target(seed=str(2 ** 64))])),
    "perf-bundle-class-bad": with_bundle(bundle_toml([bundle_target(cost='"O(n)"')])),
    "perf-bundle-srcs-empty": with_bundle(bundle_toml([bundle_target(srcs="[]")])),
    "perf-bundle-srcs-mixed": with_bundle(bundle_toml([bundle_target(srcs='["a.c", 1]')])),
    "perf-bundle-srcs-duplicate": with_bundle(bundle_toml([bundle_target(srcs='["a.c", "a.c"]')])),
    "perf-bundle-srcs-unsafe": with_bundle(bundle_toml([bundle_target(srcs='["gen/keys.c", "a//b"]')])),
    "perf-bundle-srcs-manifest": with_bundle(bundle_toml([bundle_target(srcs='["perf.toml"]')])),
    "perf-bundle-sizes-one": with_bundle(bundle_toml([bundle_target(sizes="[1]")])),
    "perf-bundle-sizes-float": with_bundle(bundle_toml([bundle_target(sizes="[1, 2.0]")])),
    "perf-bundle-sizes-zero": with_bundle(bundle_toml([bundle_target(sizes="[0, 5]")])),
    "perf-bundle-sizes-uneven": with_bundle(bundle_toml([bundle_target(sizes="[3, 7]")])),
    "perf-bundle-sizes-same": with_bundle(bundle_toml([bundle_target(sizes="[3, 3]")])),
    "perf-bundle-sizes-negative": with_bundle(bundle_toml([bundle_target(sizes="[3, -6]")])),
    "perf-bundle-sizes-big": with_bundle(bundle_toml([bundle_target(sizes="[%d, %d]" % (10 ** 30, 3 * 10 ** 30))])),
    "perf-bundle-sizes-big-uneven": with_bundle(bundle_toml([bundle_target(sizes="[%d, %d]" % (10 ** 30 + 1, 3 * 10 ** 30))])),
    "perf-bundle-duplicate-ids": with_bundle(bundle_toml([bundle_target(), bundle_target()])),
    "perf-bundle-same-name": with_bundle(bundle_toml([bundle_target(), bundle_target(ident='"many_keys"')])),
}

BOUNDARIES = {"task": {"arrays": 493, "tables": 328}, "policy": {"arrays": 492, "tables": 327},
              "bundle": {"arrays": 493, "tables": 328}}
for _kind in ("arrays", "tables"):
    for _depth in (BOUNDARIES["task"][_kind], BOUNDARIES["task"][_kind] + 1):
        CASES["perf-task-%s-%d" % (_kind, _depth)] = case(task=TASK + deep(_kind, _depth))
    for _depth in (BOUNDARIES["policy"][_kind], BOUNDARIES["policy"][_kind] + 1):
        CASES["perf-policy-%s-%d" % (_kind, _depth)] = case(policy=POLICY + deep(_kind, _depth))
    for _depth in (BOUNDARIES["bundle"][_kind], BOUNDARIES["bundle"][_kind] + 1):
        CASES["perf-bundle-%s-%d" % (_kind, _depth)] = with_bundle(bundle_toml() + deep(_kind, _depth).encode())
