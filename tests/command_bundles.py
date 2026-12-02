"""Cases of the snapshots a grade takes of its witness and perf bundles: the copy, the load of the copy, and its digest."""

import os

import command_checks as checks
import differential_perf
import differential_witness

LISTED = ["//core:core", "//util:util"]


def snapshot(world, source="bundle", destination="copy", perf=False, product="p", listed=LISTED):
    return world.probe("bundle-snapshot", {"source": source and world.at(source), "destination": world.at(destination), "perf": perf, "product": product, "listed": listed})


def alone(case):
    case.stand_in_only = True
    return case


def of_the_judges():
    found = {}
    for module, directory in ((differential_perf, "bundle"), (differential_witness, "witness")):
        for name, case in module.CASES.items():
            if any(path.startswith(directory + "/") for path in list(case["files"]) + list(case.get("links") or {}) + list(case.get("dirs") or [])):
                found["judged-" + name] = judged(case, directory)
    return found


def judged(case, directory):
    def made(world):
        kept = dict(case, files={name: data for name, data in case["files"].items() if name.startswith(directory + "/")})
        checks.placed(world, kept)
        return [snapshot(world, directory, perf=directory == "bundle")]
    made.case, made.directory = case, directory
    return alone(made)


def good(world, perf):
    files = differential_perf.bundle() if perf else {name.replace("witness/", "bundle/", 1): data for name, data in differential_witness.witness().items()}
    for name, data in files.items():
        world.write(name, data)
    world.hidden.append("bundle")


def changed(*changes, hidden=(), **request):
    """Both bundles after CHANGES, each a function of the world and of the directory the bundle's files are in."""
    def case(world):
        runs = []
        for perf in (False, True):
            good(world, perf)
            for change in changes:
                change(world, "bundle/gen/" if perf else "bundle/files/core/")
            os.rename(world.at("bundle"), world.at("perf" if perf else "witness"))
            runs.append(snapshot(world, "perf" if perf else "witness", "copy-%d" % perf, perf, **request))
        world.hidden += ["perf", "witness", *hidden]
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
    world.mkdir("copy-0/x")
    world.write("copy-1", "x")


def nowhere(world):
    good(world, False)
    world.link("linked", "bundle")
    world.link("broken", "gone")
    world.write("file", "x")
    world.hidden += ["linked", "broken", "file"]
    runs = [snapshot(world, source, "copy-%d" % perf, perf) for perf in (False, True) for source in (None, "gone", "linked", "broken", "file", "file/below", "linked/files", "")]
    return runs + [snapshot(world, "bundle", "no/copy"), snapshot(world, "bundle/", "with-slash"), snapshot(world, "./bundle/../bundle", "with-dots")]


def perf_expected(world):
    good(world, True)
    world.write("bundle/perf.toml", differential_perf.bundle_toml([differential_perf.bundle_target(), differential_perf.bundle_target('"b"', '"//util:util"')]))
    return [snapshot(world, "bundle", "copy-%d" % i, True, product, listed)
            for i, (product, listed) in enumerate((("p", LISTED), ("q", LISTED), ("é'", []), ("p", []), ("p", LISTED[:1]), ("p", LISTED[1:]), ("p", LISTED + ["x"] + LISTED)))]


CASES = {
    "bundle-good": changed(),
    "bundle-nowhere": alone(nowhere),
    "bundle-expected": alone(perf_expected),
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
    "bundle-large": changed(lambda world, inside: world.write(inside + "large", "x" * 3000001), hidden=("copy-0", "copy-1")),
    "bundle-executable": changed(lambda world, inside: os.chmod(world.write(inside + "run", "x"), 0o755)),
    **of_the_judges(),
}
