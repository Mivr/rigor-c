"""Random cases of `rigor verdict`, `rigor verify`, the snapshot of a grade's inputs and the verdict a grade writes."""

import json

import command_baselines as baselines
import command_random as common
import command_verdict as verdicts
import command_verify as verify

ODD = [value for value in common.VALUES if value == value] + ["PASS", "FAIL", "BASELINED", "NOT-RUN", "error", "info", "é\ud800", ["PASS"], [["a", "b"]]]
HEX = ("a" * 64, "a" * 63, "A" * 64, "a" * 40, "b" * 40 + "\n", "0" * 65)
GATES = ("clone", "assemble", "build", "sim", "a.b_c-d")


def changed(value, rng, chance):
    """VALUE with a few of its parts, at any depth, replaced, dropped or added."""
    if rng.random() < chance:
        return rng.choice(ODD + list(HEX))
    if isinstance(value, dict):
        kept = {key: changed(child, rng, chance) for key, child in value.items() if rng.random() >= chance}
        return {**kept, **({rng.choice(("a", "gate", "é", "findings")): rng.choice(ODD)} if rng.random() < chance else {})}
    if isinstance(value, list):
        return [changed(child, rng, chance) for child in value if rng.random() >= chance]
    return value


def spelled(value, rng):
    """The JSON bytes of VALUE, at times written oddly or damaged."""
    text = json.dumps(value, ensure_ascii=rng.random() < 0.98).replace("NaN", "1e999").replace("Infinity", "1e999")
    data = text.encode("utf-8", "surrogatepass")
    return common.mutate(data, rng) if rng.random() < 0.03 else data


def some_finding(rng):
    finding = {"rule": rng.choice(("r", "baselined", "a b", "é")), "severity": rng.choice(("error",) + ("info",) * 9)}
    for name in rng.sample(("target", "line", "message", "z"), rng.randrange(3)):
        finding[name] = rng.choice(ODD)
    return finding


def some_result(gate, rng, **metadata):
    return verdicts.result(gate, *(some_finding(rng) for _ in range(rng.choice((0, 0, 1, 2, 5)))), **metadata)


def changed_fields(fields, rng, chance):
    return {key: changed(value, rng, chance) for key, value in fields.items() if rng.random() >= chance}


def some_chance(rng):
    return rng.choice((0, 0, 0, 0.01, 0.03))


def verdict(world, rng):
    """`rigor verdict` over results with odd parts."""
    listed = rng.sample(GATES, rng.randint(0, len(GATES)))
    order = "".join(gate + "\n" for gate in listed).encode()
    world.write("order.txt", common.mutate(order, rng) if rng.random() < 0.15 else order)
    world.mkdir("results")
    for gate in GATES:
        if rng.random() < (0.9 if gate in listed else 0.1):
            world.write("results/%s.json" % gate, spelled(changed(some_result(gate, rng, seconds=rng.choice(ODD)), rng, some_chance(rng)), rng))
    if rng.random() < 0.1:
        world.write("verdict.json", "old")
    return [verdicts.verdict(world)]


def expectation(inputs, rng):
    name, key = rng.choice((("head", "head"), ("gate", "gate_sha"), ("policy-sha", "policy_sha256"), ("witness-sha", "witness_sha256"), ("perf-sha", "perf_sha256"),
                            ("oracle-sha", "oracle_sha256"), ("sim-salt-id", "sim_salt_id"), ("sim-spec-sha", "sim_spec_sha256"), ("baselines-sha", "baselines_sha256"),
                            ("worker-image", "worker_image_sha256")))
    known = inputs.get(key) if isinstance(inputs, dict) else None
    return ["--expect-" + name, rng.choice((known if isinstance(known, str) and "\x00" not in known and known.isascii() else "none",) * 40 + ("none", "", "x") + HEX)]


def verified(world, rng):
    """`rigor verify` over a signed verdict with odd parts."""
    inputs = {"tier": rng.choice(("merge", "nightly")), "uncached": rng.random() < 0.8}
    inputs.update({key: None for key in verdicts.HASHES if rng.random() < 0.1})
    gates = [{"id": gate, "status": rng.choice(("PASS", "PASS", "BASELINED")), "findings_count": 0, "findings_sha256": verify.SHA} for gate in GATES[:rng.randrange(5)]]
    core = verify.core(inputs=inputs, uncached=inputs["uncached"], gates=gates, overall=rng.choice(("PASS",) * 8 + ("FAIL",)))
    core = changed(core, rng, some_chance(rng))
    document = verify.document(core)
    document = changed(document, rng, 0.05) if rng.random() < 0.1 else document
    text = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True).replace("NaN", "1e999").replace("Infinity", "1e999") + "\n"
    data = common.mutate(text.encode(), rng) if rng.random() < 0.08 else text.encode()
    verify.sign(world, data, key=rng.choice(("gate",) * 12 + ("stranger", None)), namespace=rng.choice((verify.NAMESPACE,) * 12 + ("other",)))
    if rng.random() < 0.05:
        world.write("verdict.json", common.mutate(data, rng))
    known = core.get("inputs") if isinstance(core, dict) else None
    extras = [[word for _ in range(rng.randrange(4)) for word in expectation(known, rng)] for _ in range(3)]
    extras[1] += ["--require-tier", rng.choice(("merge", "nightly"))]
    extras[2] += ["--require-uncached"]
    return [verify.verify(world, *extra) for extra in extras]


def some_pins(rng):
    """Build file text with the two pins, at times moved, repeated or damaged."""
    pieces = ['name = "llvm"', 'name="sysroot"', 'sha256 = "%s"' % ("1" * 64), 'sha256 = "%s"' % ("2" * 64), 'sha256 = "%s"' % ("A" * 64), "x(", ")", ",", " ", "\n",
              'name =　"llvm",', "é", "#", "sha256"]
    if rng.random() < 0.85:
        return common.mutate(verdicts.BUCK.encode(), rng) if rng.random() < 0.1 else verdicts.BUCK.encode()
    return "".join(rng.choice(pieces) for _ in range(rng.randrange(40))).encode()


def some_stems(rng, count):
    return [rng.choice(("a" * 64, "b" * 64, "c" * 64, "d" * 64)) for _ in range(count)]


def grade(world, rng):
    """The verdict a grade writes from its results, its pins and its approvals."""
    buck, version = some_pins(rng), rng.choice((verdicts.VERSION,) * 40 + (" " + verdicts.VERSION, "x", ""))
    world.write("tree/gate/toolchains/BUCK", buck)
    world.write("tree/gate/tools/buck2.version", version)
    manifest = [[".buckconfig", verdicts.SHA], ["gate/toolchains/BUCK", verdicts.digest(buck)], ["gate/tools/buck2.version", verdicts.digest(version)]]
    used = some_stems(rng, rng.randrange(4))
    chance = some_chance(rng)
    results = {"clone": verdicts.result("clone", **changed_fields(verdicts.cloned(), rng, chance)),
               "assemble": verdicts.result("assemble", **changed_fields({"manifest": manifest, "worker_image": "sha256:" + "4" * 64}, rng, chance)),
               "build": some_result("build", rng, approvals_used=changed(used, rng, chance)), "sim": some_result("sim", rng, seed_digest=changed("5" * 64, rng, chance))}
    for gate, given in results.items():
        if rng.random() < 0.97:
            world.write("results/%s.json" % gate, spelled(given, rng))
    valid = [{"kind": "suppression", "scope": "s", "reason": "r", "repo_sha": verdicts.COMMIT, "stem": stem} for stem in some_stems(rng, rng.randrange(4))]
    world.write("resolved.json", spelled(changed({"error": None, "problems": [], "valid": valid}, rng, chance), rng))
    changes = {"inputs": changed({key: verdicts.SHA for key in verdicts.HASHES}, rng, chance)} if chance else {}
    changes["inputs"] = changes["inputs"] if isinstance(changes.get("inputs"), dict) else {key: verdicts.SHA for key in verdicts.HASHES}
    return [verdicts.grade(world, order="clone\nassemble\nbuild\n" + rng.choice(("", "sim\n")), approvals=rng.choice((None, world.at("approvals"))),
                           uncached=rng.random() < 0.5, gate_clean=rng.random() < 0.97, tier=rng.choice(("merge", "nightly", None)), **changes)]


def inputs(world, rng):
    """The snapshot of a grade's inputs, with files left out, linked or replaced by directories."""
    verdicts.sources(world, [name for name in verdicts.PRODUCT_FILES if rng.random() < 0.7])
    if rng.random() < 0.4:
        world.write("products/demo/sim-salt.public", common.mutate(b"00ff\n", rng))
    for name in rng.sample(verdicts.PRODUCT_FILES, rng.choice((0, 0, 1))):
        if world.missing("products/demo/" + name):
            rng.choice((world.mkdir, lambda path: world.link(path, "product.toml"), lambda path: world.link(path, "gone")))("products/demo/" + name)
    if rng.random() < 0.3:
        verdicts.odd_bundle(world)
    if rng.random() < 0.3:
        baselines.put_baseline(world, baselines.SEED, (baselines.SEED,))
    changes = {"approvals": None} if rng.random() < 0.1 else {}
    if rng.random() < 0.2:
        world.write("salt", common.mutate(b"0123456789abcdef", rng))
        changes["sim_salt"] = world.at("salt")
    return [verdicts.inputs(world, **changes)]


GROUPS = {"verdict": verdict, "verify": verified, "verdict-grade": grade, "verdict-inputs": inputs}
