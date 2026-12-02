#!/usr/bin/env python3
"""Cases of the commands of `rigor` other than `judge`, recorded from the Python gate and replayed against rigor-c.

    python3 -I tests/command_cases.py record GATE_DIR [NAME...]    # run the Python gate, write tests/command_cases/
    python3 -I tests/command_cases.py run --rigor BIN [--probe BIN] [NAME...]    # replay against rigor-c

NAME is a group of cases, or the start of a case's name. The probe (tests/command/probe.c, `command-probe` beside BIN by
default) calls the functions that have no command line of their own.

A case is a function that makes a scratch world (`tests/command_world.py`: files, throwaway keys, a git repository) and
returns the command lines to run in it. Compared are the exit codes, stdout, stderr (the usage of the top command
aside, which lists the commands of each program), every file of the world afterwards (a signature by who made it), and,
with the stand-in `ssh-keygen`, every call of it: arguments, environment, standard input. Each case is replayed with the
stand-in and, where it can run, with the real `ssh-keygen`; the answers are the same.
"""

import json
import multiprocessing
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
import command_approvals  # noqa: E402  (a sibling module: python3 -I leaves the script's directory off sys.path)
import command_baselines  # noqa: E402
import command_bundles  # noqa: E402
import command_checks  # noqa: E402
import command_frozen  # noqa: E402
import command_gitfacts  # noqa: E402
import command_mutants  # noqa: E402
import command_ratchet  # noqa: E402
import command_verdict  # noqa: E402
import command_verify  # noqa: E402
import command_world  # noqa: E402
from command_world import World, python_program, ssh_keygen_works  # noqa: E402

WORKERS = min(4, os.cpu_count() or 1)
RECORDED = os.path.join(HERE, "command_cases")
GROUPS = {"approvals": command_approvals.CASES, "baselines": command_baselines.CASES, "ratchet": command_ratchet.CASES,
          "verdict": command_verdict.CASES, "verify": command_verify.CASES, "gitfacts": command_gitfacts.CASES,
          "frozen": command_frozen.CASES,
          "checks": command_checks.CASES, "bundles": command_bundles.CASES, "mutants": command_mutants.CASES}


def observe(program, case, signer):
    """What the case did with `program`: its runs, the files afterwards and the recorded calls."""
    scratch = tempfile.mkdtemp(prefix="command-")
    try:
        world = World(scratch, signer)
        commands = case(world)
        if os.path.exists(world.at("calls.log")):
            os.unlink(world.at("calls.log"))
        runs = [world.run(program, argv() if callable(argv) else argv) for argv in commands]
        return {"runs": runs, "calls": world.calls(), "files": world.files()}
    finally:
        for directory, names, _ in os.walk(scratch):
            for name in names:
                if not os.path.islink(os.path.join(directory, name)):
                    os.chmod(os.path.join(directory, name), 0o700)
        shutil.rmtree(scratch, ignore_errors=True)


def signers():
    scratch = tempfile.mkdtemp(prefix="command-")
    try:
        return ["stand-in", "real"] if ssh_keygen_works(scratch) else ["stand-in"]
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def is_chosen(group, name, wanted):
    return not wanted or group in wanted or name.startswith(tuple(wanted))


def selected(wanted):
    for group, cases in sorted(GROUPS.items()):
        chosen = {name: case for name, case in sorted(cases.items()) if is_chosen(group, name, wanted)}
        if chosen:
            yield group, chosen


def recorded(group):
    path = os.path.join(RECORDED, group + ".json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def comparable(outcome, signer):
    if signer == "stand-in":
        return outcome
    return {key: value for key, value in outcome.items() if key != "calls"}


def observe_job(job):
    program, group, name, signer = job
    return observe(program, GROUPS[group][name], signer)


def observed(program, group, names, chosen_signers):
    """{(name, signer): outcome} of the cases, several at a time."""
    jobs = [(program, group, name, signer) for name in names for signer in chosen_signers
            if (signer == "stand-in" or not getattr(GROUPS[group][name], "stand_in_only", False))
            and (os.geteuid() != 0 or not getattr(GROUPS[group][name], "never_as_root", False))]
    with multiprocessing.Pool(WORKERS) as pool:
        return {job[2:]: outcome for job, outcome in zip(jobs, pool.map(observe_job, jobs, chunksize=1))}


def record(gate_dir, wanted):
    program = python_program(gate_dir)
    os.makedirs(RECORDED, exist_ok=True)
    for group, cases in selected(wanted):
        outcomes = {name: outcome for name, outcome in recorded(group).items() if name in GROUPS[group]}
        seen = observed(program, group, cases, ["stand-in", "real"])
        outcomes.update({name: outcome for (name, signer), outcome in seen.items() if signer == "stand-in"})
        for (name, signer), outcome in seen.items():
            if comparable(outcome, "real") != comparable(outcomes[name], "real"):
                show_difference(name + ": the stand-in and ssh-keygen disagree", comparable(outcome, "real"), comparable(outcomes[name], "real"))
                return 1
        with open(os.path.join(RECORDED, group + ".json"), "w", encoding="utf-8") as handle:
            json.dump(outcomes, handle, indent=1, sort_keys=True)
            handle.write("\n")
    return 0


def parts(value, where=""):
    """(place, leaf) of every leaf of an outcome, so that only what differs is shown."""
    if isinstance(value, (dict, list)) and value:
        for key, child in value.items() if isinstance(value, dict) else enumerate(value):
            yield from parts(child, "%s/%s" % (where, key))
    else:
        yield where, value


def show_difference(name, expected, got):
    print("FAIL %s" % name, file=sys.stderr)
    wanted, found = dict(parts(expected)), dict(parts(got))
    for where in sorted(set(wanted) | set(found)):
        if wanted.get(where, "absent") != found.get(where, "absent"):
            print("  %s\n    got      %r\n    expected %r" % (where, found.get(where, "absent"), wanted.get(where, "absent")), file=sys.stderr)


def replay(rigor, wanted):
    failed, ran = 0, 0
    chosen_signers = signers()
    for group, cases in selected(wanted):
        expected = recorded(group)
        for name in sorted(set(cases) ^ {other for other in expected if is_chosen(group, other, wanted)}):
            print("FAIL %s is not recorded (or no longer defined)" % name, file=sys.stderr)
            failed += 1
        for (name, signer), outcome in observed([rigor], group, [name for name in cases if name in expected], chosen_signers).items():
            got, right = comparable(outcome, signer), comparable(expected[name], signer)
            ran += 1
            if got != right:
                failed += 1
                show_difference("%s (%s)" % (name, signer), right, got)
    print("command cases: %d runs with %s, %d failed" % (ran, " and ".join(chosen_signers), failed))
    return 1 if failed or not ran else 0


def main(argv):
    if argv[:1] == ["record"] and len(argv) > 1:
        return record(argv[1], argv[2:])
    if argv[:2] == ["run", "--rigor"] and len(argv) > 2:
        if argv[3:4] == ["--probe"] and len(argv) > 4:
            command_world.PROBE_PROGRAM = os.path.abspath(argv.pop(4))
            argv.pop(3)
        return replay(os.path.abspath(argv[2]), argv[3:])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
