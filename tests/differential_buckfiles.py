"""Edge cases of the `buckfiles` gate (tests/differential.py).

`buck_case` builds a case: a product view (the BUCK files `assemble` copied), the plan naming its paths, product.toml, the
git facts of the head's tree and the third-party label lists. By default the view holds one good library; the cases below
vary one thing each.
"""

import json

LOAD = b'load("@gate//rules:c.bzl", "c_library", "c_binary", "c_test", "c_sim", "c_apk", "c_android_so", "c_catalog")\n'
GOOD = LOAD + b'c_library(name = "core", srcs = glob(["src/*.c"]), headers = ["core.h"], deps = [":util"])\n'
PRODUCT = b'name = "demo"\n[layout]\ninclude = ["core/**", "app/**"]\n'
ALLOWED = b"gate//third_party/zlib:zlib\n"
TEST_ALLOWED = b"gate//third_party/cmocka:cmocka\n"
INPUTS = {"view": "view", "plan": "plan.json", "product": "product.toml", "gitfacts": "gitfacts",
          "third_party": "third_party"}
DEPTHS = {
    "neg": (lambda n: "x = " + "-" * n + "1\n", 5967),
    "pow": (lambda n: "x = " + "a**" * n + "1\n", 2984),
    "elif": (lambda n: "if a: pass\n" + "elif a: pass\n" * n, 5966),
    "negstmt": (lambda n: "-" * n + "1\n", 5969),
    "negcall199": (lambda n: "x = " + "f(" * 199 + "-" * n + "1" + ")" * 199 + "\n", 1209),
    "negfstr": (lambda n: "f'{" + "-" * n + "1}'\n", 5955),
    "negkw": (lambda n: "c_library(name=" + "-" * n + "1)\n", 5961),
    "plus": (lambda n: "x = 1" + "+1" * n + "\n", 9996),
    "attrchain": (lambda n: "x = a" + ".b" * n + "\n", 9996),
    "target": (lambda n: "a" + ".b" * n + " = 1\n", 9996),
}


def raw_text(path):
    return path.encode("utf-8", "surrogateescape").decode("latin-1")


def tree_entry(path, mode="100644"):
    return {"blob": "b" * 40, "kind": "commit" if mode == "160000" else "blob", "mode": mode, "path": raw_text(path)}


def gitfacts(tree):
    return {"base": "1" * 40, "changed": [], "frozen": None, "head": "2" * 40, "merge_base": "3" * 40,
            "tree": list(tree), "version": 1}


def buck_case(view=None, paths=None, product=PRODUCT, tree=None, extra_tree=(), plan=None, raw_plan=None,
              allowed=ALLOWED, test_allowed=TEST_ALLOWED, links=None, inputs=None, files=None, dirs=None, facts=None):
    view = {"core/BUCK": GOOD, "core/src/a.c": b"int a;\n", "core/core.h": b""} if view is None else view
    paths = sorted(view) if paths is None else paths
    tree = [tree_entry(path) for path in sorted(view)] if tree is None else tree
    found = {"view/" + name: data for name, data in view.items()}
    found["plan.json"] = raw_plan if raw_plan is not None else json.dumps(
        {"product_paths": paths} if plan is None else plan).encode()
    found["product.toml"] = product
    found["gitfacts/gitfacts.json"] = json.dumps(gitfacts(list(tree) + list(extra_tree)) if facts is None else facts).encode()
    found["third_party/ALLOWED_LABELS"] = allowed
    found["third_party/ALLOWED_TEST_LABELS"] = test_allowed
    found.update(files or {})
    return {"gate": "buckfiles", "files": {k: v for k, v in found.items() if v is not None},
            "inputs": dict(INPUTS, **(inputs or {})), "links": links or {}, "dirs": ["view"] + list(dirs or [])}


def one(text, name="core/BUCK", **extra):
    """A view whose only BUCK file is `text` (bytes, or str encoded as UTF-8)."""
    data = text if isinstance(text, bytes) else text.encode("utf-8", "surrogatepass")
    return buck_case({name: data, "core/src/a.c": b"", "core/core.h": b""}, **extra)


def lib(arguments, macro="c_library"):
    return one(LOAD + ("%s(%s)\n" % (macro, arguments)).encode())


CASES = {
    "buckfiles-ok": buck_case(),
    "buckfiles-empty-view": buck_case({}),
    "buckfiles-missing-view": buck_case({}, inputs={"view": "nowhere"}, dirs=[]),
    "buckfiles-view-is-file": buck_case({}, inputs={"view": "plan.json"}),
    "buckfiles-load-wrong-path": one(b'load("//rules:c.bzl", "c_library")\n'),
    "buckfiles-load-unknown-macro": one(b'load("@gate//rules:c.bzl", "c_library", "cc_library")\n'),
    "buckfiles-load-keyword": one(b'load("@gate//rules:c.bzl", c_library = "c_library")\n'),
    "buckfiles-load-empty": one(b"load()\n"),
    "buckfiles-load-only-path": one(b'load("@gate//rules:c.bzl")\n'),
    "buckfiles-load-starred": one(b'load(*["@gate//rules:c.bzl"])\n'),
    "buckfiles-load-name-arg": one(b'load("@gate//rules:c.bzl", c_library)\n'),
    "buckfiles-load-twice": one(LOAD + LOAD + LOAD),
    "buckfiles-load-bad-twice": one(b'load(1)\nload(2)\n'),
    "buckfiles-bad-call": one(b'foo(name = "x")\nnative.cc_library(name = "y")\nf()()\n(c_library)(name = "z")\n'),
    "buckfiles-statements": one(b'x = 1\nif x:\n    pass\ndef f():\n    pass\n"doc"\nimport os\npass\nclass A: pass\n'
                                b'for a in b: pass\nwhile 0: pass\nwith a: pass\ntry:\n    pass\nexcept E:\n    pass\n'
                                b'del a\nassert a\nglobal g\nraise E\nx += 1\nx: int = 1\nfrom a import b\n'
                                b'async def g(): pass\nmatch x:\n    case 1: pass\ntype T = int\nc_library\nc_library.x()\n'),
    "buckfiles-statement-lines": one(b'\n\n# comment\nx = (\n 1)\n\n\nc_library(\n  name = 1,\n)\ny = 2; z = 3\n'),
    "buckfiles-positional": lib('"core", name = "core"'),
    "buckfiles-starred-positional": lib('*names'),
    "buckfiles-unknown-keyword": lib('name = "core", copts = ["-O2"]'),
    "buckfiles-double-star": lib('name = "core", **extra'),
    "buckfiles-value-forms": lib('name = core, srcs = ["a.c", b], headers = [], deps = ("a",), visibility = ["PUBLIC"]'),
    "buckfiles-value-bytes": lib('name = b"core", srcs = [b"a.c"]'),
    "buckfiles-value-fstring": lib('name = f"core", srcs = [f"{a}.c"]'),
    "buckfiles-value-concat": lib('name = "co" "re", srcs = ["a" "b.c"]'),
    "buckfiles-glob-forms": one(LOAD + b'c_library(name = "a", srcs = glob(["src/*.c"]) + ["x.c"])\n'
                                b'c_library(name = "b", srcs = ["x.c"] + glob(["src/a*b.c", "src/x.c"]))\n'
                                b'c_binary(name = "c", headers = glob(["src/*.h"]))\n'
                                b'c_test(name = "d", srcs = glob(["src/*.c"]) + glob(["src/*.c"]))\n'
                                b'c_library(name = "e", srcs = [] + glob(["src/*.c"]))\n'
                                b'c_library(name = "f", srcs = glob(["src/**.c"]))\n'
                                b'c_library(name = "g", srcs = glob(["src/a/b.c"]))\n'
                                b'c_library(name = "h", srcs = glob([]))\n'
                                b'c_library(name = "i", srcs = glob(["src/*.c"], exclude = []))\n'
                                b'c_library(name = "j", srcs = glob("src/*.c"))\n'
                                b'c_library(name = "k", srcs = glob(["src/*.cc"]))\n'
                                b'c_library(name = "l", srcs = glob(["src/.c"]))\n'
                                b'c_library(name = "m", srcs = glob(["src/*.c\\n"]))\n'
                                b'c_sim(name = "n", srcs = glob(["src/*.c"]))\n'
                                b'c_library(name = "o", deps = glob(["src/*.c"]))\n'
                                b'c_library(name = "p", srcs = glob(["src/*.c"]) - ["x.c"])\n'
                                b'c_library(name = "q", srcs = [x] + glob(["src/*.c"]))\n'
                                b'c_library(name = "r", srcs = g(["src/*.c"]) + ["x.c"])\n'
                                b'c_library(name = "s", srcs = glob(*[["src/*.c"]]))\n'
                                b'c_library(name = "t", srcs = glob(["src/\xc3\xa9.c", "src/+-_.h"]))\n'),
    "buckfiles-macro-values": one(LOAD + b'c_embed(name = "e", src = "a.bin", symbol = "blob", max_bytes = 10, nul = True)\n'
                                  b'c_embed(name = "f", src = ["a.bin"], symbol = 1, max_bytes = True, nul = 1)\n'
                                  b'c_embed(name = "g", max_bytes = -1, deps = [":x"], srcs = ["a"])\n'
                                  b'c_fuzz(name = "z", runs = 10, corpus = ["c/a"])\n'
                                  b'c_fuzz(name = "y", runs = "10", corpus = glob(["src/*.c"]))\n'
                                  b'c_test(name = "t", threads = True)\n'
                                  b'c_test(name = "u", threads = "yes", system_libs = ["m"])\n'
                                  b'c_sim(name = "s", seeds = 4, run_ms = 10, shards = 2)\n'
                                  b'c_sim(name = "r", seeds = 4.0, run_ms = 1j, shards = None)\n'
                                  b'c_enum(name = "n", symbol = "color", values = {"RED": 1, "GREEN": 2})\n'
                                  b'c_enum(name = "m", symbol = ["c"], values = {"RED": -1})\n'
                                  b'c_enum(name = "o", values = {1: 1, **x})\n'
                                  b'c_enum(name = "p", values = {"A": True})\n'
                                  b'c_wasm(name = "w", deps = [":core"], exports = ["f"], stack_bytes = 1, memory_pages = 2)\n'
                                  b'c_wasm(name = "v", exports = "f", stack_bytes = "1", srcs = ["a.c"])\n'
                                  b'c_android_so(name = "so", exports = ["f"], system_libs = ["log"])\n'
                                  b'c_library(name = "lib", system_libs = ["m"], exported_deps = [":so"])\n'
                                  b'c_binary(name = "bin", system_libs = ["m"], exported_deps = [":x"])\n'),
    "buckfiles-catalog": one(LOAD + b'c_catalog(name = "cat", pots = ["a.pot"], po = {"bg": ["bg.po"]}, langs = "bg", '
                             b'source_lang = "en", symbol = ["s"], runtime = ":rt", names = {"a": "b"}, deps = [":core"])\n'
                             b'c_catalog(name = "dog", po = {"bg": "bg.po"}, names = {"a": ["b"]}, runtime = [":rt"])\n'
                             b'c_catalog(name = "eel", po = {**x}, names = {"a": 1}, runtime = "gate//rt:require")\n'
                             b'c_catalog(name = "fox", runtime = "//third_party:x", srcs = ["a.c"])\n'
                             b'c_catalog(name = "gnu", runtime = "gate//third_party/zlib:zlib")\n'
                             b'c_catalog(name = "hog", runtime = "gate//third_party/cmocka:cmocka")\n'
                             b'c_catalog(name = "ibis", runtime = ":t_facts")\nc_test(name = "t")\n'),
    "buckfiles-apk": one(LOAD + b'c_android_so(name = "native")\n'
                         b'c_apk(name = "app", so = ":native", package = "a.b", label = "A", version_code = 3, '
                         b'version_name = "1", orientation = "portrait", permissions = ["INTERNET"], assets = [], '
                         b'java_srcs = ["A.java"], java_classes = [], java_packages = ["a"], res_xml = [], '
                         b'application_class = "a.App", launch_mode = "singleTask", lock_task_mode = "never", '
                         b'exclude_from_recents = False, soft_input_mode = "adjustPan", categories = ["c"], '
                         b'receivers = [{"name": "a.B", "exported": True, "actions": ["X"], "meta_data": {"k": "v"}}])\n'
                         b'c_apk(name = "bad", so = ":missing", version_code = "3", exclude_from_recents = "no", '
                         b'application_class = ["a"], receivers = [{"name": 1}], deps = [":x"])\n'
                         b'c_apk(name = "lab", so = "native")\nc_apk(name = "dun", so = ":native__so")\n'
                         b'c_apk(name = "lst", so = [":native"])\nc_apk(name = "emp", so = "")\n'
                         b'c_apk(name = "rec", receivers = [{"a": {"b": 1}}, {**x}, ["a"]])\n'
                         b'c_apk(name = "rcv", receivers = [{"a": {"b": "c"}, "d": [], "e": None}])\n'
                         b'c_apk(name = "dot", so = ":.x")\nc_apk(name = "und", so = ":_x")\n'),
    "buckfiles-apk-other-file": buck_case({"core/BUCK": LOAD + b'c_android_so(name = "native")\n',
                                           "app/BUCK": LOAD + b'c_apk(name = "app", so = ":native")\n'
                                                              b'c_apk(name = "app2", so = "://core:native")\n'}),
    "buckfiles-deps": one(LOAD + b'c_library(name = "a", deps = ":x")\n'
                          b'c_library(name = "b", deps = [":x", "//core:y", "//:z", "gate//third_party/zlib:zlib"])\n'
                          b'c_library(name = "c", deps = ["gate//third_party/cmocka:cmocka"])\n'
                          b'c_test(name = "d", deps = ["gate//third_party/cmocka:cmocka", "gate//rt:require"])\n'
                          b'c_library(name = "e", deps = ["gate//rt:require", "gate//rt:conv"])\n'
                          b'c_sim(name = "f", deps = ["gate//rt:require"])\n'
                          b'c_library(name = "g", deps = ["//third_party/zlib:zlib", "//third_party:x"])\n'
                          b'c_library(name = "h", deps = ["//third_partyx:y", "x", "@cell//a:b", "//a:", ":"])\n'
                          b'c_library(name = "i", deps = ["gate//third_party/cmocka:cmocka", "bad"])\n'
                          b'c_library(name = "j", deps = ["bad", "gate//third_party/cmocka:cmocka"])\n'
                          b'c_library(name = "k", exported_deps = ["gate//third_party/cmocka:cmocka"], deps = [])\n'
                          b'c_library(name = "l", deps = [":a b", ":\xc3\xa9", "//a/../b:c"])\n'),
    "buckfiles-test-targets": buck_case({
        "core/BUCK": LOAD + b'c_test(name = "t")\nc_test(name = ["u", "v"])\nc_library(name = "a", deps = [":t", ":t_facts", '
                            b'":t_facts_san", ":u__lib", ":v_check", ":t_other", ":tt"])\n'
                            b'c_wasm(name = "w")\nc_android_so(name = "so")\nc_apk(name = "apk", so = ":so")\n'
                            b'c_library(name = "b", deps = [":w", ":so", ":apk_results", "//core:t", "//x/core:t", "//xcore:t"])\n'
                            b'c_test(name = 1, name = "late")\nc_library(name = "c", deps = [":late"])\n',
        "app/BUCK": LOAD + b'c_library(name = "app", deps = [":t", "//core:t_coverage", "//:root", "//:t"])\n',
        "BUCK": LOAD + b'c_test(name = "root")\nc_library(name = "r", deps = [":root", "//core:root", "//:root__map"])\n',
        "core/src/a.c": b""}),
    "buckfiles-sim-targets": buck_case({
        "core/BUCK": LOAD + b'c_sim(name = "world")\nc_library(name = "a", deps = [":world", ":world__bin", ":world__shard12", '
                            b'":world__shard", ":world__soak", ":world__facts_unit", ":world_facts_tsan", ":world_x", '
                            b'":worldx"])\n',
        "sub/core/BUCK": LOAD + b'c_library(name = "b", deps = ["//sub/core:world", "//core:world_facts", "//x/core:world"])\n',
        "core/src/a.c": b""}),
    "buckfiles-dep-strings": one(LOAD + b'c_test(name = "t")\nc_library(name = "a", deps = "t")\n'
                                 b'c_library(name = "b", deps = [":t", 1])\nc_library(name = "c", deps = 1, deps = [":t"])\n'
                                 b'c_library(name = "d", exported_deps = [":t"])\nc_catalog(name = "e", runtime = ":t")\n'
                                 b'c_library(name = "f", runtime = ":t")\n'),
    "buckfiles-parse-error": one(b"c_library(name = \n"),
    "buckfiles-parse-bom": one(b"\xef\xbb\xbf" + GOOD),
    "buckfiles-parse-nul": one(GOOD + b"\x00"),
    "buckfiles-parse-latin1": one(GOOD + b"# \xe9\n"),
    "buckfiles-parse-surrogate": one(GOOD + b"# \xed\xa0\x80\n"),
    "buckfiles-parse-coding": one(b"# -*- coding: latin-1 -*-\n" + GOOD),
    "buckfiles-parse-tabs": one(b"if a:\n\tif b:\n        pass\n"),
    "buckfiles-parse-crlf": one(GOOD.replace(b"\n", b"\r\n") + b"x = 1\r"),
    "buckfiles-parse-cr": one(GOOD.replace(b"\n", b"\r")),
    "buckfiles-parse-continuation": one(LOAD + b'c_library(name = \\\n "a")\nx = 1 \\\n'),
    "buckfiles-parse-unicode-names": one(LOAD + b'c_libr\xef\xbd\x81ry(name = "x")\n\xef\xbd\x83_library(\xef\xbd\x8eame = "y")\n'),
    "buckfiles-parse-named-escape": one(LOAD + b'c_library(name = "\\N{LATIN SMALL LETTER A}\\N{latin small letter b}")\n'),
    "buckfiles-parse-bad-escape": one(LOAD + b'c_library(name = "\\N{no_pe}")\n'),
    "buckfiles-parse-hangul": one(LOAD + b'c_library(name = "\\N{HANGUL SYLLABLE GA}\\N{CJK UNIFIED IDEOGRAPH-4E00}")\n'),
    "buckfiles-parse-fstring": one(LOAD + b'c_library(name = f"{x!r:>{w}}", srcs = [f"{x=}", f"{{}}"])\nf"{x!z}"\n'),
    "buckfiles-parse-fstring-nested": one(b'f"{f"{f"{f"{1}"}"}"}"\n'),
    "buckfiles-parse-mixed-bytes": one(LOAD + b'c_library(name = "a" b"b")\n'),
    "buckfiles-parse-walrus": one(b"c_library(name := 1)\n"),
    "buckfiles-parse-match-soft": one(b"match = 1\ncase = 2\ntype = 3\n_ = match\n"),
    "buckfiles-parse-empty": one(b""),
    "buckfiles-parse-comment-only": one(b"# just a comment"),
    "buckfiles-parse-indent": one(b"  c_library(name = 'x')\n"),
    "buckfiles-parse-numbers": one(b"x = 0x_1\ny = 1__0\nz = 0b2\n"),
    "buckfiles-parse-number-keyword": one(b"x = 1if 1else 2\ny = 0x1for\n"),
    "buckfiles-parse-ne": one(b"1 <> 2\n"),
    "buckfiles-parse-print": one(b'print "x"\n'),
    "buckfiles-parse-keyword-repeat": lib('name = "a", name = "b"'),
    "buckfiles-parse-return-outside": one(b"return 1\nbreak\nyield x\nawait y\n"),
    "buckfiles-parse-nonlocal-module": one(b"nonlocal x\n"),
    "buckfiles-parse-star-expr": one(b"*a, b = c\n*a\n"),
    "buckfiles-parse-typevar-bound": one(b"def f[*T: int](): pass\n"),
    "buckfiles-parse-deep-parens": one(b"x = " + b"(" * 201 + b"1" + b")" * 201 + b"\n"),
    "buckfiles-parse-deep-parens-ok": one(b"x = " + b"(" * 199 + b"1" + b")" * 199 + b"\n"),
    "buckfiles-parse-deep-indent": one(b"".join(b" " * i + b"if a:\n" for i in range(100)) + b" " * 100 + b"pass\n"),
    "buckfiles-forbidden": buck_case({"core/BUCK": GOOD, "core/TARGETS": b"", "core/BUCK.v2": b"", "core/rules.bzl": b"",
                                      "core/x.bxl": b"", "core/PACKAGE": b"", "core/PACKAGE.v2": b"", "core/TARGETS.x": b"",
                                      ".buckconfig": b"", ".buckconfig.local": b"", "core/.buckconfig2": b"",
                                      ".buckroot": b"", ".buckignore": b"", ".buckjavaversion": b"",
                                      ".buckconfig.d/a": b"", "a/.buckconfig.d/b/c": b"", "core/buck": b"",
                                      "core/Buck": b"", "core/BUC\u212a": b"", "core/bucks": b"", "core/BUCK.": b"",
                                      "core/targets": b"", "core/x.BZL": b""}),
    "buckfiles-symlinks": buck_case({"core/BUCK": GOOD, "real/BUCK": b"x = 1\n", "core/src/a.c": b""},
                                    links={"view/core/link.c": "src/a.c", "view/link": "real", "view/core/BUCK.v2": "BUCK"}),
    "buckfiles-symlink-buck": buck_case({"real/BUCK": b"x = 1\n"}, links={"view/core/BUCK": "../real/BUCK"}),
    "buckfiles-odd-names": buck_case({"core/BUCK": GOOD, "core/caf\u00e9/BUCK": b"y = 2\n", "core/\U0001f600.bzl": b"",
                                      "core/sp ace/BUCK": b"x = 1\n"}),
    "buckfiles-nested-bucks": buck_case({"BUCK": b"x = 1\n", "a/BUCK": b"y = 1\n", "a/b/BUCK": GOOD, "a/b/c/BUCK": b"z(\n",
                                         "a/b/c/d/e/BUCK": b"pass\n"}),
    "buckfiles-layout-coverage": buck_case(
        {"core/BUCK": LOAD + b'c_library(name = "core", srcs = ["src/a.c", "data/x.txt", "../app/y.dat", ":lab", "/abs", '
                            b'"", "./src/../src/b.c", "q\'s"])\n# \'notes.txt\' "unterminated\n"x\\\\y"\n',
         "core/src/a.c": b"", "core/src/b.c": b""},
        extra_tree=[tree_entry("core/data/x.txt"), tree_entry("app/y.dat"), tree_entry("core/notes.txt"),
                    tree_entry("lib/z.c"), tree_entry("lib/BUCK"), tree_entry("docs/readme.md"), tree_entry("tools/gen.c"),
                    tree_entry("third_party/zlib/z.c"), tree_entry("core/x.bzl"), tree_entry("core/.git/x.c"),
                    tree_entry("buck-out/v2/a.c"), tree_entry("core/Buck-Out/a.h"), tree_entry("Tools/up.c"),
                    tree_entry("core/a.CPP"), tree_entry("core/b.s"), tree_entry("core/c.lds"), tree_entry("core/d.h."),
                    tree_entry("core/e.c "), tree_entry("core/PACKAGE.v2"), tree_entry("core/targets"),
                    tree_entry("core/\u1e9e.c"), tree_entry("q's")]),
    "buckfiles-layout-exclude": buck_case(product=PRODUCT + b'exclude = ["core/gen/**", "core/*.md"]\n',
                                          extra_tree=[tree_entry("core/gen/a.c"), tree_entry("core/gen/a.txt"),
                                                      tree_entry("core/README.md")]),
    "buckfiles-layout-stale": buck_case(product=b'name = "demo"\n[layout]\ninclude = ["core/**", "gone/**", "tools/**", '
                                                b'"x.bzl", "**/.git*", "Tools/**"]\n'),
    "buckfiles-layout-case": buck_case(extra_tree=[tree_entry("core/A.c"), tree_entry("core/a.c"), tree_entry("core/caf\u00e9.c"),
                                                   tree_entry("core/cafe\u0301.c"), tree_entry("core/STRASSE.h"),
                                                   tree_entry("core/stra\u00dfe.h"), tree_entry("core/x.c"),
                                                   tree_entry("core/x.c"), tree_entry("core/\udcff.c"),
                                                   tree_entry("core/\udcff.C")]),
    "buckfiles-layout-gitlink": buck_case(extra_tree=[tree_entry("vendor/lib", "160000"), tree_entry("tools/sub", "160000"),
                                                      tree_entry("core/sub", "160000"), tree_entry("third_party", "160000"),
                                                      tree_entry("x/.git", "160000"), tree_entry("core/z.c", "120000")]),
    "buckfiles-layout-raw-paths": buck_case(extra_tree=[tree_entry("core/\udcff.c"), tree_entry("lib/\udcfe\udcfd.h"),
                                                        tree_entry("lib/\udced\udca0\udc80.c"), tree_entry("lib/\u00e9.c")]),
    "buckfiles-layout-named-replace": buck_case({"core/BUCK": GOOD + b'c_library(name = "x", srcs = ["\xff.txt"])\n# "\xe2\x82.dat"\n',
                                                 "core/src/a.c": b""},
                                                extra_tree=[tree_entry("core/\ufffd.txt"), tree_entry("core/\ufffd.dat"),
                                                            tree_entry("lib/\ufffd.txt")]),
    "buckfiles-layout-buck-names": buck_case({"core/BUCK": GOOD, "core/src/a.c": b"", "lib/Buck.v2": b'"x.txt"\n',
                                              "lib/TARGETS": b'"y.txt"\n', "lib/notes": b'"z.txt"\n',
                                              "lib/package. ": b'"w.txt"\n'},
                                             extra_tree=[tree_entry("lib/x.txt"), tree_entry("lib/y.txt"),
                                                         tree_entry("lib/z.txt"), tree_entry("lib/w.txt")]),
    "buckfiles-layout-normpath": buck_case({"core/BUCK": GOOD + b'# "a/./b.txt" "../../x.txt" "x//y.txt" "." ".." '
                                                                b'"sub/../../core/k.txt"\n', "core/src/a.c": b""},
                                           paths=["core/BUCK", "core/../core/BUCK", "core/src/a.c", "core//BUCK"],
                                           extra_tree=[tree_entry("core/a/b.txt"), tree_entry("x.txt"),
                                                       tree_entry("core/x/y.txt"), tree_entry("core"), tree_entry("core/k.txt")]),
    "buckfiles-plan-missing-key": buck_case(plan={"paths": []}),
    "buckfiles-plan-list": buck_case(plan=[]),
    "buckfiles-plan-not-json": buck_case(raw_plan=b"{"),
    "buckfiles-plan-paths-int": buck_case(plan={"product_paths": 3}),
    "buckfiles-plan-paths-null": buck_case(plan={"product_paths": None}),
    "buckfiles-plan-paths-string": buck_case(plan={"product_paths": "BUCK\u00e9"}),
    "buckfiles-plan-paths-dict": buck_case(plan={"product_paths": {"core/BUCK": 1, "x": 2}}),
    "buckfiles-plan-path-int": buck_case(paths=["core/src/a.c", 5, "core/BUCK"]),
    "buckfiles-plan-path-null": buck_case(paths=[None]),
    "buckfiles-plan-path-list": buck_case(paths=[["core/BUCK"]]),
    "buckfiles-plan-path-float": buck_case(paths=[1.5]),
    "buckfiles-plan-path-bool": buck_case(paths=[True]),
    "buckfiles-plan-buck-missing": buck_case(paths=["core/BUCK", "lib/BUCK"]),
    "buckfiles-plan-buck-is-dir": buck_case({"core/BUCK": GOOD, "buck/x.c": b""}, paths=["buck"]),
    "buckfiles-plan-buck-absolute": buck_case(paths=["/nonexistent/BUCK"]),
    "buckfiles-plan-buck-nul": buck_case(paths=["core/BUCK\u0000"]),
    "buckfiles-plan-buck-surrogate": buck_case(paths=["core/\udcffBUCK", "core/BUCK"],
                                               view={"core/BUCK": GOOD, "core/\udcffBUCK": b'"q.c"\n'}),
    "buckfiles-plan-buck-lone-surrogate": dict(buck_case(paths=["core/\ud800/BUCK"]), root="."),
    "buckfiles-plan-empty-paths": buck_case(paths=[]),
    "buckfiles-product-missing": buck_case(product=None),
    "buckfiles-product-not-toml": buck_case(product=b"name = \n"),
    "buckfiles-product-not-utf8": buck_case(product=b'name = "\xff"\n'),
    "buckfiles-product-keys": buck_case(product=b'name = "demo"\n'),
    "buckfiles-product-extra-key": buck_case(product=PRODUCT + b'[other]\n'),
    "buckfiles-product-arrays-493": buck_case(product=b"name = " + b"[" * 493 + b"]" * 493 + b"\n"),
    "buckfiles-product-arrays-494": buck_case(product=b"name = " + b"[" * 494 + b"]" * 494 + b"\n"),
    "buckfiles-product-bad-name": buck_case(product=b'name = "Demo"\n[layout]\ninclude = ["core/**"]\n'),
    "buckfiles-product-int-name": buck_case(product=b'name = 3\n[layout]\ninclude = ["core/**"]\n'),
    "buckfiles-product-list-name": buck_case(product=b'name = ["a", 1.5, true]\n[layout]\ninclude = ["core/**"]\n'),
    "buckfiles-product-quote-name": buck_case(product=b'name = "it\'s"\n[layout]\ninclude = ["core/**"]\n'),
    "buckfiles-product-layout-string": buck_case(product=b'name = "demo"\nlayout = "x"\n'),
    "buckfiles-product-layout-extra": buck_case(product=PRODUCT + b'copy = []\n'),
    "buckfiles-product-no-include": buck_case(product=b'name = "demo"\n[layout]\nexclude = []\n'),
    "buckfiles-product-include-string": buck_case(product=b'name = "demo"\n[layout]\ninclude = "core/**"\n'),
    "buckfiles-product-include-mixed": buck_case(product=b'name = "demo"\n[layout]\ninclude = ["core/**", 1]\n'),
    "buckfiles-product-include-empty": buck_case(product=b'name = "demo"\n[layout]\ninclude = []\n'),
    "buckfiles-product-include-empty-exclude-int": buck_case(product=b'name = "demo"\n[layout]\ninclude = []\nexclude = 1\n'),
    "buckfiles-product-glob-absolute": buck_case(product=b'name = "demo"\n[layout]\ninclude = ["/core/**"]\n'),
    "buckfiles-product-glob-star": buck_case(product=b'name = "demo"\n[layout]\ninclude = ["core/a**"]\n'),
    "buckfiles-product-glob-dot": buck_case(product=b'name = "demo"\n[layout]\ninclude = ["core/../x"]\n'),
    "buckfiles-product-exclude-bad": buck_case(product=PRODUCT + b'exclude = ["", "x"]\n'),
    "buckfiles-product-exclude-string": buck_case(product=PRODUCT + b'exclude = "x"\n'),
    "buckfiles-gitfacts-missing": buck_case(files={"gitfacts/gitfacts.json": None}),
    "buckfiles-gitfacts-bad": buck_case(facts={"version": 1}),
    "buckfiles-third-party-missing": buck_case(allowed=None),
    "buckfiles-third-party-test-missing": buck_case(test_allowed=None),
    "buckfiles-third-party-bad-line": buck_case(allowed=b"zlib\n"),
    "buckfiles-third-party-no-newline": buck_case(test_allowed=b"gate//third_party/cmocka:cmocka"),
    "buckfiles-third-party-empty": one(LOAD + b'c_library(name = "a", deps = ["gate//third_party/zlib:zlib"])\n', allowed=b"",
                                       test_allowed=b""),
    "buckfiles-role-null": buck_case(inputs={"view": None}),
    "buckfiles-role-null-product": buck_case(inputs={"product": None}),
    "buckfiles-buck-error-before-product": buck_case({"core/BUCK": GOOD}, product=b"bad", plan={"product_paths": 1}),
}

for _name, (_make, _limit) in DEPTHS.items():
    for _n in (_limit - 1, _limit):
        CASES["buckfiles-depth-%s-%d" % (_name, _n)] = one(_make(_n).encode())
