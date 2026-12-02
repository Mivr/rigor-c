"""Cases of the snapshots a grade takes of its witness, perf and oracle bundles: the copy, the load of the copy, and its digest."""

import os

import command_checks as checks
import command_judged
import differential_oracle
import differential_perf
import differential_witness

LISTED = ["//core:core", "//util:util"]
# {kind: (the judge whose cases have such bundles, their directory, a directory of files inside, the product they are for)}
KINDS = {"witness": (differential_witness, "witness", "bundle/files/core/", "p"), "perf": (differential_perf, "bundle", "bundle/gen/", "p"),
         "oracle": (differential_oracle, "bundle", "bundle/files/", "canary")}


def snapshot(world, source="bundle", destination="copy", kind="witness", product=None, listed=LISTED):
    return world.probe("bundle-snapshot", {"source": source and world.at(source), "destination": world.at(destination), "kind": kind,
                                           "product": KINDS[kind][3] if product is None else product, "listed": listed})


def alone(case):
    case.stand_in_only = True
    return case


def of_the_judges():
    """One case for every different bundle of the judges' cases."""
    found, seen = {}, set()
    for kind, (module, directory, _, _) in KINDS.items():
        for name, case in module.CASES.items():
            parts = [sorted((key, value) for key, value in (case.get(part) or {}).items() if key.startswith(directory)) for part in ("files", "links")]
            key = repr((kind, parts, sorted(name for name in case.get("dirs") or [] if name.startswith(directory))))
            if key not in seen and any(path.startswith(directory + "/") for path in list(case["files"]) + list(case.get("links") or {}) + list(case.get("dirs") or [])):
                found["judged-" + name] = judged(case, kind)
            seen.add(key)
    return found


def judged(case, kind):
    directory = KINDS[kind][1]

    def made(world):
        kept = dict(case, files={name: data for name, data in case["files"].items() if name.startswith(directory + "/")})
        checks.placed(world, kept)
        return [snapshot(world, directory, kind=kind)]
    made.case, made.kind = case, kind
    return alone(made)


def good(world, kind):
    files = {"witness": differential_witness.witness, "perf": differential_perf.bundle, "oracle": lambda: differential_oracle.oracle_case()["files"]}[kind]()
    for name, data in files.items():
        if name.startswith(KINDS[kind][1] + "/"):
            world.write("bundle/" + name.split("/", 1)[1], data)
    world.hidden.append("bundle")


def changed(*changes, hidden=(), **request):
    """The three bundles after CHANGES, each a function of the world and of the directory the bundle's files are in."""
    def case(world):
        runs = []
        for kind in KINDS:
            good(world, kind)
            for change in changes:
                change(world, KINDS[kind][2])
            os.rename(world.at("bundle"), world.at(kind))
            runs.append(snapshot(world, kind, "copy-" + kind, kind, **request))
        world.hidden += [*KINDS, *hidden]
        return runs
    return alone(case)


def special(world, inside):
    os.mkfifo(world.at(inside + "pipe"))


def odd_names(world, inside):
    for name in ("\udcff.c", "é.c", "😀.c", ".c", "a b.c", "new\nline", "-", "'", '"'):
        world.write(inside + name, name.encode("utf-8", "surrogateescape"))


def two_links(world, inside):
    """Which of two refused names is reported: the order is that of the decoded names."""
    for name in ("\udcff", "￿", "\U00010000", ""):
        world.link(inside + name, "x")


def deep(world, inside):
    world.write(inside + "/".join("d%d" % i for i in range(300)) + "/x.c", "x")


def in_the_way(world, inside):
    world.mkdir("copy-witness/x")
    world.write("copy-perf", "x")
    if world.missing("copy-oracle"):
        world.link("copy-oracle", "gone")


def nowhere(world):
    good(world, "witness")
    world.link("linked", "bundle")
    world.link("broken", "gone")
    world.write("file", "x")
    world.hidden += ["linked", "broken", "file"]
    runs = [snapshot(world, source, "copy-" + kind, kind) for kind in KINDS for source in (None, "gone", "linked", "broken", "file", "file/below", "linked/files", "")]
    return runs + [snapshot(world, "bundle", "no/copy"), snapshot(world, "bundle/", "with-slash"), snapshot(world, "./bundle/../bundle", "with-dots")]


def perf_expected(world):
    good(world, "perf")
    world.write("bundle/perf.toml", differential_perf.bundle_toml([differential_perf.bundle_target(), differential_perf.bundle_target('"b"', '"//util:util"')]))
    return [snapshot(world, "bundle", "copy-%d" % i, "perf", product, listed)
            for i, (product, listed) in enumerate((("p", LISTED), ("q", LISTED), ("é'", []), ("p", []), ("p", LISTED[:1]), ("p", LISTED[1:]), ("p", LISTED + ["x"] + LISTED)))]


def oracle_expected(world):
    good(world, "oracle")
    return [snapshot(world, "bundle", "copy-%d" % i, "oracle", product) for i, product in enumerate(("canary", "p", "", "é'", "canar", "Canary"))]


CASES = {
    "bundle-good": changed(),
    "bundle-nowhere": alone(nowhere),
    "bundle-expected": alone(perf_expected),
    "bundle-expected-oracle": alone(oracle_expected),
    "bundle-pipe": changed(special),
    "bundle-link": changed(lambda world, inside: world.link(inside + "alias", "x")),
    "bundle-linked-directory": changed(lambda world, inside: world.link("bundle/extra", "gen")),
    "bundle-two-links": changed(two_links),
    "bundle-odd-names": changed(odd_names),
    "bundle-not-utf8-directory": changed(lambda world, inside: world.write(inside + "\udcff/x", "x")),
    "bundle-deep": changed(deep),
    "bundle-empty-directory": changed(lambda world, inside: world.mkdir(inside + "none")),
    "bundle-extra-file": changed(lambda world, inside: world.write("bundle/extra", "x")),
    "bundle-more-files": changed(lambda world, inside: [world.write(inside + name, name) for name in ("a/b", "a.c", "a-b", "a/c/d", "Z")]),
    "bundle-destination": changed(in_the_way),
    "bundle-large": changed(lambda world, inside: world.write(inside + "large", "x" * 3000001), hidden=["copy-" + kind for kind in KINDS]),
    "bundle-executable": changed(lambda world, inside: os.chmod(world.write(inside + "run", "x"), 0o755)),
    **command_judged.kept("bundles", of_the_judges()),
}
