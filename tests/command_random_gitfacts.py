"""Random histories, merge bases with frozen interfaces, and answers of a scripted git, for `rigor gitfacts`."""

import os
import shutil

import command_frozen as frozen
import command_gitfacts as gitfacts
import command_random as common

NAMES = ("a.c", "core/a.c", "core/b", "core/b/c.h", "core/b/d e.c", "core/skipped/x.c", "core", "x\ty", 'q"', "\udcff.c", "é.c", "core/\udc80\n.c", "BUCK", "-x")
LINES = (b"a\n", b"b\n", b"+ x\n", b"- y\n", b"@@ -1 +1 @@\n", b"diff --git a/a.c b/a.c\n", b"\n", b"\r\n", b"\x00\xff\n", b"no end", b"\\ No newline\n", b"\xc3\xa9\n")


def clear(path):
    if os.path.islink(path) or os.path.isfile(path):
        os.unlink(path)
    elif os.path.isdir(path):
        shutil.rmtree(path)


def some_file(world, name, rng):
    """Put a file, a link or nothing at NAME; what is in the way goes."""
    place = world.at("repo/" + name)
    parent = os.path.dirname(place)
    while not os.path.isdir(parent):
        clear(parent)
        parent = os.path.dirname(parent)
    clear(place)
    kind = rng.random()
    if kind < 0.1:
        world.link("repo/" + name, rng.choice(("a.c", "core", "gone", "é")))
    elif kind < 0.8:
        world.write("repo/" + name, b"".join(rng.choice(LINES) for _ in range(rng.choice((0, 1, 3, 12)))))
        os.chmod(place, rng.choice((0o644, 0o644, 0o755)))


def some_commit(world, rng):
    for name in rng.sample(NAMES, rng.choice((0, 1, 2, 5))):
        some_file(world, name, rng)
    world.git("add", "-A")
    if rng.random() < 0.15:
        world.git("update-index", "--add", "--replace", "--cacheinfo", "160000,%s,%s" % (rng.choice("123") * 40, rng.choice(("sub", "core/sub"))))
    world.git("commit", "-q", "--allow-empty", "-m", "c")
    return world.git("rev-parse", "HEAD")


def history(world, rng):
    """Two commits of a random history, with and without a product's layout."""
    gitfacts.start(world, {})
    world.git("checkout", "-q", "-B", "main")
    commits = [some_commit(world, rng) for _ in range(rng.randint(2, 4))]
    if rng.random() < 0.3:
        world.git("checkout", "-q", "-f", "-b", "side", commits[0])
        commits.append(some_commit(world, rng))
    base, head = rng.choice(commits), rng.choice(commits)
    layout = gitfacts.PRODUCT.replace("core/**", rng.choice(("**", "core/*", "core/**", "*.c")))
    return [gitfacts.gitfacts(world, base, head), gitfacts.gitfacts(world, base, head, "more", product=gitfacts.product(world, layout))]


def answers(world, rng):
    """A git that gives one or two damaged answers."""
    given = dict(gitfacts.ANSWERS if rng.random() < 0.5 else {**gitfacts.ANSWERS, **gitfacts.BOTH})
    for key in rng.sample(sorted(given), rng.choice((0, 1, 1, 2))):
        data = common.mutate(given[key].encode("latin-1"), rng)
        given[key] = data.decode("latin-1") if rng.random() < 0.95 else [rng.choice((1, 128)), "", data.decode("latin-1")]
    return gitfacts.answered(given)(world)



JUDGED = [case for case in frozen.of_the_judge().values()]
PIECES = ('"//contracts/clock:clock"', '":clock"', '"//lib/base:base"', '"//parts/cart:cart"', 'headers = ["clock.h"]', 'headers = glob(["*.h"])', 'headers = ["BUCK", "gone.h"]',
          'glob(["*.h", "src/*"]) + ["x.h"]', "exported_deps = ", "deps = ", "runtime = ", "c_library(", "c_catalog(", "c_enum(", "c_test(", 'name = "base"', 'name = "clock"', "[]", ")", "\n", "x")
CONFIGS = ('contract = ["//contracts/**"]', 'frozen = ["//lib/**", "//parts/**"]', 'frozen = ["//lib/base:base"]', 'fake = ["//contracts/clock:fake"]', 'component = ["//**"]', "frozen = []", "[modules]",
           "[tests]", 'frozen = ["low"]')


def changed_build(text, rng):
    """A build file with a word or two of it in the place of others, or with random bytes."""
    if rng.random() < 0.3:
        return common.mutate(text, rng)
    text = text.decode("utf-8", "surrogateescape")
    for _ in range(rng.choice((1, 1, 2))):
        old = [piece for piece in PIECES if piece in text]
        at = text.index(rng.choice(old)) if old else 0
        end = at + rng.choice([len(piece) for piece in PIECES if text.startswith(piece, at)] or [0])
        text = text[:at] + rng.choice(PIECES) + text[rng.choice((at, end, end)):]
    return text.encode("utf-8", "surrogateescape")


def changed_tree(tree, rng):
    tree = dict(tree)
    builds = sorted(name for name in tree if name.endswith("BUCK"))
    for name in rng.sample(builds, min(len(builds), rng.choice((0, 1, 1, 2)))):
        tree[name] = changed_build(tree[name], rng)
    for name in rng.sample(sorted(tree), min(len(tree), rng.choice((0, 0, 1, 3)))):
        tree.pop(name)
    for name in rng.sample(("lib/base/x.h", "contracts/clock/é.h", "contracts/clock/x.h", "lib/BUCK", "BUCK", "contracts/BUCK", "parts/cart/src/BUCK"), rng.choice((0, 0, 1, 2))):
        tree[name] = rng.choice(list(tree.values()) or [b"x"])
    return tree


def interfaces(world, rng):
    """The product of a judge's case with its build files, its tree and its gate files changed."""
    case = rng.choice(JUDGED)
    beside = dict(case.beside) if rng.random() < 0.3 else dict(frozen.FREEZES)
    for name in sorted(beside):
        if rng.random() < 0.2:
            beside[name] = common.mutate(beside[name].encode() if isinstance(beside[name], str) else beside[name], rng)
        elif rng.random() < 0.3:
            beside[name] = "[modules]\n" + "".join(line + "\n" for line in rng.sample(CONFIGS, rng.randint(1, 3)))
    return frozen.frozen(beside, [changed_tree(tree, rng) for tree in case.found])(world)


def frozen_answers(world, rng):
    """A git that gives one or two damaged answers about the merge base."""
    given = dict(frozen.ANSWERS)
    for key in rng.sample(sorted(given), rng.choice((1, 1, 2))):
        data = common.mutate(given[key].encode("latin-1"), rng)
        given[key] = data.decode("latin-1")
    return frozen.answered(given)(world)


GROUPS = {"frozen": interfaces, "frozen-answers": frozen_answers, "gitfacts": history, "gitfacts-answers": answers}
