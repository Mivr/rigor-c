"""Cases of `rigor ratchet`: the situations of the gate's test_ratchet and malformed input."""

import command_approvals as approvals
import command_baselines as baselines

SPEC = '[mutants]\ndirection = "down"\n[tests]\ndirection = "up"\n[skips]\ndirection = "shrink"\n'
OLD = 'mutants = 5\ntests = 10\nskips = ["a", "b"]\n'
RAM_SPEC = '[binary."*".max_bytes]\ndirection = "down"\n'


def ram(**sizes):
    return "".join('[binary."//%s"]\nmax_bytes = %s\n' % (name.replace("_", ":"), size) for name, size in sizes.items())


def ratchet(world, *extra, old="old.toml", new="new.toml", spec="spec.toml", out="result.json"):
    words = ["ratchet", "--old", world.at(old), "--new", world.at(new), "--spec", world.at(spec)]
    return words + (["--out", world.at(out)] if out else []) + list(extra)


def write(world, new=OLD, old=OLD, spec=SPEC):
    for name, data in (("old.toml", old), ("new.toml", new), ("spec.toml", spec)):
        if data is not None:
            world.write(name, data)


def files(new=OLD, old=OLD, spec=SPEC, **options):
    def case(world):
        write(world, new, old, spec)
        return [ratchet(world, **options)]
    return case


def approved(*scopes, new='mutants = 6\ntests = 10\nskips = ["a", "b", "c"]\n', kind="ratchet", human="human"):
    """The same files with signed approvals of these scopes."""
    def case(world):
        approvals.start(world)
        write(world, new)
        for scope in scopes:
            approvals.put(world, approvals.canonical(approvals.approval(world, scope=scope, kind=kind)), human=human)
        signers = ["--approvals", world.at("approvals"), "--allowed-signers", world.at("allowed_signers"), "--human-signers", world.at("human_signers")]
        where = ["--repo", world.at("repo"), "--head", world.head]
        return [ratchet(world, *signers, *where), ratchet(world, *signers, out=None), ratchet(world, *signers, "--repo", world.at("repo")),
                ratchet(world, *signers, "--repo", world.at("repo"), "--head", "nope")]
    return case


def stale_result(world):
    """An internal error replaces an older result."""
    write(world, spec="")
    world.write("result.json", "old")
    return [ratchet(world), ratchet(world, out="no/such/result.json"), ratchet(world, out="")]


def places(world):
    write(world, "mutants = 6\ntests = 1\n")
    world.mkdir("directory")
    return [["ratchet", "--old", "old.toml", "--new", "./new.toml", "--spec", "spec.toml"], ratchet(world, new="directory"), ratchet(world, old="none.toml"),
            ratchet(world, spec="none.toml"), ratchet(world, new="new.toml/"), ratchet(world, out="directory")]


def lists(levels):
    return "\nz = " + "[" * levels + "]" * levels + "\n"


def nested(levels, value="1"):
    return "[a%s]\nx = %s\n" % (".a" * (levels - 2), value)


CASES = {
    "ratchet-same": files(),
    "ratchet-better": files('mutants = 4\ntests = 11\nskips = []\n'),
    "ratchet-worse": files('mutants = 6\ntests = 9\nskips = ["c", "a", "é"]\n'),
    "ratchet-missing": files("tests = 10\n"),
    "ratchet-new-key": files(old="tests = 10\n"),
    "ratchet-unspecified": files(OLD + 'more = 1\nb = 2\n[table]\nx = 1\n'),
    "ratchet-unspecified-old": files(old=OLD + "more = 1\n"),
    "ratchet-types": files('mutants = "5"\ntests = true\nskips = "a"\n', 'mutants = []\ntests = {}\nskips = [1]\n'),
    "ratchet-duplicates": files('mutants = 5\ntests = 10\nskips = ["a", "a"]\n'),
    "ratchet-empty-strings": files('mutants = 5\ntests = 10\nskips = [""]\n', 'mutants = 5\ntests = 10\nskips = []\n'),
    "ratchet-nan": files("mutants = nan\ntests = inf\nskips = []\n", "mutants = -inf\ntests = 10\nskips = []\n"),
    "ratchet-floats": files("mutants = 5.1\ntests = 9.99\nskips = []\n"),
    "ratchet-float-equal": files("mutants = 5.0\ntests = 1e1\nskips = []\n"),
    "ratchet-huge": files("mutants = %d\ntests = %d\nskips = []\n" % (10 ** 30 + 1, 10 ** 30), "mutants = 1e30\ntests = 1e30\nskips = []\n"),
    "ratchet-huge-integers": files("mutants = %d\ntests = %d\nskips = []\n" % (10 ** 30 + 1, 10 ** 30), "mutants = %d\ntests = %d\nskips = []\n" % (10 ** 30, 10 ** 30 + 1)),
    "ratchet-precision": files("mutants = 9007199254740993\ntests = 9007199254740992\nskips = []\n", "mutants = 9007199254740992.0\ntests = 9007199254740993\nskips = []\n"),
    "ratchet-negative": files("mutants = -5\ntests = -0.0\nskips = []\n", "mutants = -6\ntests = 0\nskips = []\n"),
    "ratchet-ram-down": files(ram(a_b=9, c_d=8), ram(a_b=10, c_d=8), RAM_SPEC),
    "ratchet-ram-up": files(ram(a_b=11, c_d=8), ram(a_b=10, c_d=8), RAM_SPEC),
    "ratchet-ram-new": files(ram(a_b=10, e_f=8), ram(a_b=10, c_d=8), RAM_SPEC),
    "ratchet-ram-other-name": files('[binary."//a:b"]\nmax_bytes = 10\nmin_bytes = 3\n[other."//a:b"]\nmax_bytes = 11\n',
                                    '[binary."//a:b"]\nmax_bytes = 10\nmin_bytes = 2\n[other."//a:b"]\nmax_bytes = 10\n', RAM_SPEC),
    "ratchet-ram-other-key": files(ram(a_b=10) + "other = 2\nmax_bytes.x = 2\n[binary.x.y]\nz = 1\n", ram(a_b=10), RAM_SPEC),
    "ratchet-ram-not-a-table": files("binary = 4\n", ram(a_b=10), RAM_SPEC),
    "ratchet-ram-empty-table": files("[binary]\n", ram(a_b=10), RAM_SPEC),
    "ratchet-star-only": files("a = 1\nb = 3\n", "a = 2\nb = 2\n", '["*"]\ndirection = "down"\n'),
    "ratchet-star-then-name": files("a = 1\nb = 3\n", "a = 2\nb = 2\n", '["*"]\ndirection = "down"\n[a]\ndirection = "up"\n'),
    "ratchet-name-then-star": files("a = 1\nb = 3\n", "a = 2\nb = 2\n", '[a]\ndirection = "up"\n["*"]\ndirection = "down"\n'),
    "ratchet-two-stars": files("[t.a]\nx = 1\ny = 2\n", "[t.a]\nx = 2\ny = 1\n", '[t."*".x]\ndirection = "up"\n[t.a."*"]\ndirection = "down"\n'),
    "ratchet-literal-star-key": files("[t]\n\"*\" = 1\na = 1\n", "[t]\n\"*\" = 2\na = 2\n", '[t."*"]\ndirection = "up"\n'),
    "ratchet-same-text": files("\"r.a\" = 1\n[r]\na = 5\n", "\"r.a\" = 1\n[r]\na = 2\n", '[r.a]\ndirection = "down"\n'),
    "ratchet-same-text-after": files("r = { a = 5 }\n\"r.a\" = 1\n", "r = { a = 2 }\n", '[r.a]\ndirection = "down"\n'),
    "ratchet-same-text-spec": files("[r]\na = 5\n", "[r]\na = 2\n", '[r.a]\ndirection = "down"\n["r.a"]\ndirection = "up"\n'),
    "ratchet-same-text-quotes": files("[r]\n'a \".\" b' = 5\n[r.'a ']\n' b' = 1\n", "[r]\n'a \".\" b' = 5\n[r.'a ']\n' b' = 2\n", "[r.'a '.' b']\ndirection = \"up\"\n"),
    "ratchet-odd-names": files("[r]\n\"\" = 1\n\"a.b\" = 2\n\"é\" = 3\n\"x\\\"y\" = 4\n\"a\\nb\" = 5\n", "[r]\n", '[r."*"]\ndirection = "down"\n'),
    "ratchet-spec-empty": files(spec="# nothing\n"),
    "ratchet-spec-empty-table": files(spec="[mutants]\n"),
    "ratchet-spec-number": files(spec="mutants = 1\n"),
    "ratchet-spec-no-direction": files(spec='[mutants]\ndirections = "down"\n'),
    "ratchet-spec-more-keys": files(spec='[mutants]\ndirection = "down"\nwhy = "x"\n'),
    "ratchet-spec-mixed": files(spec='[mutants.x]\ndirection = "down"\n[mutants]\nwhy = "x"\n'),
    "ratchet-spec-direction": files(spec='[mutants]\ndirection = "sideways"\n'),
    "ratchet-spec-direction-list": files(spec='[mutants]\ndirection = ["down"]\n'),
    "ratchet-spec-direction-table": files(spec='[mutants.direction]\ndirection = "down"\n'),
    "ratchet-spec-nested-bad": files(spec='[r."a b".c]\ndirection = 1\n'),
    "ratchet-spec-nested-number": files(spec='[r.a]\ndirection = "up"\n[r.b]\nc = { d = 1 }\n'),
    "ratchet-spec-array": files(spec='[[mutants]]\ndirection = "down"\n'),
    "ratchet-bad-old": files(old="x = = 1"),
    "ratchet-bad-new": files("x = 1\nx = 2\n"),
    "ratchet-bad-spec": files(spec="]"),
    "ratchet-not-utf8": files(b"mutants = 5 # \xff\n"),
    "ratchet-carriage-return": files("mutants = 5\r\ntests = 10\r\nskips = [\"a\"]\r\n"),
    "ratchet-empty-files": files("", ""),
    "ratchet-no-out": files(out=None),
    "ratchet-deep-values": files(nested(995), nested(995, "2"), "[a.x]\ndirection = \"up\"\n"),
    "ratchet-too-deep-values": files(nested(996), nested(996, "2"), "[a.x]\ndirection = \"up\"\n"),
    "ratchet-too-many-parts": files(nested(1200), nested(1200, "2"), "[a.x]\ndirection = \"up\"\n"),
    "ratchet-deep-lists": files(OLD + lists(495), OLD + lists(495)),
    "ratchet-too-deep-lists-old": files(OLD, OLD + lists(496)),
    "ratchet-too-deep-lists-new": files(OLD + lists(496), OLD),
    "ratchet-deep-lists-spec": files(spec=SPEC + lists(494)),
    "ratchet-too-deep-lists-spec": files(spec=SPEC + lists(495)),
    "ratchet-deep-spec": files("", "", nested(995, '{direction = "up"}')),
    "ratchet-too-deep-spec": files("", "", nested(996, '{direction = "up"}')),
    "ratchet-deep-bad-spec": files(spec=nested(994)),
    "ratchet-too-deep-bad-spec": files(spec=nested(995)),
    "ratchet-approved": approved("new.toml:mutants", "new.toml:skips"),
    "ratchet-approved-one": approved("new.toml:mutants"),
    "ratchet-approved-other-file": approved("old.toml:mutants", "mutants", "new.toml:"),
    "ratchet-approved-kind": approved("new.toml:mutants", kind="suppression"),
    "ratchet-approved-agent-only": approved("new.toml:mutants", human=None),
    "ratchet-approved-not-needed": approved("new.toml:mutants", new=OLD),
    "ratchet-stale-result": stale_result,
    "ratchet-places": places,
    "ratchet-usage": baselines.usage(["ratchet"], ["ratchet", "--old", "a"], ["ratchet", "--old", "a", "--new", "b", "--spec", "c", "d"],
                                     ["ratchet", "--old", "a", "--new", "b", "--spec"]),
}
