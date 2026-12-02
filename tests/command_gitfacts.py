"""Cases of `rigor gitfacts`: the situations of the gate's test_gitfacts, and answers git never gives, from a scripted one."""

import json
import os

import command_baselines as baselines
from command_world import DEFAULT_PATH, NO_PATHS

PRODUCT = 'name = "p"\n[layout]\ninclude = ["core/**"]\nexclude = ["core/skipped/**"]\n'
ODD_NAMES = ["tab\tname.c", 'quo"te.c', "back\\slash.c", "new\nline.c", "café.c", "bad\udcff.c", "sp ace.c", "a b/c b.c", "x b/y.c", "del\x7f.c", "bell\x07.c",
             "-dash.c", ":colon.c", "\x01\x1f.c", "diff --git a/x b/x"]


def gitfacts(world, base, head, directory="facts", **extra):
    command = ["gitfacts", "--repo", world.at(extra.pop("repo", "repo")), "--base", base, "--head", head, "--dir", world.at(directory)]
    return command + [word for name, value in extra.items() for word in ("--" + name, value)]


def start(world, files):
    world.watch_git()
    world.start_repo()
    for name, data in files.items():
        world.write("repo/" + name, data)
    return world.commit("base")


def remove(world, name):
    os.unlink(world.at("repo/" + name))


def submodule(world, name, commit):
    world.git("add", "-A")
    world.git("update-index", "--add", "--cacheinfo", "160000,%s,%s" % (commit, name))
    world.git("commit", "-q", "-m", "submodule")
    return world.git("rev-parse", "HEAD")


def product(world, text=PRODUCT):
    return world.write("products/p/product.toml", text)


def between(before, after, removed=(), also=None, **extra):
    """The history from the files BEFORE to the files AFTER."""
    def case(world):
        base = start(world, before)
        for name in removed:
            remove(world, name)
        for name, data in after.items():
            world.write("repo/" + name, data)
        if also is not None:
            also(world)
        head = world.commit("head")
        return [gitfacts(world, base, head, **{name: value(world) if callable(value) else value for name, value in extra.items()})]
    return stand_in(case)


def stand_in(case):
    case.stand_in_only = True
    return case


@stand_in
def odd_changes(world):
    base = start(world, {"mode.sh": "x\n", "gone.c": "bye\n", "mod.c": "a\nb\nc\nd\n", "dir/f.c": "file under a directory\n", "file": "becomes a directory\n",
                         "type.c": "becomes a symlink\n", "crlf.c": "one\r\n"})
    for name in ODD_NAMES:
        world.write("repo/" + name, b"// NOLINT\n" + os.fsencode(name) + b"\n")
    os.chmod(world.at("repo/mode.sh"), 0o755)
    for name in ("gone.c", "dir/f.c", "file", "type.c"):
        remove(world, name)
    os.rmdir(world.at("repo/dir"))
    for name, data in {"mod.c": "a\nB\nc\nd\ne\n+++ x\n--- y\n@@ -1 +1 @@\n", "dir": "became a file\n", "file/inner.c": "inner\n", "crlf.c": "one\r\ntwo\r\n",
                       "bin.dat": b"\x00\x01\n\x00// NOLINT\n\xff\x80", "nonl.c": "no newline", "empty.c": b""}.items():
        world.write("repo/" + name, data)
    world.link("repo/type.c", "mod.c")
    world.link("repo/link", "-Wno-error")
    head = submodule(world, "sub", "1" * 40)
    return [gitfacts(world, base, head)]


@stand_in
def modified_submodule(world):
    start(world, {"run.sh": "x\n"})
    base = submodule(world, "sub", "1" * 40)
    os.chmod(world.at("repo/run.sh"), 0o755)
    return [gitfacts(world, base, submodule(world, "sub", "2" * 40))]


def became_files(world):
    os.rmdir(world.at("repo/d"))
    world.write("repo/d", "now a file\n")


def hostile_config(world):
    for key, value in (("core.quotePath", "false"), ("diff.noprefix", "true"), ("diff.mnemonicPrefix", "true"), ("color.ui", "always"),
                       ("diff.external", "/bin/false"), ("diff.renames", "copies"), ("diff.context", "3")):
        world.git("config", key, value)


@stand_in
def replaced(world):
    """Replace objects and grafts of the repository are not followed."""
    base = start(world, {"a.c": "a\n"})
    world.write("repo/a.c", "b\n")
    head = world.commit("head")
    world.git("replace", world.git("rev-parse", head + ":a.c"), world.git("rev-parse", base + ":a.c"))
    world.write("repo/.git/info/grafts", head + "\n")
    return [gitfacts(world, base, head, product=product(world, PRODUCT.replace("core/**", "**")))]


@stand_in
def planted(world):
    base = start(world, {"a.c": "a\n"})
    world.write("repo/a.c", "b\n")
    head = world.commit("head")
    world.environment = {"PATH": DEFAULT_PATH}
    return world.planted(gitfacts(world, base, head, "facts"), NO_PATHS)


@stand_in
def hiding_config(world):
    """With this configuration git shows only the changes below `repo/`, so the Python gate sees none."""
    base = start(world, {"a.c": "a\n", "repo/b.c": "b\n"})
    world.write("repo/a.c", "// NOLINT\n")
    head = world.commit("head")

    def hide(_environment):
        world.git("config", "core.worktree", world.root)
        world.git("config", "diff.relative", "true")
    world.worsen = hide
    return [gitfacts(world, base, head)]


@stand_in
def partial_clone(world):
    """A file is missing. The configuration of a partial clone names a command that git runs to fetch it."""
    head = start(world, {"core/a.c": "a\n"})
    blob = world.git("rev-parse", head + ":core/a.c")
    os.unlink(world.at("repo/.git/objects/%s/%s" % (blob[:2], blob[2:])))

    def promise(_environment):
        world.write("repo/.git/config", '[core]\nrepositoryformatversion = 1\n[extensions]\npartialClone = origin\n[remote "origin"]\npromisor = true\n'
                    'url = %s\nuploadpack = "touch %s; false"\n' % (world.at("repo"), world.at("fetched")))
    world.worsen = promise
    return [gitfacts(world, head, head, product=product(world))]


@stand_in
def revisions(world):
    first = start(world, {"a.c": "a\n"})
    world.git("checkout", "-q", "-b", "side")
    world.write("repo/b.c", "b\n")
    world.commit("side")
    world.git("checkout", "-q", "main")
    world.write("repo/a.c", "a\nc\n")
    head = world.commit("main")
    world.git("checkout", "-q", "--orphan", "alone")
    world.commit("alone")
    world.write("notes", "x")
    world.mkdir("present")
    pairs = [("side", "main"), ("main", "side"), (first[:12], "HEAD~0"), (head, head), ("nope", head), (first, "nope"), ("nope", "nothing"), ("alone", "main"), ("", head),
             ("--all", head), (first, "é"), (first, "main:a.c"), (first, first + "^{tree}")]
    runs = [gitfacts(world, base, tip, "facts-%d" % i) for i, (base, tip) in enumerate(pairs)]
    return runs + [gitfacts(world, first, head, "present"), gitfacts(world, first, head, "present"), gitfacts(world, first, head, "notes"),
                   gitfacts(world, first, head, "notes/x"), gitfacts(world, first, head, "new/below/this"), gitfacts(world, first, head, ""),
                   gitfacts(world, first, head, "other", repo="nowhere"), gitfacts(world, first, head, "other", repo="notes")]


@stand_in
def products(world):
    base = start(world, {"core/a.c": "a\n", "core/bad\udcff.c": b"\xff latin\n", "core/skipped/b.c": "b\n", "docs/x.md": "x\n", "core/run.sh": "x\n", "core/BUCK": "y\n"})
    os.chmod(world.at("repo/core/run.sh"), 0o755)
    world.link("repo/core/link.c", "a.c")
    world.write("repo/core/a.c", "a\n// NOLINT\n")
    world.write("repo/docs/x.md", "more\n")
    head = submodule(world, "core/sub", "1" * 40)
    world.write("bad.toml", "name = ")
    world.write("nothing.toml", PRODUCT.replace("core/**", "none/**"))
    return [gitfacts(world, base, head, "facts-%d" % i, product=path) for i, path in
            enumerate((product(world), world.at("nothing.toml"), world.at("bad.toml"), world.at("none.toml"), world.at("repo"), ""))] + [gitfacts(world, head, head, "same")]


# --------------------------------------------------------------------------------------------- answers of a scripted git

SCRIPT = r'''#!%(python)s -IS
import json, sys
words = sys.argv[sys.argv.index("-C") + 2:]
while words[0] == "-c":
    words = words[2:]
asked = sys.stdin.buffer.read().decode("latin-1").split("\n")
more = words[1] if words[0] == "diff" else "".join(line[:1] for line in asked) if words[0] == "cat-file" else words[-1][:1]
answers = json.load(open(%(answers)r))
code, out, err = answers.get(words[0] + " " + more) or answers[words[0]]
sys.stdout.buffer.write(out.encode("latin-1"))
sys.stderr.buffer.write(err.encode("latin-1"))
sys.exit(code)
'''
OLD, NEW, BASE, HEAD = "1" * 40, "2" * 40, "b" * 40, "a" * 40
RAW = ":100644 100644 %s %s M\0" % (OLD, NEW)
PATCH = "diff --git a/a.c b/a.c\nindex 1..2 100644\n--- a/a.c\n+++ b/a.c\n@@ -1 +1,2 @@ f\n-old\n+new\n+more\n"
ANSWERS = {"rev-parse a": HEAD + "\n", "rev-parse b": BASE + "\n", "merge-base": "c" * 40 + "\n", "diff --raw": RAW + "a.c\0", "diff -U0": PATCH,
           "ls-tree": "100644 blob %s\ta.c\0" % NEW, "cat-file": "%s blob 4\nnew\n\n" % NEW}
BOTH = {"diff --raw": RAW + "a\0" + RAW + "b\0", "diff -U0": "diff --git a/a b/a\n@@ -1 +1 @@\n+x\ndiff --git a/b b/b\n@@ -1 +3 @@\n+y\n"}


def answered(answers):
    def case(world):
        given = {key: value if isinstance(value, list) else [0, value, ""] for key, value in {**ANSWERS, **answers}.items()}
        world.program("git", SCRIPT % {"python": world.python(), "answers": world.write("answers.json", json.dumps(given))})
        return [gitfacts(world, "base", "a", repo="")]
    return stand_in(case)


def answer(key, text):
    return answered({key: text})


def raw(text):
    return answer("diff --raw", text)


def patch(text):
    return answer("diff -U0", text)


def hunk(text):
    return patch("diff --git a/a.c b/a.c\n" + text)


def tree(text):
    return answer("ls-tree", text)


def blob(text):
    return answer("cat-file", text)


def failing(key, code=3):
    return answer(key, [code, "some", " bad \xff thing\n\n"])


CASES = {
    "gitfacts-usage": baselines.usage(["gitfacts"], ["gitfacts", "--repo", "r", "--base", "b", "--head", "h"], ["gitfacts", "--repo", "r", "--base", "b", "--head", "h", "--dir", "d", "x"],
                                      ["gitfacts", "--repo", "r", "--base", "b", "--head", "h", "--di", "d"]),
    "gitfacts-odd-changes": odd_changes,
    "gitfacts-submodule": modified_submodule,
    "gitfacts-directory-became-a-file": between({"d/f.c": "old\n", "d/g.c": "old\n", "e/h.c": "kept\n"}, {"d.c": "next to it\n"}, ("d/f.c", "d/g.c"), became_files),
    "gitfacts-file-became-a-directory": between({"d": "old\nlines\n"}, {"d/a": "x\n", "d/b": "y\n", "d.c": "z\n", "d/c/d": "w\n"}, ("d",)),
    "gitfacts-hostile-config": between({"a.c": "a\n"}, {"a.c": "a\nb\n", "café.c": "x\n", "tab\there.c": "y\n"}, (), hostile_config),
    "gitfacts-hostile-attributes": between({"a.c": "a\n"}, {"a.c": "a\nb\n", ".gitattributes": "* binary -diff export-ignore\n"}),
    "gitfacts-hiding-config": hiding_config,
    "gitfacts-partial-clone": partial_clone,
    "gitfacts-planted": planted,
    "gitfacts-replaced": replaced,
    "gitfacts-revisions": revisions,
    "gitfacts-products": products,
    "gitfacts-no-change": between({"a.c": "a\n"}, {}),
    "gitfacts-many": between({"f%d.c" % i: "old\n" for i in range(0, 300, 2)}, {"f%d.c" % i: "int f%d;\n" % i for i in range(300)}),
    "gitfacts-hunks": between({"a.c": "".join("%d\n" % i for i in range(50))}, {"a.c": "".join("%d\n" % i if i % 7 else "x\ny\n" for i in range(50))}),
    "answers-plain": answered({}),
    "answers-two": answered({**BOTH, "cat-file": "%s blob 0\n\n" % NEW}),
    "answers-out-of-order": answered({**BOTH, "diff --raw": RAW + "b\0" + RAW + "a\0"}),
    "answers-revision-odd": answer("rev-parse a", "abc\n"),
    "answers-revision-not-ascii": answer("rev-parse b", "\xff" * 40),
    **{"answers-%s-space-%s" % (name.replace(" ", "-"), after.encode("latin-1").hex()): answer(name, commit + after)
       for name, commit in (("rev-parse b", BASE), ("merge-base", "c" * 40)) for after in ("\n\x8b", "\x85", "\xc2\x85", "\xe2\x80\xa8", "\x1c\x0b \n", "\0", "\xa0\n")},
    "answers-revision-fails": failing("rev-parse a", 1),
    "answers-merge-base-odd": answer("merge-base", "C" * 40),
    "answers-merge-base-fails": failing("merge-base", 1),
    "answers-raw-fails": failing("diff --raw"),
    "answers-patch-fails": failing("diff -U0"),
    "answers-tree-fails": failing("ls-tree"),
    "answers-blobs-fail": failing("cat-file"),
    "raw-no-end": raw(RAW + "a.c"),
    "raw-unpaired": raw(RAW),
    "raw-no-colon": raw("100644 100644 1 2 M\0a.c\0"),
    "raw-empty-entry": raw("\0\0"),
    "raw-fields": raw(":100644 100644 1 M\0a.c\0"),
    "raw-more-fields": raw(RAW.replace(" M", "  M") + "a.c\0"),
    "raw-status": raw(RAW.replace("M", "R100") + "a.c\0"),
    "raw-status-empty": raw(RAW.replace("M", "") + "a.c\0"),
    "raw-status-not-ascii": raw(RAW.replace("M", "\xff") + "a.c\0"),
    "raw-odd-mode": raw(RAW.replace("100644", "\xff'") + "a.c\0"),
    "raw-odd-blob": raw(RAW.replace(NEW, "1\xff\xfe2") + "a.c\0"),
    "raw-short-blob": answered({"diff --raw": RAW.replace(NEW, "12") + "a.c\0", "cat-file": "12 blob 1\nx\n"}),
    "raw-deleted": answered({"diff --raw": RAW.replace("M", "D") + "a.c\0", "cat-file": "unread"}),
    "raw-empty": answered({"diff --raw": "", "diff -U0": ""}),
    "raw-empty-with-patch": raw(""),
    "raw-repeated": answered({"diff --raw": 2 * (RAW + "a.c\0"), "diff -U0": 2 * PATCH}),
    "patch-empty": patch(""),
    "patch-junk-first": patch("junk\n" + PATCH),
    "patch-blank-first": patch("\n" + PATCH),
    "patch-other-path": patch(PATCH.replace("a.c", "b.c")),
    "patch-one-more": patch(PATCH + "diff --git a/b b/b\n"),
    "patch-two-sections": patch(PATCH + PATCH.replace("new", "again")),
    "patch-no-newline": patch(PATCH[:-1]),
    "patch-blank-last": patch(PATCH + "\n"),
    "patch-two-blanks-last": patch(PATCH + "\n\n"),
    "patch-blank-line-between": patch(PATCH + "\n" + PATCH),
    "hunk-none": hunk("+++ x\n+added\n"),
    "hunk-one": hunk("@@ -0,0 +7 @@\n+x\n \n+y\n\\ No newline\n-z\n+w"),
    "hunk-bad": hunk("@@ -1 +1 @\n"),
    "hunk-bad-after": hunk("@@ -1 +1 @@\n+x\n@@@ -1 +1 @@\n"),
    "hunk-no-number": hunk("@@ - +1 @@\n"),
    "hunk-no-count": hunk("@@ -1, +1 @@\n"),
    "hunk-spaces": hunk("@@  -1 +1 @@\n"),
    "hunk-more-text": hunk("@@ -1,2 +3,4 @@@@ x\n+a\xff\n"),
    "hunk-space-number": hunk("@@ -1 + 1 @@\n"),
    "hunk-odd-line": hunk("@@ -1 +1 @@\n+x\nodd\n"),
    "tree-empty": tree(""),
    "tree-no-tab": tree("100644 blob %s a.c\0" % NEW),
    "tree-fields": tree("100644 blob\ta.c\0"),
    "tree-more-fields": tree("100644 blob %s 5\ta.c\0" % NEW),
    "tree-tab-in-path": tree("100644 blob %s\ta\tb\0\0\0" % NEW),
    "tree-no-end": tree("100644 blob %s\ta.c" % NEW),
    "tree-mode-not-ascii": tree("1\xff0 blob 2\ta\0"),
    "tree-kind-not-ascii": tree("1 \xe9 2\ta\0"),
    "tree-blob-not-ascii": tree("1 2 22\x80\ta\0"),
    "blob-missing": blob(NEW + " missing\n"),
    "blob-empty-answer": blob(""),
    "blob-other": blob("%s blob 4\nnew\n\n" % OLD),
    "blob-tree": blob("%s tree 4\nnew\n\n" % NEW),
    "blob-no-size": blob("%s blob \nnew\n\n" % NEW),
    "blob-size-text": blob("%s blob 4x\nnew\n\n" % NEW),
    "blob-size-signed": blob("%s blob +4\nnew\n\n" % NEW),
    "blob-size-zeros": blob("%s blob 0004\nnew\n\n" % NEW),
    "blob-size-long": blob("%s blob 99999999999999999999999999\nnew\n\n" % NEW),
    "blob-size-short": blob("%s blob 2\nnew\n\n" % NEW),
    "blob-cut": blob("%s blob 4\nnew\n" % NEW),
    "blob-cut-header": blob("%s blob 4" % NEW),
    "blob-more": blob("%s blob 4\nnew\n\n\n" % NEW),
    "blob-two-wanted": answered({**BOTH, "diff --raw": RAW + "a\0" + RAW.replace(NEW, OLD) + "b\0", "cat-file": "%s blob 1\nx\n%s blob 1\ny\n" % (OLD, NEW)}),
}
