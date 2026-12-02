"""Cases of `rigor gitfacts --product` for a product with frozen interfaces: the merge base's model is the one of the
judge's own cases (`differential_decoupling.py`), and a scripted git gives answers that git never gives."""

import json
import os

import command_baselines as baselines
import command_gitfacts as gitfacts
import command_judged
import differential_decoupling as judge

PRODUCT = 'name = "p"\n[layout]\ninclude = ["**"]\nexclude = ["skipped/**"]\n'
FREEZES = {"decoupling.toml": '[modules]\ncontract = ["//contracts/**"]\nfrozen = ["//lib/**"]\n'}
BESIDE = {"decoupling.toml": "config", "architecture.toml": "architecture"}

# The README's difference: Python reads one list more here, as the command is not as deep as the judge.
DIFFERENT = {"decoupling-joined-989", "decoupling-joined-glob-980"}


def merge_base(case, document):
    """The files of the merge base of a judge's case, or None when it has none."""
    value = document.get("frozen") if isinstance(document, dict) else None
    files = value.get("files") if isinstance(value, dict) else None
    if not isinstance(files, dict) or not all(isinstance(blob, str) and "gitfacts/blobs/" + blob in case["files"] for blob in files.values()):
        return None
    return {path: case["files"]["gitfacts/blobs/" + blob] for path, blob in files.items()}


def trees(case):
    """The head and the merge base of a judge's case."""
    head = {name[5:]: data for name, data in case["files"].items() if name.startswith("tree/")}
    try:
        base = merge_base(case, json.loads(case["files"].get("gitfacts/gitfacts.json", b"null")))
    except ValueError:
        base = None
    return [tree for tree in (head, base) if tree]


def product(world, beside, text=PRODUCT):
    """`product.toml` with the gate files BESIDE it."""
    for name, data in beside.items():
        world.write("products/p/" + name, data)
    world.hidden.append("products")
    return world.write("products/p/product.toml", text)


def frozen(beside, found, text=PRODUCT):
    """The facts of every tree of FOUND as its own merge base."""
    def case(world):
        world.watch_git()
        path = product(world, beside, text)
        runs = []
        for number, tree in enumerate(found):
            repo = "repo-%d" % number
            world.start_repo(repo)
            world.hidden.append(repo)
            for name, data in tree.items():
                world.write(repo + "/" + name, data)
            commit = world.commit("tree", repo)
            runs.append(gitfacts.gitfacts(world, commit, commit, "facts-%d" % number, repo=repo, product=path))
        return runs
    case.beside, case.found = beside, found
    return gitfacts.stand_in(case)


def is_new(seen, beside, tree):
    """Whether no other tree had the same names and build files; what a header says is not read here."""
    key = repr((sorted(beside.items()), sorted((name, data if name.endswith("BUCK") else b"") for name, data in tree.items())))
    if key in seen:
        return False
    seen.add(key)
    return True


def is_tree(names):
    """Whether git can hold a tree of these NAMES."""
    return all("\0" not in name and os.path.normpath(name) == name and not name.startswith(("/", "..")) for name in names)


def of_the_judge():
    """One command case for every different set of trees and gate files."""
    made, seen = {}, set()
    for name, case in judge.CASES.items():
        paths = {file: case["inputs"].get(role) for file, role in BESIDE.items()}
        beside = {file: case["files"][path] for file, path in paths.items() if path in case["files"]}
        found = [tree for tree in trees(case) if is_tree(tree) and is_new(seen, beside, tree)]
        if found and name not in DIFFERENT:
            made["judged-" + name] = frozen(beside, found)
    return made


def edited(changes, beside=FREEZES, text=PRODUCT):
    return frozen(beside, [judge.edited(changes)], text)


@gitfacts.stand_in
def history(world):
    """The merge base is neither the base nor the head, and the interface changed on both sides."""
    base = gitfacts.start(world, judge.SHOP)
    world.git("checkout", "-q", "-b", "side")
    world.write("repo/contracts/clock/clock.h", "int side;\n")
    side = world.commit("side")
    world.git("checkout", "-q", "main")
    world.write("repo/contracts/clock/clock.h", "int head;\n")
    world.write("repo/lib/base/BUCK", "broken(")
    head = world.commit("head")
    path = product(world, FREEZES)
    pairs = [(base, head), (side, head), (head, side), (head, head), (side, side)]
    return [gitfacts.gitfacts(world, first, second, "facts-%d" % i, product=path) for i, (first, second) in enumerate(pairs)]


@gitfacts.stand_in
def odd_files(world):
    """What the layout does not copy is not in the merge base's model: links, submodules, odd names, what it leaves out."""
    gitfacts.start(world, judge.SHOP)
    world.link("repo/lib/base/link.h", "base.h")
    world.link("repo/linked/BUCK", "../lib/base/BUCK")
    world.write("repo/skipped/BUCK", "broken(")
    world.write("repo/lib/base/\udcff.h", "x")
    world.write("repo/\udcff/BUCK", "broken(")
    world.write("repo/lib/base/é.h", "x")
    world.write("repo/lib/base/BUCK", judge.LOAD + judge.call("c_library", "base", headers=["base.h", "link.h", "é.h", "gone.h", "BUCK", "base.h", "../kit/kit.h"]))
    head = gitfacts.submodule(world, "lib/base/sub.h", "1" * 40)
    return [gitfacts.gitfacts(world, head, head, product=product(world, FREEZES))]


@gitfacts.stand_in
def places(world):
    """Where the gate files are looked for."""
    head = gitfacts.start(world, judge.SHOP)
    runs = []
    world.hidden += ["product.toml", "decoupling.toml", "products", "linked", "dir", "broken"]
    for name in ("product.toml", "products/p/product.toml", "dir/product.toml", "broken/product.toml", "linked/product.toml"):
        world.write(name, PRODUCT)
    for name in ("decoupling.toml", "products/p/decoupling.toml", "target"):
        world.write(name, FREEZES["decoupling.toml"])
    world.mkdir("dir/decoupling.toml")
    world.link("broken/decoupling.toml", "gone")
    world.link("linked/decoupling.toml", "../target")
    for place in ("product.toml", "./product.toml", "products/p/product.toml", "products/p/../p/product.toml", world.at("dir/product.toml"), "broken/product.toml", "linked/product.toml",
                  "products//p//product.toml", world.at("gone/product.toml")):
        runs.append(gitfacts.gitfacts(world, head, head, "facts-%d" % len(runs), product=place))
    return runs


@gitfacts.stand_in
def order(world):
    """Which of several faults is reported."""
    head = gitfacts.start(world, {"BUCK": "broken("})
    good, bad = product(world, {"decoupling.toml": "broken"}), world.write("products/q/product.toml", "broken")
    world.write("products/q/decoupling.toml", "broken")
    fine = world.write("products/r/product.toml", PRODUCT)
    world.write("products/r/decoupling.toml", FREEZES["decoupling.toml"])
    world.write("notes", "x")
    return [gitfacts.gitfacts(world, head, head, product=bad), gitfacts.gitfacts(world, "gone", "gone", product=good), gitfacts.gitfacts(world, "gone", "gone", product=fine),
            gitfacts.gitfacts(world, head, head, "notes", product=fine), gitfacts.gitfacts(world, head, head, product=fine)]


# --------------------------------------------------------------------------------------------- answers of a scripted git

BUILD = judge.LOAD + judge.call("c_library", "a", headers=["a.h", "b.h"])
USER = judge.LOAD + judge.call("c_library", "u", deps=["//lib:a"])
BLOBS = {"1" * 40: "old\n", "2" * 40: "new\n", "3" * 40: BUILD, "4" * 40: USER, "5" * 40: "int a;\n", "6" * 40: "int b;\n"}
FILES = {"lib/BUCK": "3", "user/BUCK": "4", "lib/a.h": "5", "lib/b.h": "6"}


def listed(files, mode="100644"):
    return "".join("%s blob %s\t%s\0" % (mode, blob * 40, path) for path, blob in files)


def batch(names, blobs=BLOBS):
    return "".join("%s blob %d\n%s\n" % (name * 40, len(blobs[name * 40]), blobs[name * 40]) for name in names)


ANSWERS = {"ls-tree a": listed([("a.c", "2")]), "ls-tree c": listed(sorted(FILES.items())), "cat-file 234": batch("234"), "cat-file 56": batch("56")}


def answered(answers):
    def case(world):
        given = {key: value if isinstance(value, list) else [0, value, ""] for key, value in {**gitfacts.ANSWERS, **ANSWERS, **answers}.items()}
        world.program("git", gitfacts.SCRIPT % {"python": world.python(), "answers": world.write("answers.json", json.dumps(given))})
        return [gitfacts.gitfacts(world, "base", "a", repo="", product=product(world, FREEZES))]
    return gitfacts.stand_in(case)


def base_tree(*files, blobs=None, mode="100644"):
    """The merge base lists FILES after its own; BLOBS are the ones that are then asked for."""
    asked = {"cat-file " + names: batch(names) for names in blobs or ()}
    return answered({"ls-tree c": listed(sorted(FILES.items())) + listed(files, mode), **asked})


def failing(key):
    return answered({key: [3, "some", " bad \xff thing\n\n"]})


CASES = {
    "frozen-history": history,
    "frozen-odd-files": odd_files,
    "frozen-places": places,
    "frozen-order": order,
    "frozen-nothing": frozen({"decoupling.toml": '[modules]\ncomponent = ["//lib/**"]\n'}, [{"BUCK": "broken("}]),
    "frozen-no-files": frozen(FREEZES, [{"skipped/x": "x"}, {"x": "x"}]),
    "frozen-nothing-copied": edited({}, text=PRODUCT.replace('"**"', '"none/**"')),
    "frozen-same-bytes": edited({"lib/base/base.h": judge.CLOCK, "lib/base/other": judge.SHOP["lib/base/BUCK"]}),
    "frozen-two-faults": edited({"lib/base/BUCK": "broken(", "contracts/clock/BUCK": "x = 1\n"}),
    "frozen-second-target": edited({"lib/base/BUCK": 2 * judge.SHOP["lib/base/BUCK"]}),
    "frozen-no-name-item": edited({"lib/base/BUCK": judge.LOAD + "c_library(name = [])\n"}),
    "frozen-odd-message": edited({"lib/bäse\n/BUCK": "x\n"}),
    "frozen-dots": edited({"lib/base/BUCK": judge.LOAD + judge.call("c_library", "base", headers=["./base.h", "/lib/base/base.h", "", "sub/../base.h"])}),
    "answers-frozen-plain": answered({}),
    "answers-frozen-tree-fails": failing("ls-tree c"),
    "answers-frozen-builds-fail": failing("cat-file 234"),
    "answers-frozen-headers-fail": failing("cat-file 56"),
    "answers-frozen-headers-cut": answered({"cat-file 56": batch("56")[:-1]}),
    "answers-frozen-headers-more": answered({"cat-file 56": batch("56") + "x"}),
    "answers-frozen-header-missing": answered({"cat-file 56": "%s missing\n" % ("5" * 40)}),
    "answers-frozen-builds-broken": answered({"cat-file 234": batch("234", {**BLOBS, "4" * 40: "x"})}),
    "answers-frozen-repeated-path": base_tree(("lib/a.h", "2"), blobs=("26",)),
    "answers-frozen-repeated-build": base_tree(("user/BUCK", "2"), blobs=("23",)),
    "answers-frozen-repeated-as-link": base_tree(("lib/a.h", "1"), mode="120000"),
    "answers-frozen-short-blob": answered({"ls-tree c": listed(sorted(FILES.items())).replace("5" * 40, "55"), "cat-file 56": "55 blob 1\nx\n" + batch("6")}),
    "answers-frozen-other-bytes": answered({"ls-tree c": listed(sorted({**FILES, "lib/a.h": "2"}.items())), "cat-file 26": batch("26", {**BLOBS, "2" * 40: "other\n"})}),
    "answers-frozen-odd-tree": answered({"ls-tree c": "odd\0"}),
    **command_judged.kept("frozen", of_the_judge()),
}
