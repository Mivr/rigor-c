#!/usr/bin/env python3
"""The functions of the Python gate that have no command line of their own, called as `tests/command/probe.c` calls the C ones.

    python3 -I probe.py GATE_DIR NAME --request FILE
"""

import argparse
import sys


def baselines_snapshot(request):
    from rigor_lib import baselines
    return (baselines.snapshot(request["product"], request["destination"]) or "").encode()


def baselines_apply(request):
    from rigor_lib import baselines, findings
    grade = argparse.Namespace(args=argparse.Namespace(baselines=request["baselines"], approvals=request["approvals"]),
                               product=argparse.Namespace(name=request["product"]), head=request["head"],
                               approvals_resolved=request["resolved"])
    given = request["result"]
    return baselines.apply(grade, findings.GateResult(given["gate"], given["findings"], given["metadata"])).to_json_bytes()


PROBES = {"baselines-snapshot": baselines_snapshot, "baselines-apply": baselines_apply}


def main(argv):
    sys.path.insert(0, argv[0])
    from rigor_lib import jsonio
    try:
        sys.stdout.buffer.write(PROBES[argv[1]](jsonio.strict_loads(jsonio.read_bytes(argv[3]))))
    except Exception as error:
        sys.stderr.write("rigor: internal error: %s: %s\n" % (type(error).__name__, error))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
