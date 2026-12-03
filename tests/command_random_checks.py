"""Random inputs of the standalone checks and of the bundle snapshots: the judges' own cases with a few values changed, and
random changes of suppressed lines, for `tests/command_fuzz.py`."""

import json
import os
import subprocess
import tempfile

import command_approvals as approvals
import command_bundles as bundles
import command_checks as checks
import command_mutants as mutants
import command_random as common
import differential_suppressions as lines

HERE = os.path.dirname(os.path.abspath(__file__))


def first_exits(group):
    """{case: the exit code of its first run} of the recorded cases of a group: checks, mutants or bundles."""
    exits = {}
    with tempfile.TemporaryDirectory() as scratch:
        for name in sorted(os.listdir(os.path.join(HERE, "cases", "command"))):
            if name == group + ".cases" or name.startswith(group + "-"):
                opened = os.path.join(scratch, name)
                subprocess.run([os.path.join(HERE, "replay"), "open", os.path.join(HERE, "cases", "command", name), opened], check=True)
                for case in os.listdir(os.path.join(opened, "after")):
                    with open(os.path.join(opened, "after", case, "work", "1.exit"), encoding="utf-8") as handle:
                        exits[case] = int(handle.read())
    return exits


# {group: ([a case whose inputs are good], [every case])}
CASES = {}
for group, found in (("checks", checks.of_the_judges()), ("mutants", mutants.of_the_judge()), ("bundles", bundles.of_the_judges())):
    exits = first_exits(group)
    for name, made in found.items():
        good, every = CASES.setdefault(made.case["gate"] if group == "checks" else group, ([], []))
        every.append(made)
        if exits.get(name, 2) != 2:
            good.append(made)
LABELS = ("//core:core", "//app:app", "//lib:lib", "gate//ctest:ctest", "gate//third_party/lvgl:lvgl", "//core:core_test", "core/a.c", "a.c", "c_binary", "c_test", "c_library",
          "read", "malloc", "pure", "adapter", "L2", "L3")
NUMBERS = (0, 1, 2, 7, 39, 40, 41, 400, 2 ** 31, 2 ** 63 - 1, 2 ** 70)
SETTINGS = ('profile = "pure"', 'profile = ["adapter", "pure"]', 'level = "L2"', "guards = 2", "guards = -1", "guards = true", "allow_unions = true", "x = 1", 'third_party = ["gate//third_party/lvgl:lvgl"]',
            'cast_module = "//core:core"', 'trusted = ["//lib:lib"]', 'allow_unions = ["//core:core"]', "profile = []")
TABLES = ("[global]", "[module]", '[module."//core:core"]', '[module."//app:app"]', '[module."//lib:lib"]', '[module."//gone:gone"]', "[module.bad]", "[sim]", "[[module]]")


def places(value):
    """Every place in a JSON value as (container, key)."""
    for key in (list(value) if isinstance(value, dict) else range(len(value)) if isinstance(value, list) else ()):
        yield value, key
        yield from places(value[key])


def change_one(document, rng):
    holder, key = rng.choice(list(places(document)) or [([0], 0)])
    kind = rng.random()
    if kind < 0.1:
        del holder[key]
    elif kind < 0.5 and isinstance(holder, list):
        holder.append(holder[key])
    elif kind < 0.85 and isinstance(holder[key], str):
        holder[key] = rng.choice(LABELS)
    elif kind < 0.9 and type(holder[key]) is int:
        holder[key] = rng.choice(NUMBERS)
    else:
        holder[key] = rng.choice(common.VALUES)


def changed_json(data, rng):
    try:
        document = json.loads(data)
        for _ in range(rng.choice((1, 1, 1, 2))):
            change_one(document, rng)
        return common.text_of(document).encode("utf-8", "surrogatepass")
    except (ValueError, RecursionError):   # not JSON, or nested too deep for this program
        return common.mutate(data, rng)


def changed_policy(data, rng):
    written = data.split(b"\n")
    for _ in range(rng.choice((1, 1, 2, 3))):
        at = rng.randint(0, len(written))
        written[at:at + rng.choice((0, 0, 1))] = [rng.choice(SETTINGS if rng.random() < 0.6 else TABLES).encode()]
    return b"\n".join(written)


def changed(name, data, rng):
    data = data.encode("utf-8", "surrogateescape") if isinstance(data, str) else data
    if rng.random() < 0.2:
        return common.mutate(data, rng)
    return changed_json(data, rng) if name.endswith(".json") else changed_policy(data, rng) if name.endswith(".toml") else common.mutate(data, rng)


def random_case(gate):
    """A case of GATE's judge with up to three of its files changed."""
    def world_of(world, rng):
        case, _ = some_case(gate, rng)
        checks.placed(world, case)
        return checks.COMMANDS[gate](world, case)
    return world_of


def some_case(group, rng, of=lambda name: True):
    """A case of GROUP with up to three of its files whose names are OF the command changed, and what made it."""
    made = rng.choice(CASES[group][rng.random() < 0.15])
    case = dict(made.case, files=dict(made.case["files"]))
    names = sorted(name for name in case["files"] if of(name))
    for name in rng.sample(names, min(len(names), rng.choice((0, 1, 1, 1, 2)))):
        case["files"][name] = changed(name, case["files"][name], rng)
    return case, made


def random_mutants(world, rng):
    return mutants.judged(some_case("mutants", rng, lambda name: name.split("/")[0] in ("reports", "perf"))[0])(world)


def random_bundle(world, rng):
    """A bundle with files changed, added, linked or taken away."""
    case, made = some_case("bundles", rng, lambda name: name.startswith(("bundle/", "witness/")))
    runs = bundles.judged(case, made.kind)(world)
    directory, place = bundles.KINDS[made.kind][1:3]
    inside = [directory + "/", directory + place[len("bundle"):]]
    for _ in range(rng.choice((0, 0, 1, 2))):
        name = rng.choice(inside) + rng.choice(("a", "b/c", "\udcff", "é", "core", "core/x.c", "z/y/x"))
        if os.path.lexists(world.at(name)):
            continue   # to write to a pipe would wait for its reader
        kind = rng.random()
        try:
            if kind < 0.5:
                world.write(name, "x")
            elif kind < 0.7:
                world.mkdir(name)
            else:
                (world.link(name, "gone") if kind < 0.9 else os.mkfifo(os.fsencode(world.at(name))))
        except OSError:
            pass   # the place is taken
    return runs


def random_guards(world, rng):
    """Counts of lines and sites around the budget and the cap."""
    labels = rng.sample(("//p:a", "//p:b", "//q:c", "gate//rt:r"), rng.randint(1, 3))
    kinds = {label: rng.choice(("c_library", "c_library", "c_binary", "c_test")) for label in labels}
    facts = [checks.guarded(label, [("p/%s.c" % rng.choice("xyz"), rng.randint(1, 4)) for _ in range(rng.randint(0, 6))], kinds[label]) for label in labels]
    structures = [checks.lined(label, {"p/%s.c" % name: rng.choice((1, 39, 40, 41, 80, 400)) for name in rng.sample("xyz", rng.randint(1, 3))}, kinds[label])
                  for label in labels if rng.random() < 0.9]
    policy = "".join('[module."%s"]\n%s' % (label, "guards = %s\n" % rng.choice((-1, 0, 1, 2, 3, 6, "1.0", '"2"')) if rng.random() < 0.6 else "")
                     for label in labels + ["//gone:gone"] if rng.random() < 0.8)
    return checks.guards(facts, structures or [checks.lined("//x:x", {"p/x.c": 1})], policy)(world)


def some_lines(rng):
    pool = lines.RED + lines.GREEN + lines.LATIN + lines.TOKEN_LINES
    pieces = [rng.choice(pool) if rng.random() < 0.7 else common.mutate(rng.choice(pool), rng) for _ in range(rng.choice((0, 1, 3, 10)))]
    return b"\n".join(pieces) + rng.choice((b"", b"\n", b"\n"))


def random_suppressions(world, rng):
    """Two commits of suppressed lines and artifacts, and approvals for some of them."""
    names = ("a.c", "b.h", "doc.md", "x_fuzz.c", "BUCK", "tests/t.c", "lib.so", "x.a", "é.c", "approvals/%s.json" % ("0" * 64), "gate/x.c", "a b.py", "s.sh")
    before, after = ({name: some_lines(rng) for name in rng.sample(names, rng.randint(0, 4))} for _ in range(2))

    def given(made):
        for _ in range(rng.randint(0, 3)):
            scope = "%s:%d-%s" % (rng.choice(names), rng.randint(1, 5), rng.choice(("nolint", "nosec", "coverity", "lint", "x")))
            approvals.put(made, approvals.canonical(approvals.approval(made, scope=scope)), sign_with=rng.choice(("agent",) * 6 + ("stranger",)))
        return checks.signed(made)
    return checks.changed(before, after, [], given)(world)


GROUPS = {"facts": random_case("semantic-suppressions"), "symbols": random_case("symbols"), "modes": random_case("mode-divergence"), "structure": random_case("structure"),
          "buckfiles": random_case("buckfiles"), "policy-check": random_case("applicability"), "guards": random_guards, "suppressions": random_suppressions, "fuzz": random_case("fuzz"), "sim": random_case("sim"), "oracle": random_case("oracle"),
          "mutants": random_mutants, "bundles": random_bundle}
