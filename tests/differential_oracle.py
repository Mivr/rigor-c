"""Edge cases of the `oracle` gate (tests/differential.py).

`oracle_case` builds a case: the task contract, the plan of grade_oracle, the policy, the oracle bundle (`oracle.toml` and
the Rust traces, whose hashes and step counts are filled in), the results directory (the replayer's traces, by default the
same bytes) and optionally the normalisation table and the exclusions. A trace is a list of records (`cfg`, `step`), or
raw bytes. Each case below varies one thing.
"""

import hashlib
import json

from differential_fuzz import AUTHOR, TASK, depth_cases, nested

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
STEPS = 3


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


CASES = {}
