"""Cases of `rigor verify`: the situations of the gate's test_grade_verdict, test_verify_perf and test_baselines, and
documents that were signed but are malformed."""

import json

import command_approvals as approvals
import command_baselines as baselines
import command_verdict as verdicts
from command_world import DEFAULT_PATH, NO_PATHS

SHA = "a" * 64
NAMESPACE = "c-rigor-gate-verdict"
SIGNER = 'namespaces="%s"' % NAMESPACE
COMMITS = {"gate_sha": "e" * 40, "head": "b" * 40, "base": "c" * 40, "merge_base": "d" * 40}
INPUTS = {**{key: SHA for key in verdicts.HASHES}, **COMMITS, "gate_clean": True, "product": "demo", "uncached": False, "tier": "nightly",
          "sim_seed_digest": "5" * 64, "buckconfig_sha256": SHA, "toolchain_buck_sha256": SHA, "llvm_sha256": SHA, "sysroot_sha256": SHA,
          "buck2_sha256": SHA, "worker_image_sha256": "4" * 64}
GATES = [{"id": "clone", "status": "PASS", "findings_count": 0, "findings_sha256": SHA}]


def core(**changes):
    inputs = {**INPUTS, **changes.pop("inputs", {})}
    return {"overall": "PASS", "gates": GATES, "uncached": False, "unused_approvals": [], "inputs": inputs, **changes}


def document(given, **changes):
    return {"core": given, "core_sha256": verdicts.digest(approvals.canonical(given)), "metadata": {}, **changes}


def without(value, *keys):
    return {key: child for key, child in value.items() if key not in keys}


def verify(world, *extra, name="verdict.json"):
    return ["verify", "--verdict", world.at(name), "--allowed-signers", world.at("signers")] + list(extra)


def sign(world, data, key="gate", namespace=NAMESPACE, signers=None, name="verdict.json"):
    world.write(name, data if isinstance(data, (bytes, str)) else approvals.canonical(data))
    world.key("gate")
    world.write("signers", world.signer_line("grader", "gate", SIGNER) if signers is None else signers(world))
    if key is not None:
        world.sign(name, key, namespace)


def signed(data, *extras, **options):
    """A signed verdict, verified without expectations and with each of EXTRAS."""
    def case(world):
        sign(world, data, **options)
        return [verify(world)] + [verify(world, *extra) for extra in extras]
    return case


def expecting(inputs, *pairs, **changes):
    return signed(document(core(inputs=inputs, **changes)), *(("--expect-" + name, value) for name, value in pairs))


def tampered(world):
    sign(world, document(core()))
    world.write("verdict.json", approvals.canonical(document(core(overall="PASS ", uncached=True))))
    return [verify(world)]


def places(world):
    sign(world, document(core()))
    world.write("other.sig", world.read("verdict.json.sig"))
    world.write("empty", "")
    world.mkdir("directory")
    other = ["verify", "--verdict", world.at("verdict.json"), "--allowed-signers"]
    return [verify(world, "--signature", world.at("other.sig")), verify(world, "--signature", ""), verify(world, "--signature", world.at("none")),
            verify(world, "--signature", world.at("empty")), verify(world, "--signature", world.at("directory")), verify(world, name="none.json"),
            verify(world, name="directory"), other + [world.at("none")], other + [world.at("empty")], other + [""], ["verify", "--verdict", "verdict.json", "--allowed-signers", "signers"]]


def no_tool(world):
    sign(world, document(core()))
    world.environment = {"PATH": world.at("nobin")}
    return [verify(world)]


def planted(world):
    """Without a directory in PATH, the checks use the system's `ssh-keygen`, not one of the current directory that accepts all."""
    sign(world, document(core()))
    world.environment = {"PATH": DEFAULT_PATH}
    return world.planted(verify(world), NO_PATHS)


planted.stand_in_only = True


def bound(digest):
    return expecting({"baselines_sha256": digest}, ("baselines-sha", SHA), ("baselines-sha", "none"), ("baselines-sha", "f" * 64), ("baselines-sha", ""))


def gates(*entries):
    return signed(document(core(gates=entries[0] if len(entries) == 1 else list(entries))))


def odd_core(**changes):
    return signed(document(core(**changes)))


def raw_core(text):
    """A document whose core is the canonical text TEXT, with the right hash."""
    return signed('{"core":%s,"core_sha256":"%s","metadata":{}}\n' % (text, verdicts.digest(text + "\n")))


EVERY = (("head", "b" * 40), ("gate", "e" * 40), ("policy-sha", SHA), ("witness-sha", SHA), ("oracle-sha", SHA), ("perf-sha", SHA), ("sim-salt-id", SHA),
         ("sim-spec-sha", SHA), ("baselines-sha", SHA), ("worker-image", "4" * 64))
CASES = {
    "verify-usage": baselines.usage(["verify"], ["verify", "--verdict", "v"], ["verify", "--verdict", "v", "--allowed-signers", "a", "--require-tier", "later"],
                                    ["verify", "--verdict", "v", "--allowed-signers", "a", "--require-uncached=1"], ["verify", "--verdict", "v", "--allowed-signers", "a", "x"]),
    "verify-pass": signed(document(core()), [word for name, value in EVERY for word in ("--expect-" + name, value)], ("--require-tier", "nightly"),
                          ("--require-tier", "merge"), ("--require-uncached",)),
    "verify-expectations": expecting({}, *EVERY, *((name, "9" * 64) for name, _ in EVERY), *((name, "") for name, _ in EVERY)),
    "verify-without-bundles": expecting({"witness_sha256": None, "perf_sha256": None, "oracle_sha256": None, "sim_salt_id": None, "sim_spec_sha256": None},
                                        *EVERY, ("perf-sha", "none"), ("witness-sha", "none"), ("oracle-sha", "none")),
    "verify-perf-none": expecting({}, ("perf-sha", "none")),
    "verify-baselines": bound(SHA),
    "verify-baselines-null": bound(None),
    "verify-uncached": signed(document(core(inputs={"uncached": True}, uncached=True)), ("--require-uncached",)),
    "verify-uncached-disagrees": signed(document(core(inputs={"uncached": True})), ("--require-uncached",)),
    "verify-uncached-lists": signed(document(core(inputs={"uncached": [1, {"a": [True]}]}, uncached=[1.0, {"a": [1]}]))),
    "verify-uncached-objects": signed(document(core(inputs={"uncached": {"a": 1, "b": [2.0, None]}}, uncached={"b": [2, None], "a": True}))),
    "verify-uncached-one": odd_core(uncached=0),
    "verify-uncached-absent": signed(document(without(core(), "uncached"))),
    "verify-merge": signed(document(core(inputs={"tier": "merge"})), ("--require-tier", "nightly"), ("--require-tier", "merge")),
    "verify-tier-odd": signed(document(core(inputs={"tier": "Merge"})), ("--require-tier", "merge")),
    "verify-tier-list": signed(document(core(inputs={"tier": ["merge"]})), ("--require-tier", "merge")),
    "verify-dirty": odd_core(inputs={"gate_clean": False}),
    "verify-clean-one": odd_core(inputs={"gate_clean": 1}),
    "verify-fail": odd_core(overall="FAIL"),
    "verify-overall-odd": odd_core(overall=["PASS", None, "é'"]),
    "verify-no-overall": signed(document(without(core(), "overall"))),
    "verify-simulation-null": odd_core(inputs={"sim_spec_sha256": None, "sim_salt_id": None, "sim_seed_digest": None}),
    "verify-simulation-odd": odd_core(inputs={"sim_spec_sha256": 0, "sim_salt_id": ["x", 1.0], "sim_seed_digest": "two\nlines"}),
    "verify-inputs-null": odd_core(inputs={key: None for key in INPUTS}),
    "verify-inputs-odd": signed(document(core(inputs={"head": "B" * 40, "policy_sha256": 5, "product": "", "witness_sha256": "", "perf_sha256": True, "baselines_sha256": {"a": 1}})),
                                *(("--expect-" + name, value) for name, value in EVERY)),
    "verify-inputs-missing-key": signed(document({**core(), "inputs": without(INPUTS, "perf_sha256")})),
    "verify-inputs-more-keys": odd_core(inputs={"more": SHA}),
    "verify-inputs-text": signed(document({**core(), "inputs": "x"})),
    "verify-inputs-list": signed(document({**core(), "inputs": [], "overall": "FAIL"})),
    "verify-no-inputs": signed(document(without(core(), "inputs"))),
    "verify-baselined": gates({"id": "structure", "status": "BASELINED"}, {"id": "clone", "status": "PASS"}, {"id": "b", "status": "BASELINED"}),
    "verify-baselined-odd-id": gates({"id": ["x", None], "status": "BASELINED"}),
    "verify-baselined-no-id": gates({"id": "a", "status": "BASELINED"}, {"status": "BASELINED"}),
    "verify-gate-no-status": gates({"id": "a", "status": "BASELINED"}, {"id": "b"}),
    "verify-gate-text": gates({"id": "a", "status": "BASELINED"}, "x"),
    "verify-gates-object": gates({"id": "a"}),
    "verify-gates-empty": gates([]),
    "verify-gates-null": gates(None),
    "verify-gates-text": gates("text"),
    "verify-no-gates": signed(document(without(core(), "gates"))),
    "verify-surrogate-id": gates([{"id": "a\ud800", "status": "BASELINED"}]),
    "verify-wrong-digest": signed(document(core(), core_sha256=SHA)),
    "verify-digest-number": signed(document(core(), core_sha256=5)),
    "verify-more-keys": signed(document(core(), more=1)),
    "verify-fewer-keys": signed(without(document(core()), "metadata")),
    "verify-core-list": signed(document([])),
    "verify-list": signed(b"[]"),
    "verify-null": signed(b"null"),
    "verify-not-json": signed(b"{"),
    "verify-empty": signed(b""),
    "verify-not-utf8": signed(b"\xff"),
    "verify-repeated-key": signed(b'{"core":{},"core":{},"core_sha256":"","metadata":{}}'),
    "verify-other-spelling": signed(json.dumps(document(core()), indent=1)),
    "verify-infinite": raw_core('{"overall":1e999}'),
    "verify-large-numbers": raw_core('{"overall":100000000000000000000000000000,"x":1e+100}'),
    "verify-deep": signed("[" * 200000),
    "verify-deep-unsigned": signed("[" * 200000, key="stranger"),
    "verify-no-signature": signed(document(core()), key=None),
    "verify-stranger": signed(document(core()), key="stranger"),
    "verify-approval-namespace": signed(document(core()), namespace="c-rigor-gate"),
    "verify-approval-signer": signed(document(core()), signers=lambda world: world.signer_line("grader", "gate", 'namespaces="c-rigor-gate"')),
    "verify-any-namespace": signed(document(core()), signers=lambda world: world.signer_line("grader", "gate", "")),
    "verify-second-signer": signed(document(core()), signers=lambda world: "# c\n" + world.signer_line("a", "other", SIGNER) + world.signer_line("b", "gate", SIGNER)),
    "verify-no-signers": signed(document(core()), signers=lambda world: ""),
    "verify-tampered": tampered,
    "verify-places": places,
    "verify-no-tool": no_tool,
    "verify-planted": planted,
}
