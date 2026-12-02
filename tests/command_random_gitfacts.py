"""Random histories, and random answers of a scripted git, for `rigor gitfacts`."""

import os
import shutil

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


GROUPS = {"gitfacts": history, "gitfacts-answers": answers}
