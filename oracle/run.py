#!/usr/bin/env python3
"""The oracle test: rigor-c against the golden judge cases of c-rigor-gate (oracle/judges, from oracle/GATE_COMMIT).

    python3 -I oracle/run.py --rigor BIN [--report FILE] [--work DIR] [--plain-only] [--gates G,...] [--cases DIR]

Every case (`judges/<case>/manifests/<gate>.json`) runs as `BIN judge GATE --inputs M --root CASE --out R`. `--rigor`
is split like a shell word list, so `--rigor "python3 -I /g/gate/rigor"` times the Python gate over the same cases.

* A gate the binary implements must give, for every one of its cases, the expected result file byte for byte (and the
  expected outputs), and exit 0 for PASS or 1 for FAIL. It runs twice: in a plain environment, and in a hostile one
  (another working directory, time zone, locale, HOME, TMPDIR and stray variables), as R3 of test_judges.py does.
* A gate it does not implement must refuse: exit 3 and no result file. Its cases are listed as pending.
* A gate that refuses some cases and judges others is a failure.
* oracle/IMPLEMENTED lists the gates rigor-c implements, one per line. A listed gate that refuses its cases is a failure,
  so a judge that regresses to refusing cannot pass as pending.

Prints the report (and writes it to --report): implemented and pending gates with their case counts, every
mismatch, and the wall time of the runs. Exit 0 when nothing mismatched, 1 otherwise.
"""

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
NOT_IMPLEMENTED = 3


class Case:
    def __init__(self, root, gate):
        self.root, self.gate = root, gate
        self.name = "%s/%s" % (os.path.basename(root), gate)
        self.manifest = os.path.join(root, "manifests", gate + ".json")
        with open(os.path.join(root, "expected", gate + ".json"), "rb") as handle:
            self.expected = handle.read()
        self.status = json.loads(self.expected)["status"]
        prefix = gate + "."
        outputs = os.path.join(root, "outputs")
        names = sorted(os.listdir(outputs)) if os.path.isdir(outputs) else []
        self.outputs = {name[len(prefix):]: os.path.join(outputs, name) for name in names if name.startswith(prefix)}


def cases(directory):
    found = []
    for case in sorted(os.listdir(directory)):
        manifests = os.path.join(directory, case, "manifests")
        for name in sorted(os.listdir(manifests)):
            if name.endswith(".json"):
                found.append(Case(os.path.join(directory, case), name[:-len(".json")]))
    return found


def environments(work):
    """(name, working directory, environment) of the plain and the hostile run."""
    plain = os.path.join(work, "plain")
    hostile = os.path.join(work, "hostile")
    os.makedirs(plain, exist_ok=True)
    os.makedirs(os.path.join(hostile, "manifests"), exist_ok=True)
    with open(os.path.join(hostile, "manifests", "build.json"), "w", encoding="utf-8") as handle:
        handle.write('{"gate":"build","inputs":{},"schema":1}\n')
    path = os.environ.get("PATH", "/usr/bin:/bin")
    junk = {"PATH": path, "TZ": "Pacific/Chatham", "LC_ALL": "tr_TR.UTF-8", "LANG": "tr_TR.UTF-8",
            "HOME": "/nonexistent", "TMPDIR": "/nonexistent", "SOURCE_DATE_EPOCH": "1", "PYTHONHASHSEED": "1",
            "BUCK2_RE_INSTANCE": "x", "RIGOR_GATE": "1", "PWD": "/", "MALLOC_PERTURB_": "165"}
    return [("plain", plain, {"PATH": path, "TZ": "UTC", "LANG": "C"}), ("hostile", hostile, junk)]


def run_case(command, case, out, environment):
    name, cwd, env = environment
    for path in [out] + ["%s.%s" % (out, output) for output in case.outputs]:
        if os.path.exists(path):
            os.unlink(path)
    argv = command + ["judge", case.gate, "--inputs", case.manifest, "--root", case.root, "--out", out]
    for output in sorted(case.outputs):
        argv += ["--output", "%s=%s.%s" % (output, out, output)]
    done = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, timeout=300)
    return done


def check(case, out, done):
    """The problems of one run (empty when it matched), or None when the binary refused the gate."""
    if done.returncode == NOT_IMPLEMENTED:
        return None if not os.path.exists(out) else ["refused but left a result file"]
    problems = []
    wanted = 0 if case.status == "PASS" else 1
    if done.returncode != wanted:
        problems.append("exit %d, expected %d: %s" % (done.returncode, wanted, done.stderr.decode(errors="replace")))
    if not os.path.exists(out):
        return problems + ["no result file"]
    with open(out, "rb") as handle:
        got = handle.read()
    if got != case.expected:
        problems.append("result differs:\n  got      %r\n  expected %r" % (got, case.expected))
    for name, path in sorted(case.outputs.items()):
        with open(path, "rb") as expected, open("%s.%s" % (out, name), "rb") as made:
            if made.read() != expected.read():
                problems.append("output %s differs" % name)
    return problems


def judge_all(command, found, work, runs):
    """{gate: {"implemented": [case names], "pending": [...], "problems": [(case, run, text)]}} and the seconds."""
    by_gate = {}
    started = time.monotonic()
    for index, case in enumerate(found):
        entry = by_gate.setdefault(case.gate, {"implemented": set(), "pending": set(), "problems": []})
        for environment in runs:
            out = os.path.join(work, "%03d-%s.json" % (index, case.gate))
            problems = check(case, out, run_case(command, case, out, environment))
            if problems is None:
                entry["pending"].add(case.name)
            else:
                entry["implemented"].add(case.name)
                entry["problems"] += [(case.name, environment[0], text) for text in problems]
    return by_gate, time.monotonic() - started


def listed_gates(path):
    with open(path, encoding="utf-8") as handle:
        return sorted({line.strip() for line in handle if line.strip()})


def unmet_claims(by_gate, listed, filtered):
    """Lines for the gates oracle/IMPLEMENTED lists that were refused, or that have no golden case."""
    lines = []
    for gate in listed:
        if gate in by_gate and not by_gate[gate]["implemented"]:
            lines.append("  %-22s REFUSED  listed in oracle/IMPLEMENTED, but every case was refused" % gate)
        elif gate not in by_gate and not filtered:
            lines.append("  %-22s UNKNOWN  listed in oracle/IMPLEMENTED, but no golden case has it" % gate)
    return lines


def report(by_gate, seconds, runs, commit, claims):
    lines = ["rigor-c oracle: golden judge cases of c-rigor-gate %s" % commit, ""]
    implemented = sorted(gate for gate, entry in by_gate.items() if entry["implemented"])
    pending = sorted(gate for gate, entry in by_gate.items() if not entry["implemented"])
    failures = len(claims)
    if claims:
        lines += ["gates claimed but not judged (%d):" % len(claims)] + claims
    lines.append("implemented gates (%d of %d):" % (len(implemented), len(by_gate)))
    for gate in implemented:
        entry = by_gate[gate]
        mixed = sorted(entry["pending"])
        state = "MISMATCH" if entry["problems"] or mixed else "ok"
        failures += len(entry["problems"]) + len(mixed)
        lines.append("  %-22s %-8s %d cases x %d runs" % (gate, state, len(entry["implemented"]), len(runs)))
        lines += ["    %s [%s]: %s" % problem for problem in entry["problems"]]
        lines += ["    %s: refused, although other cases of the gate were judged" % name for name in mixed]
    lines.append("pending gates (%d): %s" % (len(pending), " ".join(pending) or "none"))
    cases_run = sum(len(by_gate[gate]["implemented"]) for gate in implemented)
    lines.append("")
    lines.append("%d judged cases, %d mismatches, %d runs in %.3f s (all %d cases, pending ones refused)" % (
        cases_run, failures, sum(len(e["implemented"]) + len(e["pending"]) for e in by_gate.values()) * len(runs),
        seconds, sum(len(e["implemented"]) + len(e["pending"]) for e in by_gate.values())))
    return "\n".join(lines) + "\n", failures


def main(argv):
    parser = argparse.ArgumentParser(prog="oracle/run.py", allow_abbrev=False)
    parser.add_argument("--rigor", required=True, help="the rigor binary (or a command, split like shell words)")
    parser.add_argument("--report", help="also write the report here")
    parser.add_argument("--work", help="scratch directory (default: a new one next to --report, removed after)")
    parser.add_argument("--cases", default=os.path.join(HERE, "judges"))
    parser.add_argument("--implemented", default=os.path.join(HERE, "IMPLEMENTED"),
                        help="the gates that must be judged, one per line (empty or /dev/null: none)")
    parser.add_argument("--plain-only", action="store_true", help="skip the hostile run (timings)")
    parser.add_argument("--gates", help="only these gates, comma-separated (timings)")
    args = parser.parse_args(argv)
    command = shlex.split(args.rigor)
    command[0] = os.path.abspath(command[0]) if os.path.exists(command[0]) else command[0]
    base = os.path.dirname(os.path.abspath(args.report)) if args.report else os.getcwd()
    work = os.path.abspath(args.work) if args.work else tempfile.mkdtemp(prefix="oracle-", dir=base)
    try:
        runs = environments(work)[:1 if args.plain_only else 2]
        found = cases(os.path.abspath(args.cases))
        if args.gates:
            found = [case for case in found if case.gate in args.gates.split(",")]
        by_gate, seconds = judge_all(command, found, work, runs)
    finally:
        if not args.work:
            shutil.rmtree(work, ignore_errors=True)
    with open(os.path.join(HERE, "GATE_COMMIT"), encoding="utf-8") as handle:
        claims = unmet_claims(by_gate, listed_gates(args.implemented), bool(args.gates))
        text, failures = report(by_gate, seconds, runs, handle.read().strip(), claims)
    sys.stdout.write(text)
    if args.report:
        with open(args.report, "w", encoding="utf-8") as handle:
            handle.write(text)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
