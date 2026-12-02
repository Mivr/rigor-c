"""compare.py GRADE_DIR BXL_OUT: the judgements of grade.bxl against those of the Python graph engine, gate by gate.

The judges' own words are compared, before the Python driver applies the baselines. Left out: times, action counts, target counts."""
import glob
import json
import os
import sys

GATES = ["build", "tests-release", "tests-san", "tests-msan", "tests-tsan", "structure", "mode-divergence", "applicability", "semantic-suppressions", "symbols"]
OF_THE_DRIVER = {"seconds", "executed_actions", "cached_actions", "facts_targets", "android_facts_targets", "stderr_tail", "table"}
MODES = ("release", "san", "msan", "tsan")


def load(path):
    try:
        with open(path) as file:
            return json.load(file)
    except (OSError, ValueError):
        return None


def stripped(value, gate):
    if value is None:
        return None
    metadata = {key: item for key, item in value.get("metadata", {}).items() if key not in OF_THE_DRIVER}
    if gate == "build":
        metadata = {key: {name: part for name, part in item.items() if name not in OF_THE_DRIVER} if key in MODES and isinstance(item, dict) else item for key, item in metadata.items()}
    if gate == "mode-divergence":
        metadata = {key: item for key, item in metadata.items() if not (key in MODES and isinstance(item, dict))}
    if gate == "structure":
        metadata.pop("exit_code", None)
    return {"status": value["status"], "findings": value["findings"], "metadata": metadata}


def python_result(work, gate):
    result = load(os.path.join(work, "results", gate + ".json"))
    pattern = "tree/buck-out/v2/art/project/*/grade/*/gate-judges/__j_%s__/judgement.json" % gate.replace("-", "_")
    raw = [load(path) for path in glob.glob(os.path.join(glob.escape(work), pattern))]
    if result is not None and len(raw) == 1 and raw[0].get("outcome") == "result":
        result = raw[0].get("result", raw[0])
    return stripped(result, gate)


def compare(work, out):
    document = load(out) or {"judged": {}}
    same, different = [], []
    for gate in GATES:
        old, new, log = python_result(work, gate), None, ""
        if gate in document["judged"]:
            path, log_path = document["judged"][gate]
            new = stripped(load(os.path.join(work, "tree", path)), gate)
            with open(os.path.join(work, "tree", log_path)) as file:
                log = file.read()
        if old == new:
            same.append(gate)
        else:
            different.append((gate, old, new, log))
    return same, different


if __name__ == "__main__":
    same, different = compare(sys.argv[1], sys.argv[2])
    print("same", len(same), *same)
    for gate, old, new, log in different:
        print("DIFFERENT", gate, "\n  python", json.dumps(old)[:700], "\n  bxl   ", json.dumps(new)[:700], "\n  log", log[-400:])
    sys.exit(bool(different))
