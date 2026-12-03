"""Cases of `rigor approve`, `rigor countersign` and `rigor approvals resolve`: the situations of the gate's unit tests
(test_approvals, test_human_signers, test_approvals_witness) and malformed input."""

import hashlib
import json
import os

KINDS = ("suppression", "test-removal", "ratchet", "equivalent-mutant", "witness-equivalent-mutant")
HUMAN = 'namespaces="c-rigor-gate-human"'
SCOPE = "src/a.c:3-nolint"
OTHER_SHA = "a" * 40


def canonical(document):
    return (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()


def approval(world, scope=SCOPE, kind="suppression", reason="because", repo_sha=None):
    return {"kind": kind, "scope": scope, "reason": reason, "repo_sha": repo_sha or world.first}


def start(world):
    """A repository (first -> head, and a side branch), an agent key, a human key and the two signers files."""
    world.start_repo()
    world.write("repo/a.txt", "1\n")
    world.first = world.commit("first")
    world.write("repo/a.txt", "2\n")
    world.head = world.commit("second")
    world.git("checkout", "-q", "-b", "side", world.first)
    world.write("repo/side.txt", "s\n")
    world.side = world.commit("side")
    world.git("checkout", "-q", "main")
    world.write("allowed_signers", world.signer_line("orchestrator", "agent"))
    world.write("human_signers", world.signer_line("owner", "human", HUMAN))
    world.mkdir("approvals")


def put(world, data, sign_with="agent", human="human", stem=None, directory="approvals"):
    """Write bytes as an approval named by their hash, with the signatures asked for; its path in the world."""
    name = "%s/%s.json" % (directory, stem or hashlib.sha256(data).hexdigest())
    world.write(name, data)
    if sign_with is not None:
        world.sign(name, *((sign_with,) if isinstance(sign_with, str) else sign_with))
    if human is not None:
        key, space = (human, "c-rigor-gate-human") if isinstance(human, str) else human
        world.sign(name, key, space, ".human.sig")
    return name


def resolve(world, *extra, head=None, approvals="approvals", out="resolved.json", **files):
    argv = ["approvals", "resolve", "--repo", world.at(files.get("repo", "repo")), "--head", head or world.head, "--out", world.at(out)]
    if approvals is not None:
        argv += ["--approvals", world.at(approvals)]
    for option, name in (("--allowed-signers", files.get("allowed", "allowed_signers")), ("--human-signers", files.get("humans", "human_signers"))):
        if name is not None:
            argv += [option, world.at(name)]
    return argv + list(extra)


def approve(world, **changes):
    values = {"kind": "suppression", "scope": SCOPE, "reason": "r", "repo-sha": world.first, "key": world.key("agent"),
              "out": world.at("approvals")}
    values.update({name.replace("_", "-"): value for name, value in changes.items()})
    return [word for name, value in values.items() if value is not None for word in ("--" + name, value)]


def case_approve(**changes):
    def case(world):
        start(world)
        return [["approve"] + approve(world, **changes)]
    return case


def case_put(*approvals, **options):
    """Approvals in the directory (a function of the world each), then one `resolve`."""
    def case(world):
        start(world)
        for make in approvals:
            make(world)
        return [resolve(world, **options)]
    return case


def made(**options):
    changes = {key: options.pop(key) for key in ("scope", "kind", "reason", "repo_sha") if key in options}
    return lambda world: put(world, canonical(approval(world, **changes)), **options)


def raw(data, **options):
    return lambda world: put(world, data, **options)


def changed(**changes):
    return lambda world: put(world, canonical({**approval(world), **changes}))


def without(key):
    return lambda world: put(world, canonical({k: v for k, v in approval(world).items() if k != key}))


def stray(name, data=b"x"):
    return lambda world: world.write("approvals/" + name, data)


def humans_file(text):
    """The approval is sound; the human signers file holds `text` (`{human}` and `{agent}` are the keys)."""
    def case(world):
        start(world)
        put(world, canonical(approval(world)))
        world.write("human_signers", text.replace("{human}", world.keys["human"]).replace("{agent}", world.keys["agent"])
                    if isinstance(text, str) else text)
        return [resolve(world)]
    return case


def allowed_file(text):
    def case(world):
        start(world)
        put(world, canonical(approval(world)))
        world.write("allowed_signers", text.replace("{human}", world.keys["human"]).replace("{agent}", world.keys["agent"])
                    if isinstance(text, str) else text)
        return [resolve(world)]
    return case


def approve_then_resolve(world):
    """The documented steps: approve, countersign, resolve, for every kind."""
    start(world)
    commands = []
    for kind in KINDS:
        data = canonical(approval(world, scope="scope of " + kind, kind=kind, reason="why"))
        commands.append(["approve"] + approve(world, kind=kind, scope="scope of " + kind, reason="why"))
        path = world.at("approvals/%s.json" % hashlib.sha256(data).hexdigest())
        commands.append(["countersign", "--approval", path, "--key", world.key("human")])
    world.watch_git()
    return commands + [resolve(world)]


def approve_new_directory(world):
    start(world)
    return [["approve"] + approve(world, out=world.at("new/deep/dir")), ["approve"] + approve(world, out="relative/dir"),
            ["approve"] + approve(world, out=world.at("new/deep/dir") + "/"), ["approve"] + approve(world, out=world.at("more/x/."))]


def approve_into_a_file(world):
    start(world)
    world.write("plain", "x")
    return [["approve"] + approve(world, out=world.at("plain")), ["approve"] + approve(world, out=world.at("plain/under/it")),
            ["approve"] + approve(world, out="")]


def approve_signature_is_a_directory(world):
    """The cleanup after a failed signature fails itself; its error is the one reported."""
    start(world)
    stem = hashlib.sha256(canonical(approval(world, reason="r"))).hexdigest()
    world.mkdir("approvals/%s.json.sig" % stem)
    return [["approve"] + approve(world, key=world.at("nokey"))]


def approve_without_tool(world):
    start(world)
    world.path = None
    world.mkdir("nobin")
    world.environment = {"PATH": world.at("nobin")}
    return [["approve"] + approve(world), ["countersign", "--approval", world.at("a"), "--key", "k"], resolve(world)]


def approve_planted(world):
    """Programs in the current directory never run, whatever else PATH holds."""
    start(world)
    safe = world.at("bin") + ":" + world.path
    return [run for argv in (["approve"] + approve(world), resolve(world))
            for run in world.planted(argv, (":" + safe, safe + ":", ".:" + safe, "near:" + safe, "./:near/::%s:." % safe))]


def approve_refused_tool(world):
    """The first match that cannot run does not stop the search, but its error is kept."""
    start(world)
    world.path = None
    world.mkdir("one/ssh-keygen")
    world.write("two/ssh-keygen", "#!/bin/sh\nexit 3\n")
    world.environment = {"PATH": ":".join([world.at("none"), world.at("one"), world.at("two"), world.at("three")])}
    return [["approve"] + approve(world)]


def scripted_tool(text):
    """`ssh-keygen` is this shell script."""
    def case(world):
        start(world)
        stem = put(world, canonical(approval(world)))
        world.program("ssh-keygen", "#!/bin/sh\n" + text)
        return [resolve(world), ["approve"] + approve(world, scope="s"), ["countersign", "--approval", world.at(stem), "--key", "k"]]
    case.stand_in_only = True
    return case


def unreadable(name):
    """The file or directory `name` (a function of the world) may not be read."""
    def case(world):
        start(world)
        os.chmod(world.at(name(world)), 0)
        return [resolve(world)]
    case.never_as_root = True
    return case


def file_limit(world):
    """A write past the limit on file sizes is an error like a full disk, and leaves nothing."""
    start(world)
    world.file_limit = 10
    return [resolve(world), ["approve"] + approve(world)]


def countersign_other_files(world):
    start(world)
    name = put(world, canonical(approval(world)), human=None)
    world.write("approvals/" + "0" * 64 + ".json", world.read(name))
    world.write("copy.json", world.read(name))
    world.link("approvals/link.json", os.path.basename(name))
    return [["countersign", "--approval", world.at(path), "--key", world.key("human")]
            for path in ("approvals/" + "0" * 64 + ".json", "allowed_signers", "copy.json", "approvals/link.json", "missing", "approvals",
                         name + ".sig", name + "/")]


def countersign_bad_key(world):
    start(world)
    name = put(world, canonical(approval(world)), human=None)
    world.write("badkey", "no key\n")
    return [["countersign", "--approval", world.at(name), "--key", world.at(key)] for key in ("nokey", "badkey", "approvals")]


def countersign_again(world):
    start(world)
    name = put(world, canonical(approval(world)), human="agent")
    return [["countersign", "--approval", world.at(name), "--key", world.key("human")],
            ["countersign", "--approval", os.path.basename(name), "--key", world.key("human")],
            ["countersign", "--approval", name, "--key", world.key("human")], resolve(world)]


def usage(*commands):
    def case(world):
        start(world)
        return [list(command) for command in commands]
    return case


def linked_approval(world):
    name = put(world, canonical(approval(world)))
    world.write("elsewhere.json", world.read(name))
    os.unlink(world.at(name))
    world.link(name, world.at("elsewhere.json"))


def linked_signatures(world):
    name = put(world, canonical(approval(world)))
    for suffix in (".sig", ".human.sig"):
        os.rename(world.at(name + suffix), world.at("moved" + suffix))
        world.link(name + suffix, world.at("moved" + suffix))


def dangling_signature(world):
    name = put(world, canonical(approval(world)), sign_with=None)
    world.link(name + ".sig", "nowhere")


def directory_signatures(suffix):
    def make(world):
        name = put(world, canonical(approval(world)))
        os.unlink(world.at(name + suffix))
        world.mkdir(name + suffix)
    return make


def orphans(world):
    name = put(world, canonical(approval(world)))
    os.unlink(world.at(name))


def copied_human_signature(world):
    one = put(world, canonical(approval(world, scope="a")))
    two = put(world, canonical(approval(world, scope="b")), human=None)
    world.write(two + ".human.sig", world.read(one + ".human.sig"))


def agent_signature_as_human(world):
    name = put(world, canonical(approval(world)), human=None)
    world.write(name + ".human.sig", world.read(name + ".sig"))


def tampered(world):
    name = put(world, canonical(approval(world)))
    world.write(name, canonical(approval(world, scope="other")))


def tampered_and_renamed(world):
    name = put(world, canonical(approval(world)))
    data = canonical(approval(world, scope="other"))
    stem = "approvals/%s.json" % hashlib.sha256(data).hexdigest()
    world.write(stem, data)
    for suffix in (".sig", ".human.sig"):
        os.rename(world.at(name + suffix), world.at(stem + suffix))
    os.unlink(world.at(name))


def odd_names(world):
    put(world, canonical(approval(world)))
    for name in (b"notes.txt", b"\xff\xfe", "ключ".encode(), b"a b\n", b"A" * 64 + b".json", b"a" * 63 + b".json", b"a" * 64 + b".json.x",
                 b"b" * 64 + b".json.sig", b"b" * 64 + b".json.human.sig", b"c" * 64, b".hidden", b"d" * 64 + b".json\n"):
        path = os.path.join(os.fsencode(world.at("approvals")), name)
        with open(path, "wb") as handle:
            handle.write(b"x")


def near_names(world):
    """Names of 64 characters and more that start with lowercase hex and are no approval: unrecognised files."""
    put(world, canonical(approval(world)))
    for name in (b"0" + b"g" * 63 + b".json", b"a" * 63 + b"G.json.sig", b"f" * 62 + b"-0.json.human.sig", b"a" * 64 + b".txt", b"b" * 64 + b".jso"):
        with open(os.path.join(os.fsencode(world.at("approvals")), name), "wb") as handle:
            handle.write(b"x")


def grafts(world):
    start(world)
    put(world, canonical(approval(world, repo_sha=world.side)))
    world.write("repo/.git/info/grafts", "%s %s %s\n" % (world.head, world.first, world.side))
    return [resolve(world)]


def replaced(world):
    start(world)
    put(world, canonical(approval(world, repo_sha=world.side)))
    twin = world.git("commit-tree", world.head + "^{tree}", "-p", world.first, "-p", world.side, "-m", "twin")
    world.git("replace", world.head, twin)
    return [resolve(world)]


def sources(world):
    start(world)
    world.write("plain", "x")
    put(world, canonical(approval(world)))
    return [resolve(world, approvals=None), resolve(world, approvals="missing"), resolve(world, approvals="plain"),
            resolve(world, allowed="missing"), resolve(world, humans="missing"), resolve(world, allowed="approvals"),
            resolve(world, humans="approvals"), resolve(world, out="approvals"), resolve(world, out="no/dir/out.json"),
            resolve(world) + ["--allowed-signers", ""], resolve(world) + ["--approvals", ""]]


def revisions(world):
    start(world)
    world.mkdir("empty")
    world.mkdir("norepo")
    world.watch_git()
    return [resolve(world, approvals="empty", head=head) for head in ("nope", "main", "HEAD~1", "--all", "", "main^{tree}", "é", "a\nb")] + [
        resolve(world, repo="missing"), resolve(world, approvals="empty", repo="repo/.git")]


def installed_defaults(world):
    """Without options the signers files are the ones beside the program."""
    start(world)
    put(world, canonical(approval(world)))
    world.installed = True
    commands = [resolve(world, allowed=None, humans=None), resolve(world, allowed=None, humans=None) + ["--human-signers", ""]]
    world.write("gate/allowed_signers", world.read("allowed_signers"))
    world.write("gate/human_signers", world.read("human_signers"))
    return commands


def installed_missing(world):
    start(world)
    put(world, canonical(approval(world)))
    world.installed = True
    return [resolve(world, allowed=None, humans=None), resolve(world, humans=None)]


def several_principals(world):
    start(world)
    put(world, canonical(approval(world)))
    key = world.keys["agent"]
    world.write("allowed_signers", "".join(line + "\n" for line in (
        '# a comment', '', 'first namespaces="other" ' + key, 'second namespaces="c-rigor-gate" ' + key,
        'third namespaces="c-rigor-gate" ' + key)))
    return [resolve(world)]


def wrong_git_objects(world):
    """An approval whose repo_sha names a blob, a tree, a missing object."""
    start(world)
    for rev in ("HEAD:a.txt", "HEAD^{tree}"):
        put(world, canonical(approval(world, scope=rev, repo_sha=world.git("rev-parse", rev))))
    put(world, canonical(approval(world, scope="missing", repo_sha=OTHER_SHA)))
    put(world, canonical(approval(world, scope="head", repo_sha=world.head)))
    return [resolve(world)]


def broken_history(world):
    """`merge-base --is-ancestor` that answers neither yes nor no is an internal error, written into the document."""
    start(world)
    put(world, canonical(approval(world)))
    tree = world.git("rev-parse", world.first)
    commands = [resolve(world)]
    world.program("git", "#!/bin/sh\nfor word in \"$@\"; do case \"$word\" in --is-ancestor) echo 'fatal:  odd \xc3\xa9 ' >&2; exit 128;; "
                  "esac; done\nexec %s \"$@\"\n" % __import__("shutil").which("git"))
    assert tree
    return commands


def no_git(world):
    start(world)
    world.path = world.mkdir("nobin")
    return [resolve(world)]


CASES = {
    "approve-steps": approve_then_resolve,
    "approve-new-directory": approve_new_directory,
    "approve-into-a-file": approve_into_a_file,
    "approve-signature-is-a-directory": approve_signature_is_a_directory,
    "approve-without-tool": approve_without_tool,
    "approve-planted": approve_planted,
    "approve-refused-tool": approve_refused_tool,
    "approve-unknown-kind": case_approve(kind="anything"),
    "approve-empty-kind": case_approve(kind=""),
    "approve-kind-quotes": case_approve(kind="it's\n\t\"é\x7f"),
    "approve-empty-scope": case_approve(scope=""),
    "approve-empty-reason": case_approve(reason=""),
    "approve-sha-name": case_approve(repo_sha="main"),
    "approve-sha-upper": case_approve(repo_sha="A" * 40),
    "approve-sha-newline": case_approve(repo_sha="a" * 40 + "\n"),
    "approve-sha-long": case_approve(repo_sha="a" * 41),
    "approve-missing-key": lambda world: (start(world), [["approve"] + approve(world, key=world.at("nokey"))])[1],
    "approve-text": case_approve(scope="путь/ \U0001f600\x00".replace("\x00", "") + "\x01\x7f", reason='"\\/\b\f\n\r\t'),
    "approve-raw-bytes": case_approve(scope=b"\xff\xc3", reason=b"ok \xed\xa0\x80"),
    "approve-dashes": case_approve(scope="-1", reason="a -b"),
    "countersign-other-files": countersign_other_files,
    "countersign-bad-key": countersign_bad_key,
    "countersign-again": countersign_again,
    "usage-approve": usage(["approve"], ["approve", "--kind"], ["approve", "--kind", "--scope", "x"], ["approve", "--bogus"],
                           ["approve", "--kin", "x"], ["approve", "--kind=a", "--scope=b", "--reason=c", "--repo-sha=d", "--key=e", "--out=f", "extra", "--more"],
                           ["approve", "--kind", "a", "--kind", "b", "--scope", "-x"]),
    "usage-countersign": usage(["countersign"], ["countersign", "--key", "k"], ["countersign", "--approval", "a", "--key", "k", "z"], ["countersign", "--help=x"]),
    "resolve-empty": case_put(),
    "resolve-valid": case_put(made()),
    "resolve-two": case_put(made(scope="a:1-nolint"), made(scope="b:2-nolint")),
    "resolve-repo-sha-head": case_put(lambda world: put(world, canonical(approval(world, repo_sha=world.head)))),
    "resolve-repo-sha-side": case_put(lambda world: put(world, canonical(approval(world, repo_sha=world.side)))),
    "resolve-repo-sha-unknown": case_put(made(repo_sha=OTHER_SHA)),
    "resolve-wrong-objects": wrong_git_objects,
    "resolve-unsigned": case_put(made(sign_with=None)),
    "resolve-unlisted-key": case_put(made(sign_with="stranger")),
    "resolve-wrong-namespace": case_put(made(sign_with=("agent", "git"))),
    "resolve-human-missing": case_put(made(human=None)),
    "resolve-human-is-agent": case_put(made(human="agent")),
    "resolve-human-is-stranger": case_put(made(human="stranger")),
    "resolve-human-wrong-namespace": case_put(made(human=("human", "c-rigor-gate"))),
    "resolve-human-agent-wrong-namespace": case_put(made(human=("agent", "c-rigor-gate"))),
    "resolve-human-signed-both": case_put(made(sign_with="human")),
    "resolve-human-copied": case_put(copied_human_signature),
    "resolve-agent-copied": case_put(agent_signature_as_human),
    "resolve-tampered": case_put(tampered),
    "resolve-tampered-renamed": case_put(tampered_and_renamed),
    "resolve-garbage-signature": case_put(lambda world: world.write(put(world, canonical(approval(world))) + ".sig", "not a signature\n")),
    "resolve-empty-signature": case_put(lambda world: world.write(put(world, canonical(approval(world))) + ".sig", "")),
    "resolve-empty-human-signature": case_put(lambda world: world.write(put(world, canonical(approval(world))) + ".human.sig", "")),
    "resolve-orphans": case_put(orphans),
    "resolve-odd-names": case_put(odd_names),
    "resolve-near-names": case_put(near_names),
    "resolve-directory-approval": case_put(lambda world: world.mkdir("approvals/" + "ab" * 32 + ".json")),
    "resolve-directory-signature": case_put(directory_signatures(".sig")),
    "resolve-directory-human-signature": case_put(directory_signatures(".human.sig")),
    "resolve-unreadable-approval": unreadable(lambda world: put(world, canonical(approval(world)))),
    "resolve-unreadable-directory": unreadable(lambda world: "approvals"),
    "resolve-file-limit": file_limit,
    "resolve-linked-approval": case_put(linked_approval),
    "resolve-linked-signatures": case_put(linked_signatures),
    "resolve-dangling-signature": case_put(dangling_signature),
    "resolve-not-json": case_put(raw(b"not json\n")),
    "resolve-not-object": case_put(raw(b"[1,2]\n")),
    "resolve-not-utf8": case_put(raw(b'{"kind":"\xff"}')),
    "resolve-empty-file": case_put(raw(b"")),
    "resolve-nan": case_put(raw(b'{"kind":NaN}')),
    "resolve-duplicate-keys": case_put(raw(b'{"kind":"suppression","kind":"ratchet","scope":"s","reason":"r","repo_sha":"' + b"a" * 40 + b'"}\n')),
    "resolve-deep": case_put(raw(b"[" * 30000)),
    "resolve-missing-key": case_put(without("reason")),
    "resolve-extra-key": case_put(changed(extra="x")),
    "resolve-unknown-kind": case_put(changed(kind="anything")),
    "resolve-bad-fields": case_put(changed(scope=""), changed(scope=1), changed(reason=""), changed(reason=None), changed(repo_sha="main"),
                                   changed(repo_sha="A" * 40), changed(repo_sha=5), changed(kind=["suppression"]), changed(kind=None),
                                   changed(repo_sha="a" * 40 + "\n"), changed(repo_sha="０" * 40)),
    "resolve-not-canonical": case_put(lambda world: put(world, json.dumps(approval(world), indent=2).encode()), made(scope="é\ud800\x00")),
    "resolve-forged-beside-good": case_put(made(), stray("junk.txt")),
    "resolve-grafts": grafts,
    "resolve-replaced": replaced,
    "resolve-sources": sources,
    "resolve-revisions": revisions,
    "resolve-several-principals": several_principals,
    "resolve-broken-history": broken_history,
    "resolve-no-git": no_git,
    "resolve-installed": installed_defaults,
    "resolve-installed-missing": installed_missing,
    "resolve-usage": usage(["approvals"], ["approvals", "bad"], ["approvals", "resolve"], ["approvals", "resolve", "--repo", "r", "--head", "h", "--out", "o", "x"]),
    "humans-comments": humans_file('\n  # x y z\n#owner\n\t\nowner ' + HUMAN + " {human}\n"),
    "humans-nobody": humans_file("# nobody yet\n"),
    "humans-empty": humans_file(""),
    "humans-comment-text": humans_file("owner " + HUMAN + " {human} a comment of words"),
    "humans-wrong-namespace": humans_file('owner namespaces="c-rigor-gate" {human}\n'),
    "humans-no-namespace": humans_file("owner {human}\n"),
    "humans-only-name": humans_file("owner\n"),
    "humans-no-key": humans_file("owner " + HUMAN + " ssh-ed25519\n"),
    "humans-agent-key": humans_file("\n\nowner " + HUMAN + " {agent}\n"),
    "humans-agent-key-second": humans_file("owner " + HUMAN + " {human}\nboss " + HUMAN + " {agent}\n"),
    "humans-shared-comment": humans_file("owner " + HUMAN + " ssh-ed25519 orchestrator\n"),
    "humans-not-utf8": humans_file(b"owner \xff\xfe\n"),
    "humans-cut-utf8": humans_file(b"ab\xe2\x82"),
    "humans-unicode-lines": humans_file("# one owner\x85# two\x0c\x1c# three\x1fword\r\r\n\x0b#x　y"),
    "humans-unicode-spaces": humans_file("owner " + HUMAN + "　{agent}\n"),
    "allowed-not-utf8": allowed_file(b"orchestrator \x80\n"),
    "allowed-empty": allowed_file(""),
    "allowed-comment-key": allowed_file("orchestrator namespaces=\"c-rigor-gate\" {agent}\n# not trusted {human}\n"),
    "allowed-other-namespace": allowed_file('orchestrator namespaces="other" {agent}\n'),
    "allowed-any-namespace": allowed_file("orchestrator {agent}\n"),
    "allowed-unicode-name": allowed_file('й@x namespaces="c-rigor-gate" {agent}\n'),
    "tool-says-yes": scripted_tool("echo anybody\nexit 0\n"),
    "tool-blank-principals": scripted_tool('printf " \\n\\t\\n\\302\\240\\n"\nexit 0\n'),
    "tool-odd-principals": scripted_tool('case "$2" in find-principals) printf "a b\\r\\nc\\rd\\377\\342\\200\\250e"; exit 0;; verify) [ "$6" = "c" ];; esac\n'),
    "tool-writes-and-fails": scripted_tool('for word; do last=$word; done\n[ "$2" != sign ] || { [ ! -f "$last" ] || echo x > "$last.sig"; echo x; }\nexit 1\n'),
    "tool-dies": scripted_tool("kill -9 $$\n"),
    "tool-silent": scripted_tool("exit 0\n"),
    "tool-closes-input": scripted_tool("exec <&-\necho owner\nexit 0\n"),
    "tool-not-a-program": scripted_tool(""),
}
