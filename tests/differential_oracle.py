"""Edge cases of the `oracle` gate, recorded in tests/cases/judge.

`oracle_case` builds a case: the task contract, the plan of grade_oracle, the policy, the oracle bundle (`oracle.toml` and
the Rust traces, whose hashes and step counts are filled in), the results directory (the replayer's traces, by default the
same bytes) and optionally the normalisation table and the exclusions. A trace is a list of records (`cfg`, `step`), or
raw bytes. Each case below varies one thing.
"""

import hashlib
import json

from differential_fuzz import AUTHOR, TASK, depth_cases

PLAN = {"replay": "ok"}
POLICY = 'required = true\nreplayer = "//p:replay"\ntraces = ["one"]\n'
INPUTS = {"task": "TASK.toml", "plan": "plan.json", "policy": "policy.toml", "bundle": "bundle", "normalise": None,
          "excluded": None, "results": "results"}
COMMIT = "0123456789abcdef0123456789abcdef01234567"
CFG = {"k": "cfg", "v": "vm-trace/1", "id": "one", "src": "s", "seed": 1, "start_ms": 0, "lang": "bg", "inventory": {},
       "codes": [], "pulse_units": 5, "min_free_mb": 10, "offline_age_ms": None}
VIEW = {"screen": "pad", "entered": 1}


def compact(document):
    return document if isinstance(document, bytes) else json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8", "surrogatepass")


def cfg(**extra):
    return dict(CFG, **extra)


def entry(time=0, op="digit", **extra):
    return dict({"k": "in", "t": time, "op": op}, **(extra or ({"d": 1} if op == "digit" else {})))


def effect(time=0, port="opener.open", **extra):
    return dict({"k": "fx", "t": time, "port": port}, **extra)


def view(time=0, state=VIEW):
    return {"k": "vw", "t": time, "s": state}


def no_settle(time=0):
    return {"k": "ns", "t": time}


def step(time=0, state=VIEW, effects=(), op="digit", **extra):
    return [entry(time, op, **extra)] + list(effects) + [view(time, state)]


def trace(*steps, head=CFG):
    return b"".join(compact(record) + b"\n" for record in [head] + [record for item in steps for record in item])


ONE = trace(step(), step(5, {"screen": "menu", "n": 12}, [effect(5, locker=3), effect(5, "audit.append", n=7)], op="submit"), step(9))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def steps_of(data):
    return sum(line.startswith(b'{"k":"in"') for line in data.split(b"\n"))


def toml_of(traces, steps=None):
    """The text of oracle.toml for {trace id: bytes}."""
    text = 'product = "canary"\norigin = "T1"\nproduced_from = "%s"\n' % COMMIT
    for name, data in traces.items():
        text += '[trace."%s"]\nsha256 = "%s"\nsteps = %d\n' % (name, sha(data), steps_of(data) if steps is None else steps)
    return text


def oracle_case(traces=None, results=None, policy=POLICY, plan=PLAN, manifest=None, task=TASK, inputs=None, files=None, **extra):
    """An `oracle` case; TRACES and RESULTS are {trace id: bytes}; `normalise` and `excluded` add those files."""
    traces = {"one": ONE} if traces is None else {"one": traces} if isinstance(traces, bytes) else traces
    results = traces if results is None else {"one": results} if isinstance(results, bytes) else results
    manifest = toml_of(traces) if manifest is None else manifest
    found = {"TASK.toml": task.encode(), "plan.json": plan if isinstance(plan, bytes) else json.dumps(plan).encode(),
             "policy.toml": policy.encode() if isinstance(policy, str) else policy,
             "bundle/oracle.toml": manifest.encode() if isinstance(manifest, str) else manifest}
    found.update({"bundle/files/%s.trace" % name: data for name, data in traces.items()})
    found.update({"results/%s.trace" % name: data for name, data in results.items()})
    roles = dict(INPUTS)
    for role in ("normalise", "excluded"):
        if extra.get(role) is not None:
            found[role + ".toml"] = extra[role].encode() if isinstance(extra[role], str) else extra[role]
            roles[role] = role + ".toml"
    found.update(files or {})
    case = {"gate": "oracle", "files": {name: data for name, data in found.items() if data is not None},
            "inputs": dict(roles, **(inputs or {})), "dirs": extra.get("dirs", ["results"])}
    if "links" in extra:
        case["links"] = extra["links"]
    return case


def with_line(number, line):
    """The trace `one` with LINE in place of its line NUMBER (1-based)."""
    lines = ONE.split(b"\n")
    lines[number - 1] = compact(line)
    return b"\n".join(lines)


def line_case(number, line):
    return oracle_case(with_line(number, line))


def replay_case(number, line):
    return oracle_case(ONE, with_line(number, line))


def cut(count, *lines):
    return b"\n".join(ONE.split(b"\n")[:count] + [compact(line) for line in lines]) + b"\n"


def row(kind="drop-field", ident="r1", decision="D1", reason="why", **extra):
    """A `[[row]]` table; a value of None leaves the key out, the others are TOML text."""
    found = dict({"id": '"%s"' % ident, "kind": '"%s"' % kind, "decision": '"%s"' % decision, "reason": '"%s"' % reason}, **extra)
    return "[[row]]\n" + "".join("%s = %s\n" % (key, value) for key, value in found.items() if value is not None)


def exclusion(ident="one", **extra):
    found = dict({"trace_id": '"%s"' % ident, "reason": '"why"', "decision": '"D1"'}, **extra)
    return "[[exclude]]\n" + "".join("%s = %s\n" % (key, value) for key, value in found.items() if value is not None)


def table_case(text, rust=None, replay=None):
    return oracle_case(ONE if rust is None else rust, ONE if replay is None else replay, normalise=text)


def state_case(table, left, right, effects=((), ())):
    """One step whose views hold LEFT and RIGHT (JSON text), compared after TABLE."""
    return oracle_case(*(trace([entry()] + list(some) + [b'{"k":"vw","t":0,"s":' + text.encode() + b"}"])
                         for text, some in ((left, effects[0]), (right, effects[1]))), normalise=table)


def manifest_case(old, new, **extra):
    return oracle_case(manifest=toml_of({"one": ONE}).replace(old, new), **extra)


DROP_N = row(field='"n"')
ROUND_N = row("round-field", field='"n"', to="10")
TWO = {"one": ONE, "two": trace(step(), step(4))}

CASES = {
    "oracle-pass": oracle_case(),
    "oracle-two-traces": oracle_case(TWO),
    "oracle-test-author": oracle_case(task=AUTHOR),
    "oracle-test-author-alone": oracle_case(task=AUTHOR, inputs={"plan": None, "policy": None, "bundle": "nowhere"}),
    "oracle-task-toml-error": oracle_case(task='id = "t"\nallowed = [\n'),
    "oracle-no-policy": oracle_case(inputs={"policy": None}),
    "oracle-no-bundle": oracle_case(inputs={"bundle": None, "results": None}),
    "oracle-no-bundle-not-required": oracle_case(policy="", inputs={"bundle": None, "plan": None, "results": None}),
    "oracle-nothing": oracle_case(inputs={"policy": None, "bundle": None, "plan": None, "results": None}),
    "oracle-no-bundle-failed": oracle_case(plan={"replay": "failed"}, inputs={"bundle": None}),
    "oracle-no-bundle-excluded": oracle_case(inputs={"bundle": None}, excluded=exclusion() + exclusion("two"), normalise=DROP_N),
    "oracle-no-bundle-bad-table": oracle_case(policy="", inputs={"bundle": None}, normalise="x = 1\n"),
    "oracle-no-bundle-bad-excluded": oracle_case(policy="", inputs={"bundle": None}, excluded="x = 1\n"),
    "oracle-bundle-not-required": oracle_case(policy=""),
    "oracle-plan-null": oracle_case(inputs={"plan": None}),
    "oracle-plan-missing": oracle_case(inputs={"plan": "nowhere"}),
    "oracle-plan-no-replay": oracle_case(plan={}),
    "oracle-plan-list": oracle_case(plan=[]),
    "oracle-plan-string": oracle_case(plan="replay"),
    "oracle-plan-invalid-json": oracle_case(plan=b"{"),
    "oracle-plan-number": oracle_case(plan={"replay": 1}),
    "oracle-replay-failed": oracle_case(plan={"replay": "failed"}, inputs={"results": None}),
    "oracle-replay-failed-no-replayer": oracle_case(plan={"replay": "failed"}, policy='traces = ["two"]\n', excluded=exclusion()),
    "oracle-replay-failed-unknown-exclusion": oracle_case(plan={"replay": "failed"}, excluded=exclusion("two")),
    "oracle-results-null": oracle_case(inputs={"results": None}),
    "oracle-results-missing": oracle_case(inputs={"results": "nowhere"}),
    "oracle-results-file": oracle_case(inputs={"results": "plan.json"}),
    "oracle-results-empty": oracle_case(results={}),
    "oracle-results-one-of-two": oracle_case(TWO, {"two": TWO["two"]}),
    "oracle-results-other-name": oracle_case(files={"results/one.txt": ONE}),
    "oracle-results-unknown-trace": oracle_case(files={"results/zwei.trace": ONE}),
    "oracle-results-no-name": oracle_case(files={"results/.trace": ONE}),
    "oracle-results-excluded-trace": oracle_case(excluded=exclusion(), policy=POLICY + "excluded_max = 1\n"),
    "oracle-results-directory": oracle_case(results={}, files={"results/one.trace/x": b""}),
    "oracle-results-link": oracle_case(results={}, links={"results/one.trace": "../bundle/files/one.trace"}),
    "oracle-results-order": oracle_case(TWO, {"two": b"x\n"}, files={"results/one.trace": b"y\n"}),
    "oracle-results-suffix-order": oracle_case({"a": ONE, "a-b": ONE, "a.b": ONE, "a0": ONE}, policy='traces = ["a0", "b"]\n'),
    "oracle-policy-missing": oracle_case(inputs={"policy": "nowhere"}),
    "oracle-policy-directory": oracle_case(inputs={"policy": "bundle"}),
    "oracle-policy-toml-error": oracle_case(policy="[x\n"),
    "oracle-policy-bad-utf8": oracle_case(policy=b'x = "\xff"\n'),
    "oracle-policy-big-integer": oracle_case(policy="x = " + "1" * 4301 + "\n"),
    "oracle-policy-extra-key": oracle_case(policy=POLICY + "x = 1\n"),
    "oracle-policy-required-number": oracle_case(policy="required = 1\n"),
    "oracle-policy-replayer-number": oracle_case(policy="replayer = 1\n"),
    "oracle-policy-replayer-odd": oracle_case(policy='replayer = "p:x"\n'),
    "oracle-policy-replayer-empty": oracle_case(policy='replayer = ""\n', plan={"replay": "failed"}),
    "oracle-policy-traces-string": oracle_case(policy='traces = "one"\n'),
    "oracle-policy-traces-number": oracle_case(policy='traces = ["one", 1]\n'),
    "oracle-policy-traces-repeated": oracle_case(policy='traces = ["one", "one"]\n'),
    "oracle-policy-traces-longest": oracle_case(policy='traces = ["%s"]\n' % ("a" * 96)),
    "oracle-policy-traces-too-long": oracle_case(policy='traces = ["%s"]\n' % ("a" * 97)),
    "oracle-policy-traces-missing": oracle_case(policy='traces = ["zwei", "one", "eins"]\n'),
    "oracle-policy-max-negative": oracle_case(policy="excluded_max = -1\n"),
    "oracle-policy-max-bool": oracle_case(policy="excluded_max = true\n"),
    "oracle-policy-max-most": oracle_case(policy="excluded_max = 2147483648\n"),
    "oracle-policy-max-over": oracle_case(policy="excluded_max = 2147483649\n"),
    "oracle-policy-max-huge": oracle_case(policy="excluded_max = " + "9" * 40 + "\n"),
    "oracle-bundle-missing": oracle_case(inputs={"bundle": "nowhere"}),
    "oracle-bundle-file": oracle_case(inputs={"bundle": "plan.json"}),
    "oracle-bundle-link": oracle_case(inputs={"bundle": "link"}, links={"link": "bundle"}),
    "oracle-bundle-extra-entry": oracle_case(files={"bundle/it's": b""}),
    "oracle-bundle-empty": oracle_case(inputs={"bundle": "empty"}, dirs=["results", "empty"]),
    "oracle-bundle-no-files": oracle_case({}, {}, manifest=toml_of({"one": ONE})),
    "oracle-bundle-files-is-file": oracle_case({}, {}, manifest=toml_of({"one": ONE}), files={"bundle/files": b""}),
    "oracle-bundle-files-is-link": oracle_case({}, {}, manifest=toml_of({"one": ONE}), files={"away/one.trace": ONE},
                                               links={"bundle/files": "../away"}),
    "oracle-bundle-manifest-directory": oracle_case(files={"bundle/oracle.toml": None, "bundle/oracle.toml/x": b""}),
    "oracle-bundle-manifest-link": oracle_case(files={"bundle/oracle.toml": None, "real.toml": toml_of({"one": ONE}).encode()},
                                               links={"bundle/oracle.toml": "../real.toml"}),
    "oracle-bundle-unlisted": oracle_case(TWO, manifest=toml_of({"one": ONE})),
    "oracle-bundle-not-there": oracle_case(ONE, manifest=toml_of(TWO)),
    "oracle-bundle-many-differ": oracle_case({name: ONE for name in "abcde"}, {}, manifest=toml_of({name: ONE for name in "cvwxyz"})),
    "oracle-bundle-trace-directory": oracle_case({}, {}, manifest=toml_of({"one": ONE}), files={"bundle/files/one.trace/x": b""}),
    "oracle-bundle-trace-link": oracle_case({}, {}, manifest=toml_of({"one": ONE}), files={"bundle/files/x": None, "real": ONE},
                                            dirs=["results", "bundle/files"], links={"bundle/files/one.trace": "../../real"}),
    "oracle-manifest-toml-error": oracle_case(manifest="x = \n"),
    "oracle-manifest-bad-utf8": oracle_case(manifest=b'x = "\xff"\n'),
    "oracle-manifest-big-integer": oracle_case(manifest="x = " + "1" * 4301 + "\n"),
    "oracle-manifest-extra-key": manifest_case("[trace", 'x = 1\n[trace'),
    "oracle-manifest-missing-key": manifest_case('origin = "T1"\n', ""),
    "oracle-manifest-commit-empty": manifest_case(COMMIT, ""),
    "oracle-manifest-commit-number": manifest_case('"%s"' % COMMIT, "1"),
    "oracle-manifest-commit-upper": manifest_case(COMMIT, COMMIT.upper()),
    "oracle-manifest-product-empty": manifest_case("canary", ""),
    "oracle-manifest-product-after-trace": manifest_case("canary", "", inputs={"results": None}, files={"bundle/files/one.trace": b""}),
    "oracle-manifest-origin-number": manifest_case('"T1"', "[]"),
    "oracle-manifest-trace-number": oracle_case(manifest='product = ""\norigin = ""\nproduced_from = "%s"\ntrace = 1\n' % COMMIT),
    "oracle-manifest-trace-empty": oracle_case({}, {}, manifest='product = ""\norigin = ""\nproduced_from = "%s"\n[trace]\n' % COMMIT, dirs=["results", "bundle/files"]),
    "oracle-manifest-trace-odd-id": manifest_case('"one"', '"o\'ne"'),
    "oracle-manifest-trace-row-number": oracle_case(manifest='product = ""\norigin = ""\nproduced_from = "%s"\n[trace]\none = 1\n' % COMMIT),
    "oracle-manifest-trace-extra": manifest_case("steps = 3", "steps = 3\nx = 1"),
    "oracle-manifest-trace-sha": manifest_case("sha256 = \"", "sha256 = \"A"),
    "oracle-manifest-trace-sha-number": manifest_case('sha256 = "%s"' % sha(ONE), "sha256 = 1"),
    "oracle-manifest-trace-sha-other": manifest_case(sha(ONE), "0" * 64),
    "oracle-manifest-steps-negative": manifest_case("steps = 3", "steps = -1"),
    "oracle-manifest-steps-bool": manifest_case("steps = 3", "steps = true"),
    "oracle-manifest-steps-other": manifest_case("steps = 3", "steps = 4"),
    "oracle-manifest-steps-huge": manifest_case("steps = 3", "steps = " + "9" * 40),
    "oracle-trace-empty": oracle_case(b""),
    "oracle-trace-no-newline": oracle_case(ONE[:-1]),
    "oracle-trace-carriage-return": oracle_case(ONE.replace(b"pad", b"p\rd")),
    "oracle-trace-only-newline": oracle_case(b"\n"),
    "oracle-trace-starts-empty": oracle_case(b"\n" + ONE),
    "oracle-trace-ends-empty": oracle_case(ONE + b"\n"),
    "oracle-trace-no-steps": oracle_case(trace()),
    "oracle-trace-bad-utf8": line_case(1, b'{"k":"\xff"}'),
    "oracle-trace-bom": line_case(1, b"\xef\xbb\xbf{}"),
    "oracle-trace-not-json": line_case(1, b"cfg"),
    "oracle-trace-extra-data": line_case(2, b"{} {}"),
    "oracle-trace-list": line_case(1, b"[]"),
    "oracle-trace-not-compact": line_case(1, compact(CFG).replace(b",", b", ", 1)),
    "oracle-trace-escaped": line_case(1, compact(cfg(src="é")).replace("é".encode(), b"\\u00e9")),
    "oracle-trace-escapes": oracle_case(trace(step(), head=cfg(src="\"\\/\b\f\n\t\x00\x1f\x7f\x85é \U0001f600"))),
    "oracle-trace-upper-escape": line_case(1, compact(cfg(src="\x1f")).replace(b"\\u001f", b"\\u001F")),
    "oracle-trace-floats": oracle_case(trace(step(), head=cfg(inventory=[1.5, -0.0, 1e16, 1e22, 1e-05, 0.1 + 0.2, 5e-324, 1.7976931348623157e308, 123456789012345.6]))),
    "oracle-trace-floats-powers": oracle_case(trace(step(), head=cfg(inventory=[2.0 ** exponent for exponent in (
        *range(-1074, -1010), -1018, -1007, -957, -921, -808, -789, -786, -776, -44, *range(40, 70), 1023)]))),
    "oracle-trace-float-spelled": line_case(1, compact(CFG).replace(b'"seed":1', b'"seed":1.50')),
    "oracle-trace-minus-zero": line_case(1, compact(CFG).replace(b'"seed":1', b'"seed":-0')),
    "oracle-trace-constants": oracle_case(trace(step(), head=compact(CFG).replace(b'"seed":1', b'"seed":[NaN,Infinity,-Infinity]'))),
    "oracle-trace-infinite": line_case(1, compact(CFG).replace(b'"seed":1', b'"seed":1e999')),
    "oracle-trace-big-integer": oracle_case(trace(step(), head=compact(CFG).replace(b'"seed":1', b'"seed":-' + b"9" * 4300))),
    "oracle-trace-too-big-integer": line_case(1, compact(CFG).replace(b'"seed":1', b'"seed":' + b"9" * 4301)),
    "oracle-trace-surrogate": line_case(1, compact(CFG).replace(b'"src":"s"', b'"src":"s\\ud800"')),
    "oracle-trace-surrogates": line_case(1, compact(CFG).replace(b'"src":"s"', b'"src":"\\udc00\\ud800\\ud800\\udc00"')),
    "oracle-trace-repeated-key": line_case(1, compact(CFG).replace(b'"seed":1', b'"seed":1,"seed":1')),
    "oracle-trace-cfg-keys": line_case(1, {"k": "cfg", "v'": 1}),
    "oracle-trace-cfg-empty": line_case(1, {}),
    "oracle-trace-cfg-key-order": line_case(1, dict({"v": "vm-trace/1"}, **CFG)),
    "oracle-trace-cfg-extra-key": line_case(1, cfg(x=1)),
    "oracle-trace-cfg-kind": line_case(1, cfg(k="in")),
    "oracle-trace-cfg-version": line_case(1, cfg(v=["vm-trace/1"])),
    "oracle-trace-input-prefix": line_case(2, {"k": "in", "op": "digit", "t": 0}),
    "oracle-trace-input-short": line_case(2, {"k": "in", "t": 0}),
    "oracle-trace-input-kind": line_case(2, dict(entry(), k="vw")),
    "oracle-trace-input-kind-list-op": line_case(2, dict(entry(), k="vw", op=["x"])),
    "oracle-trace-input-op-list": line_case(2, dict(entry(), op=["digit"])),
    "oracle-trace-input-op-dict": line_case(2, dict(entry(), op={})),
    "oracle-trace-input-op-number": line_case(2, dict(entry(), op=1.5)),
    "oracle-trace-input-op-unknown": line_case(2, dict(entry(), op="it's")),
    "oracle-trace-input-keys": line_case(2, {"k": "in", "t": 0, "op": "digit"}),
    "oracle-trace-input-more-keys": line_case(2, dict(entry(), x=1)),
    "oracle-trace-input-time-negative": line_case(2, entry(-1)),
    "oracle-trace-input-time-float": line_case(2, entry(0.0)),
    "oracle-trace-input-time-bool": line_case(2, entry(True)),
    "oracle-trace-input-time-null": line_case(2, entry(None)),
    "oracle-trace-every-op": oracle_case(trace(*(step(index, op=name, **{key: 1 for key in keys}) for index, (name, keys) in enumerate((
        ("digit", ["d"]), ("backspace", []), ("submit", []), ("scan", ["text"]), ("choose", ["size"]), ("cancel", []), ("dismiss", ["intent"]),
        ("dismiss_report", []), ("ack_opened", []), ("lang", ["lang"]), ("tick", ["adv_ms"]), ("set_codes_offline", []),
        ("fail", ["port", "count", "err"])))))),
    "oracle-trace-fail-key-order": line_case(2, {"k": "in", "t": 0, "op": "fail", "count": 1, "port": 1, "err": 1}),
    "oracle-trace-fail-fewer-keys": line_case(2, {"k": "in", "t": 0, "op": "fail", "port": 1, "count": 1}),
    "oracle-trace-big-time": oracle_case(trace(step(10 ** 30, effects=[effect(10 ** 30)]))),
    "oracle-trace-every-port": oracle_case(trace(step(effects=[effect(port=name) for name in (
        "opener.open", "store.save", "store.load", "audit.append", "codes.role_of", "coils.read", "volume.free_mb", "sync.note")]))),
    "oracle-trace-effect-port": oracle_case(trace(step(effects=[effect(port="x")]))),
    "oracle-trace-effect-port-list": oracle_case(trace(step(effects=[effect(port=["opener.open"])]))),
    "oracle-trace-effect-prefix": oracle_case(trace(step(effects=[{"k": "fx", "port": "x"}]))),
    "oracle-trace-effect-time": oracle_case(trace(step(effects=[effect(1)]))),
    "oracle-trace-effect-time-float": oracle_case(trace(step(1, effects=[effect(1.0), effect(True)]))),
    "oracle-trace-effect-time-nan": oracle_case(trace(step(0, effects=[b'{"k":"fx","t":NaN,"port":"opener.open"}']))),
    "oracle-trace-effect-time-string": oracle_case(trace(step(1, effects=[effect("1")]))),
    "oracle-trace-effect-not-compact": oracle_case(trace(step(effects=[b'{"k":"fx" ,"t":0}']))),
    "oracle-trace-effect-other-kind": oracle_case(trace(step(effects=[b'{"k":"fx","k":"in","t":0,"port":"opener.open"}']))),
    "oracle-trace-effect-spaced": oracle_case(trace(step(effects=[b'{ "k":"fx"}']))),
    "oracle-trace-no-view": oracle_case(cut(4)),
    "oracle-trace-no-view-effects": oracle_case(cut(6)),
    "oracle-trace-no-view-input": oracle_case(cut(3, entry(), entry())),
    "oracle-trace-view-time": line_case(3, view(1)),
    "oracle-trace-view-time-zeros": line_case(3, b'{"k":"vw","t":00,"s":{}}'),
    "oracle-trace-view-time-empty": line_case(3, b'{"k":"vw","t":,"s":{}}'),
    "oracle-trace-view-time-many-digits": line_case(3, b'{"k":"vw","t":' + b"0" * 4301 + b',"s":{}}'),
    "oracle-trace-view-time-many-digits-odd": line_case(3, b'{"k":"vw","t":' + b"0" * 4301 + b',"s":{}'),
    "oracle-trace-view-empty-state": oracle_case(trace([entry(), b'{"k":"vw","t":0,"s":{}}'])),
    "oracle-trace-view-half-state": line_case(3, b'{"k":"vw","t":0,"s":{}'),
    "oracle-trace-view-list": line_case(3, view(0, [1])),
    "oracle-trace-view-not-json": line_case(3, b'{"k":"vw","t":0,"s":{"a"}}'),
    "oracle-trace-view-bad-utf8": line_case(3, b'{"k":"vw","t":0,"s":{"a":"\xc3"}}'),
    "oracle-trace-view-two-objects": line_case(3, b'{"k":"vw","t":0,"s":{},"x":{}}'),
    "oracle-trace-view-loose-state": oracle_case(trace([entry(), b'{"k":"vw","t":0,"s":{ "a": NaN, "a": "\\ud800", "n": 1E2 }}'])),
    "oracle-trace-view-unsettled": line_case(3, no_settle()),
    "oracle-trace-view-missing": oracle_case(cut(3, entry(), view(), view())),
    "oracle-replay-unsettled": oracle_case(ONE, cut(4, effect(5, locker=3), no_settle(5))),
    "oracle-replay-unsettled-first": oracle_case(ONE, cut(2, no_settle())),
    "oracle-replay-unsettled-other-input": oracle_case(ONE, cut(1, entry(3, "cancel"), no_settle(3))),
    "oracle-replay-unsettled-time": oracle_case(ONE, cut(2, no_settle(1))),
    "oracle-replay-unsettled-spaced": oracle_case(ONE, cut(2, b'{"k":"ns","t": 0}')),
    "oracle-replay-records-after": oracle_case(ONE, cut(2, no_settle(), entry(), view())),
    "oracle-replay-unsettled-extra-step": oracle_case(ONE, ONE + compact(entry(9)) + b"\n" + compact(no_settle(9)) + b"\n"),
    "oracle-replay-odd": oracle_case(ONE, b"x\n"),
    "oracle-replay-empty": oracle_case(ONE, b""),
    "oracle-replay-cfg": replay_case(1, cfg(seed=12)),
    "oracle-replay-cfg-longer": replay_case(1, cfg(offline_age_ms="null")),
    "oracle-replay-input": replay_case(2, entry(d=2)),
    "oracle-replay-input-longer": replay_case(2, entry(d=12)),
    "oracle-replay-view": replay_case(3, view(0, {"screen": "pad", "entered": 2})),
    "oracle-replay-view-key-order": replay_case(3, view(0, {"entered": 1, "screen": "pad"})),
    "oracle-replay-effect": replay_case(5, effect(5, locker=4)),
    "oracle-replay-effect-port": replay_case(6, effect(5, "sync.note", n=7)),
    "oracle-replay-fewer-effects": oracle_case(ONE, cut(5, view(5, {"screen": "menu", "n": 12}), entry(9), view(9))),
    "oracle-replay-more-effects": oracle_case(ONE, trace(step(effects=[effect()]))),
    "oracle-replay-prefix-of-effects": oracle_case(trace(step(effects=[effect()])), trace(step(effects=[effect(), effect()]))),
    "oracle-replay-fewer-steps": oracle_case(ONE, cut(3)),
    "oracle-replay-no-steps": oracle_case(ONE, cut(1)),
    "oracle-replay-more-steps": oracle_case(ONE, ONE + compact(entry(9)) + b"\n" + compact(view(9)) + b"\n"),
    "oracle-replay-multibyte": oracle_case(trace(step(state={"a": "éé"})), trace(step(state={"a": "éè"}))),
    "oracle-table-empty": table_case(""),
    "oracle-table-missing": oracle_case(inputs={"normalise": "nowhere"}),
    "oracle-table-toml-error": table_case("x = \n"),
    "oracle-table-big-integer": table_case("x = " + "1" * 4301 + "\n"),
    "oracle-table-extra-key": table_case("x = 1\n"),
    "oracle-table-row-table": table_case("[row]\n"),
    "oracle-table-row-number": table_case("row = [1]\n"),
    "oracle-table-kind-missing": table_case(row(kind="x", field='"n"').replace('kind = "x"\n', "")),
    "oracle-table-kind-unknown": table_case(row("drop", field='"n"')),
    "oracle-table-kind-list": table_case("[[row]]\nkind = []\n"),
    "oracle-table-kind-table": table_case("[[row]]\nkind = {}\n"),
    "oracle-table-kind-number": table_case("[[row]]\nkind = 1\n"),
    "oracle-table-other-key": table_case(row("drop-fx", field='"n"')),
    "oracle-table-more-keys": table_case(row(field='"n"', to="5")),
    "oracle-table-id-empty": table_case(row(ident="", decision="", field='"n"')),
    "oracle-table-decision-number": table_case(row(field='"n"', decision="1").replace('"1"', "1")),
    "oracle-table-reason-empty": table_case(row(field='""', reason="", ident="-")),
    "oracle-table-id-odd": table_case(row(ident="a b", field='""')),
    "oracle-table-decision-odd": table_case(DROP_N + row(decision="-", field="1")),
    "oracle-table-field-empty": table_case(row(field='""')),
    "oracle-table-field-number": table_case(row("round-field", field="1", to="1")),
    "oracle-table-port-unknown": table_case(row("drop-fx", port='"x"')),
    "oracle-table-port-list": table_case(row("drop-fx", port='["sync.note"]')),
    "oracle-table-to-one": table_case(row("round-field", field='"n"', to="1")),
    "oracle-table-to-bool": table_case(row("round-field", field='"n"', to="true")),
    "oracle-table-to-over": table_case(row("round-field", field='"n"', to="2147483649")),
    "oracle-table-repeated-id": table_case(DROP_N + DROP_N),
    "oracle-table-repeated-field": table_case(DROP_N + row(ident="r2", field='"n"')),
    "oracle-table-repeated-port": table_case(row("drop-fx", port='"sync.note"') + row("drop-fx", "r2", port='"sync.note"')),
    "oracle-table-repeated-round": table_case(ROUND_N + row("round-field", "r2", field='"n"', to="5")),
    "oracle-table-late-error": table_case(DROP_N + DROP_N + row("x")),
    "oracle-drop-field": table_case(DROP_N, replay=ONE.replace(b'"n":12', b'"n":99').replace(b'"n":7', b'"n":8')),
    "oracle-drop-field-other": table_case(DROP_N, replay=ONE.replace(b'"menu","n":12', b'"list","n":1')),
    "oracle-drop-field-absent": table_case(row(field='"zz"'), replay=ONE.replace(b'"menu","n":12', b'"list","n":12')),
    "oracle-drop-field-kind": table_case(row(field='"k"'), replay=ONE.replace(b'"locker":3', b'"locker":4')),
    "oracle-drop-field-missing-side": state_case(DROP_N, '{"a":1}', '{"n":[],"a":1}'),
    "oracle-drop-nested": state_case(DROP_N, '{"a":[{"n":1,"b":{"n":2}}]}', '{"a":[{"b":{}}]}'),
    "oracle-drop-respelled": state_case(DROP_N, '{ "a" : 1.50, "b":"\\u00e9", "a":[2e0] }', '{"a":[2.0],"b":"é"}'),
    "oracle-drop-constants": state_case(DROP_N, '{"a":[NaN,Infinity,-Infinity,1e999,-1E999]}', '{"a":[NaN,Infinity,-Infinity,Infinity,-Infinity]}'),
    "oracle-drop-surrogate": state_case(DROP_N, '{"a":"é\\udfff"}', '{"a":1}'),
    "oracle-drop-surrogates-right": state_case(DROP_N, '{"a":1}', '{"a":"\\ud800\\ud801"}'),
    "oracle-drop-surrogate-dropped": state_case(DROP_N, '{"n":"\\ud800"}', "{}"),
    "oracle-drop-surrogate-no-table": state_case("", '{"a":"\\ud800"}', '{"a":"\\ud801"}'),
    "oracle-round": state_case(ROUND_N, '{"n":11,"m":{"n":-11}}', '{"n":20,"m":{"n":-19}}'),
    "oracle-round-differs": state_case(ROUND_N, '{"n":20}', '{"n":21}'),
    "oracle-round-zero": state_case(ROUND_N, '{"n":0,"a":[{"n":-9}]}', '{"n":-5,"a":[{"n":0}]}'),
    "oracle-round-other-types": state_case(ROUND_N, '{"n":[{"n":1}]}', '{"n":[{"n":10}]}'),
    "oracle-round-float": state_case(ROUND_N, '{"n":11.0}', '{"n":12.0}'),
    "oracle-round-bool": state_case(ROUND_N, '{"n":true}', '{"n":1}'),
    "oracle-round-huge": state_case(row("round-field", field='"n"', to="2147483648"), '{"n":%d}' % 10 ** 40, '{"n":%d}' % (10 ** 40 + 5)),
    "oracle-round-huge-negative": state_case(row("round-field", field='"n"', to="7"), '{"n":-%d}' % 10 ** 40, '{"n":-%d}' % (10 ** 40 + 1)),
    "oracle-round-at-64-bits": state_case(ROUND_N, '{"n":%d}' % (2 ** 63 - 1), '{"n":%d}' % (-2 ** 63)),
    "oracle-round-too-many-digits": state_case(ROUND_N, '{"n":' + "9" * 4300 + "}", '{"n":1}'),
    "oracle-round-most-digits": state_case(ROUND_N, '{"n":-' + "9" * 4300 + "}", '{"n":-' + "9" * 4299 + "1}"),
    "oracle-round-and-drop": state_case(DROP_N + row("round-field", "r2", field='"n"', to="10"), '{"n":11}', '{"n":12}'),
    "oracle-round-effect": state_case(ROUND_N, "{}", "{}", ([effect(n=1)], [effect(n=2)])),
    "oracle-round-time": state_case(row("round-field", field='"t"', to="10"), "{}", "{}", ([effect(n=1)], [effect(n=1)])),
    "oracle-drop-effects": state_case(row("drop-fx", port='"sync.note"'), "{}", "{}", ([effect(port="sync.note")], [effect(port="sync.note", n=1)] * 2)),
    "oracle-drop-effects-other": state_case(row("drop-fx", port='"sync.note"'), "{}", "{}", ([effect(port="sync.note")], [effect()])),
    "oracle-drop-effects-line": state_case(row("drop-fx", port='"sync.note"'), '{"a":1}', '{"a":2}', ([effect(port="sync.note")] * 3, [])),
    "oracle-excluded": oracle_case(TWO, {"two": TWO["two"]}, excluded=exclusion(), policy=POLICY + "excluded_max = 1\n"),
    "oracle-excluded-grew": oracle_case(TWO, {}, excluded=exclusion() + exclusion("two")),
    "oracle-excluded-empty": oracle_case(excluded=""),
    "oracle-excluded-missing": oracle_case(inputs={"excluded": "nowhere"}),
    "oracle-excluded-toml-error": oracle_case(excluded="x = \n"),
    "oracle-excluded-extra-key": oracle_case(excluded=exclusion() + "[x]\n"),
    "oracle-excluded-table": oracle_case(excluded="[exclude]\n"),
    "oracle-excluded-number": oracle_case(excluded="exclude = [1]\n"),
    "oracle-excluded-missing-key": oracle_case(excluded=exclusion(reason=None)),
    "oracle-excluded-id-empty": oracle_case(excluded=exclusion("")),
    "oracle-excluded-id-odd": oracle_case(excluded=exclusion("o'ne")),
    "oracle-excluded-id-repeated": oracle_case(excluded=exclusion() + exclusion(reason='""')),
    "oracle-excluded-reason-empty": oracle_case(excluded=exclusion(reason='""', decision="1")),
    "oracle-excluded-decision-number": oracle_case(excluded=exclusion() + exclusion("two", decision="1")),
    "oracle-excluded-decision-odd": oracle_case(excluded=exclusion(decision='"a b"')),
    "oracle-excluded-unknown": oracle_case(results={}, excluded="".join(exclusion(name) for name in ("z", "y", "one", "x", "w"))),
}
# tomllib's frames: every file is read one frame deeper than TASK.toml by `contract`.
CASES.update(depth_cases("oracle-task-depth", lambda text: oracle_case(task=TASK + text), (("a1", 493), ("as", 493), ("t", 328))))
CASES.update(depth_cases("oracle-policy-depth", lambda text: oracle_case(policy=text), (("a1", 493), ("as", 493), ("t", 328))))
CASES.update(depth_cases("oracle-manifest-depth", lambda text: oracle_case(manifest=text), (("a1", 493), ("as", 493), ("t", 328))))
CASES.update(depth_cases("oracle-table-depth", lambda text: oracle_case(normalise=text), (("a1", 493), ("as", 493), ("t", 328))))
CASES.update(depth_cases("oracle-excluded-depth", lambda text: oracle_case(excluded=text), (("a1", 493), ("as", 493), ("t", 328))))


def nested_state(depth, leaf):
    text = '{"x":' + "[" * depth + leaf + "]" * depth + "}"
    return state_case(DROP_N, text, text)


# The recursion limit of the walk that applies the normalisation table (one Python frame per level), and of the JSON reader.
CASES.update({"oracle-walk-nested-%d" % depth: nested_state(depth, "1") for depth in (988, 989)})
CASES.update({"oracle-walk-nested-%s" % name: nested_state(988, leaf) for name, leaf in (
    ("empty", "{}"), ("dropped", '{"n":1}'), ("kept", '{"a":1}'), ("string", '"n"'))})
CASES.update({"oracle-trace-nested-%d" % depth: oracle_case(trace(step(), head=compact(CFG).replace(
    b'"inventory":{}', b'"inventory":' + b"[" * depth + b"]" * depth))) for depth in (9996, 9997)})
CASES.update({"oracle-trace-nested-%d-constant" % depth: oracle_case(trace(step(), head=compact(CFG).replace(
    b'"inventory":{}', b'"inventory":' + b"[" * depth + b"NaN" + b"]" * depth))) for depth in (9995, 9996)})
# The reader of a trace calls a Python function for every object, which leaves objects two levels less than lists.
CASES.update({"oracle-trace-objects-%d" % depth: oracle_case(trace(step(), head=compact(CFG).replace(
    b'"inventory":{}', b'"inventory":' + b'{"a":' * depth + b"1" + b"}" * depth))) for depth in (9994, 9995)})
CASES.update({"oracle-trace-view-objects-%d" % depth: oracle_case(trace([entry(), b'{"k":"vw","t":0,"s":' + b'{"a":' * depth + b"{}" + b"}" * depth + b"}"]))
              for depth in (9994, 9995)})
