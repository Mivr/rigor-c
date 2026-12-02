"""Random cases for `tests/command_fuzz.py`: a group's function takes a world and a `random.Random` and returns the
command lines, as the written cases do."""

import json
import os

import command_approvals as approvals
import command_baselines as baselines
import command_ratchet as ratchet

WORDS = ("", "a", "src/a.c:3-nolint", "orchestrator", "owner", "suppression", "#", "é", " ", "\x00", "\x1c", "\t", " ", "\r", "\udc80",
         "😀", "0" * 70)
VALUES = (None, True, False, 0, -1, 1.5, 1e400, 10 ** 30, [], {}, [None], {"a": 1}, float("nan")) + WORDS
BYTES = (b"", b"\x00", b"\xff", b"\xef\xbb\xbf", b"\n", b"\r\n", b" ", b"\t", b"\x0b", b"\x0c", b"\x1c", b"\x85", b"\xc2\x85", b"\xe2\x80\xa8", b",",
         b"*", b"?", b"!", b'"', b"'", b"\\", b"#", b"=", b"{", b"}", b"[", b"]", b"1", b"null", b"NaN", b"1e999", b"namespaces=", b"cert-authority",
         b"ssh-ed25519", b"\\ud800", b"\\u0000")


def mutate(data, rng, rounds=3):
    """DATA with a few random edits: cut, copied, replaced or inserted pieces."""
    data = bytearray(data)
    for _ in range(rng.randint(1, rounds)):
        at = rng.randint(0, len(data))
        end = min(len(data), at + rng.choice((0, 0, 1, 1, 2, 8, 40)))
        kind = rng.random()
        if kind < 0.6:
            data[at:end] = rng.choice(BYTES)
        elif kind < 0.8:
            data[at:at] = data[at:end]
        else:
            data[at:end] = bytes([rng.randrange(256)]) * rng.choice((0, 1))
    return bytes(data)


def text_of(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"


def random_document(document, rng):
    """The bytes of DOCUMENT with a key changed, removed, added or given twice, or written in another way."""
    document = dict(document)
    for _ in range(rng.choice((0, 0, 1, 1, 2))):
        key = rng.choice(sorted(document) + ["stem", ""])
        if rng.random() < 0.3:
            document.pop(key, None)
        else:
            document[key] = rng.choice(VALUES)
        if not document:
            break
    text = text_of(document)
    kind = rng.random()
    if kind < 0.1:
        text = json.dumps(document, indent=1)
    elif kind < 0.2 and len(document) > 1:
        text = text[:-2] + "," + text[1:]
    data = text.encode("utf-8", "surrogatepass")
    return mutate(data, rng) if rng.random() < 0.25 else data


def some_approval(world, rng):
    kind = rng.choice(approvals.KINDS + ("suppression",) * 3)
    document = approvals.approval(world, scope=rng.choice(("s", "t", "é", "src/a.c:3-nolint")), kind=kind, reason=rng.choice(("r", "because")),
                                  repo_sha=rng.choice((world.first, world.head, world.side, world.first, "a" * 40)))
    data = random_document(document, rng) if rng.random() < 0.6 else approvals.canonical(document)
    agent = rng.choice(("agent",) * 8 + ("human", None, ("agent", "git")))
    human = rng.choice(("human",) * 8 + ("agent", None, ("human", "c-rigor-gate"), ("agent", "c-rigor-gate-human"), "stranger"))
    stem = rng.choice((None,) * 10 + ("0" * 64, "short"))
    name = approvals.put(world, data, sign_with=agent, human=human, stem=stem)
    if rng.random() < 0.1:
        target = rng.choice((name, name + ".sig", name + ".human.sig"))
        try:
            world.write(target, mutate(world.read(target), rng))
        except FileNotFoundError:
            world.write(target, b"new")


def some_strays(world, rng):
    for name in ("notes.txt", "0" * 64 + ".json.sig", "1" * 64 + ".json.human.sig", "é", "A" * 64 + ".json", "2" * 64 + ".json"):
        if rng.random() < 0.08 and not os.path.exists(world.at("approvals/" + name)):
            (world.mkdir if rng.random() < 0.2 else world.write)("approvals/" + name)
    if rng.random() < 0.05 and not os.path.lexists(world.at("approvals/" + "3" * 64 + ".json")):
        world.link("approvals/" + "3" * 64 + ".json", "notes.txt")


def some_signers(world, rng):
    for name, principal, key, options in (("allowed_signers", "orchestrator", "agent", 'namespaces="c-rigor-gate"'),
                                          ("human_signers", "owner", "human", approvals.HUMAN)):
        if rng.random() < 0.65:
            continue
        lines = [world.signer_line(principal, key, options)]
        for _ in range(rng.choice((0, 1, 2))):
            lines.append(rng.choice(("# comment\n", "\n", " \t\n", " \n", "#", world.signer_line("second", rng.choice(("agent", "human", "third")), options),
                                     world.signer_line(rng.choice(("x,y", "*", "a?b", "!no")), "third", options),
                                     world.signer_line("owner", "human", rng.choice(("", 'namespaces="a,b"', "cert-authority", 'valid-after="20200101"'))))))
        rng.shuffle(lines)
        data = "".join(lines).encode()
        data = mutate(data, rng) if rng.random() < 0.5 else data
        key_text = world.keys[key].encode()
        if world.signer == "stand-in" or key_text in data:
            world.write(name, data)


def approvals_resolve(world, rng):
    approvals.start(world)
    for _ in range(rng.choice((0, 1, 1, 2, 3, 6))):
        some_approval(world, rng)
    some_strays(world, rng)
    some_signers(world, rng)
    world.logs_git = rng.random() < 0.2
    if world.logs_git:
        world.watch_git()
    head = rng.choice((world.head,) * 6 + (world.side, "HEAD", "main", "nope", "", "--all", "a" * 40, "HEAD~1", "é"))
    return [approvals.resolve(world, head=head)]


def approvals_make(world, rng):
    """`approve` with odd values, then `countersign` of whatever is there, then `resolve`."""
    approvals.start(world)
    changes = {}
    for name in rng.sample(("kind", "scope", "reason", "repo_sha", "key", "out"), rng.choice((0, 1, 1, 2))):
        places = [world.key("human"), world.at("deep/er/dir"), world.at("repo/a.txt")] if name in ("key", "out") else []
        changes[name] = rng.choice([word for word in WORDS if "\x00" not in word] + places +
                                   [world.first[:12], world.first.upper(), world.side, "HEAD", "ratchet"])
    making = ["approve"] + approvals.approve(world, **changes)
    if rng.random() < 0.15:
        del making[rng.randrange(1, len(making))]
    if rng.random() < 0.1:
        making.insert(rng.randrange(1, len(making) + 1), rng.choice(("--", "-k", "--k", "--re", "--rep", "x", "--out=", "--kind=ratchet")))
    if rng.random() < 0.4:
        approvals.put(world, approvals.canonical(approvals.approval(world)), human=rng.choice(("human", None, None)))
    path = world.at(approvals.put(world, random_document(approvals.approval(world), rng), human=None))
    key = world.key(rng.choice(("human", "human", "agent")))
    return [making, making, ["countersign", "--approval", path, "--key", key], ["countersign", "--approval", path, "--key", key], approvals.resolve(world)]


RULES = ("function-length", "statement-count", "file-length", "line-length", "recursion", "baselined", "")
PLACES = ("//a:a", "//b:b", "a b", "\u00e9", "")
SYMBOLS = ("f", "g-h", "core/c.c", "x y", "\U0001f600", "a\"b")
MEASURES = (0, 1, 89, 90, 91, 90, 10 ** 25, 10 ** 25 + 1)


def some_entries(rng):
    return {(rng.choice(RULES[:4]), rng.choice(PLACES[:2]), rng.choice(SYMBOLS[:3])): rng.choice(MEASURES) for _ in range(rng.choice((0, 1, 2, 3, 6)))}


def moved(entries, rng):
    """ENTRIES with a few entries dropped, added or with another measure."""
    changed = {key: value if rng.random() < 0.7 else rng.choice(MEASURES) for key, value in entries.items() if rng.random() < 0.85}
    return {**changed, **(some_entries(rng) if rng.random() < 0.2 else {})}


def some_finding(entries, rng):
    key = rng.choice(sorted(entries)) if entries and rng.random() < 0.8 else (rng.choice(RULES), rng.choice(PLACES), rng.choice(SYMBOLS))
    finding = baselines.violation(key, rng.choice((entries.get(key, 90), entries.get(key, 90), rng.choice(MEASURES))), rng.randrange(9))
    if rng.random() < 0.1:
        finding.update({"rule": "baselined", "severity": "info", "violation": key[0], "entry": "x"})
    if rng.random() < 0.1:
        finding[rng.choice(sorted(finding) + ["violation", "entry", "baseline_measure"])] = rng.choice(VALUES[:3] + VALUES[8:])
    if rng.random() < 0.05:
        finding.pop(rng.choice(sorted(finding)))
    return finding if rng.random() < 0.98 else rng.choice(("x", None, [], 3))


def strict(value):
    """JSON text of VALUE without NaN, which the gate's reader refuses."""
    return json.dumps(value).replace("NaN", "1e999").replace("Infinity", "1e999")


def baselines_apply(world, rng):
    """A product's baselines, its approvals, and a gate result judged against them."""
    baselines.start(world)
    signed = some_entries(rng)
    versions = [signed] + [some_entries(rng) for _ in range(rng.choice((0, 0, 0, 1)))]
    listed = moved(signed, rng)
    text = baselines.rendered(listed)
    raw = mutate(text.encode(), rng) if rng.random() < 0.1 else text
    shas = baselines.put_baseline(world, None, versions, raw=raw if rng.random() < 0.95 else None)
    for sha in shas:
        if rng.random() < 0.85:
            baselines.sign_version(world, sha, kind=rng.choice(("ratchet",) * 9 + ("suppression",)), human=rng.choice(("human",) * 9 + (None,)))
    if rng.random() < 0.1:
        baselines.name_versions(world, baselines.scope_of(rng.choice(("a" * 64, "b" * 63, shas[0]))))
    if rng.random() < 0.1:
        world.write("products/demo/baselines/" + rng.choice(("x", "structure.versions/x", "symbols.toml", "structure.versions/%s.toml" % ("0" * 64))), text)
    given = baselines.result(*(some_finding(listed, rng) for _ in range(rng.choice((0, 1, 3, 8)))))
    if rng.random() < 0.2:
        given["metadata"] = {"approvals_used": rng.choice((["a"], [], ["z", "0"], "ab", None, 3, [1, 2], ["a", []]))}
    world.write("result.json", strict(given))
    given = json.loads(strict(given).replace("1e999", "1e300"))
    return [["baseline", "digest", "--product", world.at("products/demo/product.toml")],
            world.probe("baselines-snapshot", {"product": world.at("products/demo"), "destination": world.at("copy")}),
            approvals.resolve(world), baselines.apply(world, given), baselines.seed(world, "--approvals", world.at("approvals"))]


KEYS = ("a", "b", "a b", "*", "x.y", "\u00e9", "max_bytes", "//x:y")


def some_table(rng, depth, leaf):
    return {key: some_table(rng, depth - 1, leaf) if depth > 0 and rng.random() < 0.5 else leaf(rng) for key in rng.sample(KEYS, rng.choice((0, 1, 2, 3)))}


def toml(value):
    if isinstance(value, dict):
        return "{" + ", ".join("%s = %s" % (json.dumps(key, ensure_ascii=False), toml(child)) for key, child in value.items()) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(toml(child) for child in value) + "]"
    return json.dumps(value, ensure_ascii=False).replace("NaN", "nan").replace("-Infinity", "-inf").replace("Infinity", "inf")


def toml_file(table):
    return "".join("%s = %s\n" % (json.dumps(key, ensure_ascii=False), toml(value)) for key, value in table.items())


def some_value(rng):
    return rng.choice((1, 2, 2.0, 2.5, -1, 0, -0.0, 10 ** 20, 1e20, float("nan"), float("inf"), True, "x", ["a"], ["a", "b"], ["b", "a"], ["a", "a"], [], [1], 2 ** 63, 2 ** 53 + 1,
                       float(2 ** 53)))


def some_direction(rng):
    if rng.random() < 0.03:
        return rng.choice(({}, 1, {"x": 1}, {"direction": "sideways"}, {"direction": 1}))
    return {"direction": rng.choice(("down", "up", "shrink"))}


def ratchet_files(world, rng):
    """Random specs and values; the values after are those before with a few changes."""
    depth = rng.choice((0, 1, 2))
    spec = some_table(rng, depth, some_direction)
    before = some_table(rng, depth, some_value) if rng.random() < 0.3 else valued(spec, rng)
    after = {key: value if rng.random() < 0.5 else some_value(rng) if not isinstance(value, dict) else valued(value, rng) for key, value in before.items()}
    files = [toml_file(table).encode("utf-8", "surrogatepass") for table in (after, before, spec)]
    if rng.random() < 0.1:
        place = rng.randrange(3)
        files[place] = mutate(files[place], rng)
    ratchet.write(world, *files)
    return [ratchet.ratchet(world)]


def valued(table, rng):
    """A table of values of the form of a spec: each `direction` table becomes a value, a `*` one of a few names."""
    found = {}
    for key, child in table.items():
        name = key if key != "*" else rng.choice(KEYS)
        leaf = not isinstance(child, dict) or "direction" in child or not child
        found[name] = some_value(rng) if leaf else valued(child, rng)
    return found


GROUPS = {"approvals-resolve": approvals_resolve, "approvals-make": approvals_make, "baselines": baselines_apply, "ratchet": ratchet_files}
