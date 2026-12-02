"""Random cases for `tests/command_fuzz.py`: a group's function takes a world and a `random.Random` and returns the
command lines, as the written cases do."""

import json
import os

import command_approvals as approvals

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


GROUPS = {"approvals-resolve": approvals_resolve, "approvals-make": approvals_make}
