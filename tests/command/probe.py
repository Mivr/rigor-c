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


def verdict_inputs(request):
    from rigor_lib import grade_context, jsonio, verdict_inputs as library
    names = ("task", "product", "approvals", "allowed_signers", "human_signers", "sim_salt")
    args = argparse.Namespace(**{name: request[name] for name in names})
    grade_context.ORDER_FILE = request["order_file"]
    hashes = library.snapshot_inputs(args, request["work"])
    return jsonio.canonical_dumps({"hashes": hashes, **{name: getattr(args, name) for name in names + ("order_file", "baselines")}})


def verdict_grade(request):
    from rigor_lib import grade
    args = argparse.Namespace(uncached=request["uncached"], approvals=request["approvals"], order_file=request["order_file"],
                              verdict_out=request["out"], tier=request["tier"])
    g = argparse.Namespace(args=args, order_bytes=request["order"].encode("utf-8", "surrogatepass"), results=request["results"],
                           head=request["head"], approvals_resolved=request["resolved"], inputs=request["inputs"], gate_sha=request["gate_sha"],
                           gate_clean=request["gate_clean"], product=argparse.Namespace(name=request["product"]), tree=request["tree"])
    return grade.write_verdict(g)


def verdict_sign(request):
    from rigor_lib import grade
    grade.sign_verdict(request["path"], request["key"])


def bundle_snapshot(request):
    """One stack frame deeper than the other probes: as deep as in `rigor grade`, for the recursion limit of the TOML reader."""
    return start_grading(request)


def start_grading(request):
    from rigor_lib import verdict_inputs as library
    place = (request["source"], request["destination"])
    if request["kind"] == "oracle":
        return (library.snapshot_oracle(*place, request["product"]) or "").encode()
    _, digest = library.snapshot_perf(*place, request["product"], request["listed"]) if request["kind"] == "perf" else library.snapshot_witness(*place)
    return (digest or "").encode()


PROBES = {"baselines-snapshot": baselines_snapshot, "baselines-apply": baselines_apply, "verdict-inputs": verdict_inputs,
          "verdict-grade": verdict_grade, "verdict-sign": verdict_sign, "bundle-snapshot": bundle_snapshot}


def main(argv):
    sys.path.insert(0, argv[0])
    from rigor_lib import jsonio
    try:
        answer = PROBES[argv[1]](jsonio.strict_loads(jsonio.read_bytes(argv[3])))
        if isinstance(answer, int):
            return answer
        sys.stdout.buffer.write(answer or b"")
    except Exception as error:
        sys.stderr.write("rigor: internal error: %s: %s\n" % (type(error).__name__, error))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
