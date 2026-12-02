"""Edge cases of the `decoupling` gate (tests/differential.py).

`shop` is a product tree that follows every rule: a contract, a component behind it, a composition binary, a fake, unit
tests, an integration test and a generated header. `decoupling_case` builds a case from a tree (path -> bytes), the facts
of its targets, decoupling.toml and, for the frozen interfaces, the files of the merge base. Each case varies one thing.
"""

import hashlib
import json

from differential_facts import fact, unit
from differential_fuzz import depth_cases

LOAD = 'load("@gate//rules:c.bzl", "c_library", "c_binary", "c_test", "c_enum")\n'
CONFIG = """[modules]
contract = ["//contracts/**"]
component = ["//parts/**"]
composition = ["//main:*"]
fake = ["//contracts/clock:fake"]
[tests]
integration = ["//itest/**"]
simulation = ["//sim:*"]
"""
ARCHITECTURE = """[layers]
order = ["low", "high"]
[layer."low"]
modules = ["//contracts/**", "//lib/base:*"]
[layer."high"]
modules = ["//parts/**"]
[testkit]
modules = ["//lib/kit:kit"]
"""
CLOCK = "#ifndef CLOCK_H\n#define CLOCK_H\nint clock_now(void);\nstruct clock { int (*now)(void); };\n#endif\n"
FACT_KINDS = ("c_library", "c_fuzz", "c_sim", "c_android_so")
INPUTS = {"config": "decoupling.toml", "architecture": None, "baseline": None, "tree": "tree", "plan": "plan.json",
          "gitfacts": "gitfacts", "facts": "facts"}


def call(macro, name, **arguments):
    """The text of one macro call; a string that starts with `=` is written as an expression."""
    words = ["name = %s" % json.dumps(name)]
    for key, value in arguments.items():
        words.append("%s = %s" % (key, value[1:] if isinstance(value, str) and value.startswith("=") else json.dumps(value)))
    return "%s(%s)\n" % (macro, ", ".join(words))


SHOP = {
    "contracts/clock/BUCK": LOAD + call("c_library", "clock", headers=["clock.h"]) +
    call("c_library", "fake", srcs=["fake.c"], headers=["fake.h"], exported_deps=[":clock"]),
    "contracts/clock/clock.h": CLOCK,
    "contracts/clock/fake.c": '#include "contracts/clock/fake.h"\nint clock_now(void) { return 1; }\n',
    "contracts/clock/fake.h": '#include "contracts/clock/clock.h"\n',
    "parts/cart/BUCK": LOAD + call("c_library", "cart", srcs='=glob(["src/*.c"])', headers=["cart.h", "src/inner.h"],
                                   exported_deps=["//contracts/clock:clock"], deps=["//lib/base:base"]) +
    call("c_test", "cart_test", srcs=["cart_test.c"], deps=[":cart", "//contracts/clock:fake"]),
    "parts/cart/cart.h": '#include <contracts/clock/clock.h>\nint cart_total(const struct clock *clock);\n',
    "parts/cart/src/cart.c": '#include "parts/cart/cart.h"\n#include "inner.h"\nint cart_total(const struct clock *c) { return base_add(c->now(), 1); }\n',
    "parts/cart/src/inner.h": "#define INNER 1\n",
    "parts/cart/cart_test.c": '#include "parts/cart/cart.h"\n#include "contracts/clock/fake.h"\n',
    "lib/base/BUCK": LOAD + call("c_library", "base", srcs=["base.c"], headers=["base.h"]) +
    call("c_enum", "color", symbol="color", values={"RED": 1}),
    "lib/base/base.c": '#include "base.h"\nint base_add(int a, int b) { return a + b; }\n',
    "lib/base/base.h": "int base_add(int a, int b);\n",
    "main/BUCK": LOAD + call("c_binary", "shop", srcs=["main.c"], deps=["//parts/cart:cart", "//lib/base:color"]),
    "main/main.c": '#include "parts/cart/cart.h"\n#include "lib/base/color.h"\nint main(void) { return cart_total(0); }\n',
    "itest/BUCK": LOAD + call("c_test", "all", srcs=["all.c"], deps=["//parts/cart:cart"]),
    "itest/all.c": '#include "parts/cart/cart.h"\n',
}


def module(label, defined=(), undefined=(), kind="c_library", data=(), deps=()):
    return fact(label, kind, deps, [unit(label.rpartition(":")[2] + ".c.o", defined=sorted(defined), undefined=sorted(undefined),
                                         data=[{"local": False, "name": name, "section": section, "size": 4} for name, section in data])])


FACTS = {
    "clock": fact("//contracts/clock:clock", units=[]),
    "fake": module("//contracts/clock:fake", ["clock_now"]),
    "cart": module("//parts/cart:cart", ["cart_total"], ["base_add"]),
    "cart_test": module("//parts/cart:cart_test", ["main"], ["cart_total"], "c_test"),
    "base": module("//lib/base:base", ["base_add"]),
    "shop": module("//main:shop", ["main"], ["cart_total"], "c_binary"),
    "all": module("//itest:all", ["main"], [], "c_test"),
}


def shop(**changes):
    """The tree with changed, added (path=text) or removed (path=None) files; `__` stands for `/` in a path."""
    tree = dict(SHOP)
    for name, text in changes.items():
        tree[name] = text
    return {name: text for name, text in tree.items() if text is not None}


def edited(changes):
    return shop(**changes)


def raw(text):
    return text if isinstance(text, bytes) else text.encode("utf-8", "surrogatepass")


def blob(data):
    return hashlib.sha1(raw(data)).hexdigest()


def gitfacts(frozen):
    return {"base": "1" * 40, "changed": [], "frozen": frozen, "head": "2" * 40, "merge_base": "3" * 40, "tree": [], "version": 1}


def frozen_of(base):
    return {"paths": sorted(base), "files": {path: blob(text) for path, text in base.items()}}


def decoupling_case(tree=None, config=CONFIG, facts=None, base=None, frozen=None, baseline=None, architecture=None,
                    paths=None, plan=None, inputs=None, files=None, **extra):
    """BASE is the tree of the merge base (TREE by default); FROZEN replaces the `frozen` value made from it."""
    tree = SHOP if tree is None else tree
    base = tree if base is None else base
    found = {"tree/" + path: raw(text) for path, text in tree.items()}
    found["plan.json"] = raw(plan if isinstance(plan, (bytes, str)) else
                             json.dumps({"product_paths": sorted(tree) if paths is None else paths} if plan is None else plan))
    documents = dict(FACTS, **(facts or {}))
    for name, document in documents.items():
        if document is not None:
            found["facts/%s.json" % name] = json.dumps(document).encode()
    found["gitfacts/gitfacts.json"] = json.dumps(gitfacts(frozen_of(base) if frozen is None else frozen)).encode()
    for text in base.values():
        found["gitfacts/blobs/" + blob(text)] = raw(text)
    roles = dict(INPUTS)
    for role, text in (("config", config), ("baseline", baseline), ("architecture", architecture)):
        roles[role] = None if text is None else role + ".toml"
        if text is not None:
            found[role + ".toml"] = raw(text)
    found.update(files or {})
    case = {"gate": "decoupling", "files": {name: data for name, data in found.items() if data is not None},
            "inputs": dict(roles, **(inputs or {}))}
    case.update(extra)
    return case


def buck_case(text, path="parts/cart/BUCK", **extra):
    return decoupling_case(edited({path: text}), base=SHOP, **extra)


def value_case(expression, key="srcs", macro="c_library", line=LOAD):
    """One macro call whose argument KEY is the expression."""
    return buck_case(line + call(macro, "extra", **{key: "=" + expression}), path="lib/extra/BUCK",
                     facts={"extra": fact("//lib/extra:extra", macro, units=[])} if macro in FACT_KINDS else None)


def header_case(head, base=CLOCK, config=CONFIG, path="contracts/clock/clock.h", **extra):
    return decoupling_case(edited({path: head}), base=edited({path: base}), config=config, **extra)


def config_case(text, **extra):
    return decoupling_case(config=text, **extra)


def baseline_case(text, **extra):
    return decoupling_case(baseline=text, **extra)


def include_case(text, **extra):
    """`main.c` is TEXT: the deps of the binary are used when the includes are read."""
    return decoupling_case(edited({"main/main.c": text}), base=SHOP, facts={"shop": module("//main:shop", ["main"], [], "c_binary")}, **extra)


def joined(count, leaf='["a.c"]'):
    return " + ".join([leaf] * count)


GLOB_PATTERNS = ("a*b*c.c", "*", "*.c", "**/d.c", "*/*/*.c", "src/*.c", "src/**", "f?.c", "[x].c", "*/", "*c*c", "", "é*", "*\\n*", ".*", "a*a*a*b")
GLOB_NAMES = ("abc.c", "aXbYc.c", "ac.c", "a/bc.c", "d.c", "q/d.c", "deep/er/x.c", "src/s.c", "src/t/u.c", "f1.c", "f?.c", "[x].c", "x.c", "cc",
              "été.c", "new\nline.c", ".hidden", "aaaab", "aaaaa/ab")


def glob_case(patterns):
    """One library per pattern; the file `GLOB_NAMES[i]` includes the header of `//h:h<i>`, so the unused deps tell what each took."""
    deps = ["//h:h%d" % index for index in range(len(GLOB_NAMES))]
    tree = {"g/BUCK": LOAD + "".join(call("c_library", "g%d" % index, srcs="=glob([%s])" % json.dumps(pattern), deps=deps)
                                     for index, pattern in enumerate(patterns)),
            "h/BUCK": LOAD + "".join(call("c_library", "h%d" % index, headers=["h%d.h" % index]) for index in range(len(GLOB_NAMES)))}
    tree.update({"g/" + name: '#include "h/h%d.h"\n' % index for index, name in enumerate(GLOB_NAMES)})
    return decoupling_case(edited(tree), base=SHOP, config="", facts={"g%d" % index: module("//g:g%d" % index) for index in range(len(patterns))})


UNUSED = edited({"lib/base/BUCK": SHOP["lib/base/BUCK"].replace('"headers": ', '"headers": ').replace(
    'headers = ["base.h"]', 'headers = ["base.h"], deps = ["//contracts/clock:clock", "//contracts/clock:clock"]')})
PART = LOAD + call("c_library", "other", srcs=["other.c"], headers=["other.h"])
LINKED = edited({"parts/other/BUCK": PART, "parts/other/other.c": "", "parts/other/other.h": "",
                 "parts/cart/BUCK": SHOP["parts/cart/BUCK"].replace('deps = [":cart", ', 'deps = [":cart", "//parts/other:other", '),
                 "parts/cart/cart_test.c": SHOP["parts/cart/cart_test.c"] + '#include "parts/other/other.h"\n'})
OTHER = {"other": module("//parts/other:other", ["other_run"])}
CALLS = "//contracts/clock:clock"

CASES = {
    "decoupling-pass": decoupling_case(),
    "decoupling-no-config": decoupling_case(config=None, inputs={key: None for key in INPUTS}),
    "decoupling-no-config-others-given": decoupling_case(config=None),
    "decoupling-no-facts-role": decoupling_case(inputs={"facts": None}),
    "decoupling-no-tree-role": decoupling_case(inputs={"tree": None}),
    "decoupling-no-plan-role": decoupling_case(inputs={"plan": None}),
    "decoupling-no-gitfacts-role": decoupling_case(inputs={"gitfacts": None}),
    "decoupling-no-gitfacts-needed": config_case("", inputs={"gitfacts": None}),
    "decoupling-config-missing": decoupling_case(files={"config.toml": None}),
    "decoupling-facts-empty": decoupling_case(files={"facts/%s.json" % name: None for name in FACTS}, dirs=["facts"]),
    # ------------------------------------------------------------------------------------------ the product paths
    "decoupling-plan-no-paths": decoupling_case(plan={"paths": []}),
    "decoupling-plan-list": decoupling_case(plan=[1]),
    "decoupling-plan-null": decoupling_case(plan=b"null"),
    "decoupling-plan-invalid": decoupling_case(plan=b"{"),
    "decoupling-paths-empty": decoupling_case(paths=[]),
    "decoupling-paths-null": decoupling_case(plan={"product_paths": None}),
    "decoupling-paths-number": decoupling_case(plan={"product_paths": 5}),
    "decoupling-paths-string": decoupling_case(plan={"product_paths": "BUCK"}),
    "decoupling-paths-object": decoupling_case(plan={"product_paths": {path: 1 for path in SHOP}}),
    "decoupling-paths-numbers": decoupling_case(plan={"product_paths": [2, 1]}),
    "decoupling-paths-mixed": decoupling_case(plan={"product_paths": ["a", 1]}),
    "decoupling-paths-nulls": decoupling_case(plan={"product_paths": [None]}),
    "decoupling-paths-lists": decoupling_case(plan={"product_paths": [["b"], ["a"]]}),
    "decoupling-paths-unsorted": decoupling_case(paths=sorted(SHOP, reverse=True)),
    "decoupling-paths-repeated-buck": decoupling_case(paths=sorted(SHOP) + ["main/BUCK"]),
    "decoupling-paths-repeated-source": decoupling_case(paths=sorted(SHOP) + ["parts/cart/src/cart.c"]),
    "decoupling-paths-missing-file": decoupling_case(paths=sorted(SHOP) + ["ghost/BUCK"]),
    "decoupling-paths-missing-source": decoupling_case(paths=sorted(SHOP) + ["parts/cart/src/ghost.c"]),
    "decoupling-paths-surrogate": dict(decoupling_case(plan=b'{"product_paths": ["\\ud800/BUCK"]}'), root="."),
    "decoupling-paths-nul": decoupling_case(plan=b'{"product_paths": ["a\\u0000/BUCK"]}'),
    "decoupling-paths-absolute": decoupling_case(plan={"product_paths": ["/ghost-of-rigor/BUCK"]}),
    "decoupling-paths-double-slash": decoupling_case(paths=sorted(SHOP) + ["sim//BUCK", "sim//a.c", "sim/b.c"], files={
        "tree/sim/BUCK": (LOAD + call("c_library", "s", srcs='=glob(["*.c", "/*.c"])')).encode(), "tree/sim/a.c": b"", "tree/sim/b.c": b""},
        facts={"s": module("//sim:s")}),
    "decoupling-root-package": decoupling_case(edited({"BUCK": LOAD + call("c_library", "top", srcs='=glob(["*.c", "*/*.c"])', headers=["top.h", "src/p.h"]),
                                                       "top.c": '#include "top.h"\n', "top.h": "", "src/p.h": "", "src/x.c": ""}),
                                               base=SHOP, facts={"top": module("//:top")}),
    "decoupling-nested-package": decoupling_case(edited({"parts/BUCK": LOAD + call("c_library", "p", srcs='=glob(["*.c", "*/*.c", "cart/*.c"])'),
                                                         "parts/p.c": "", "parts/x/y.c": ""}), base=SHOP, facts={"p": module("//parts:p")}),
    # --------------------------------------------------------------------------------------------------- BUCK files
    "decoupling-buck-empty": buck_case(""),
    "decoupling-buck-syntax": buck_case("c_library(\n"),
    "decoupling-buck-not-utf8": buck_case(b"# \xff\n"),
    "decoupling-buck-nul": buck_case(b"# \0\n"),
    "decoupling-buck-bom": buck_case("\ufeff" + LOAD),
    "decoupling-buck-assign": buck_case(LOAD + "x = 1\n"),
    "decoupling-buck-def": buck_case(LOAD + "\n\n@d\ndef f():\n    pass\n"),
    "decoupling-buck-string": buck_case(LOAD + '"doc"\n'),
    "decoupling-buck-method": buck_case(LOAD + 'native.genrule(name = "x")\n'),
    "decoupling-buck-unknown-macro": buck_case(LOAD + '(\ngenrule)(name = "x")\n'),
    "decoupling-buck-other-load": buck_case('load(1, *x, y = 2)\n'),
    "decoupling-buck-positional": buck_case(LOAD + '\nc_library("x", name = "x")\n'),
    "decoupling-buck-starred": buck_case(LOAD + 'c_library(*x, name = "x")\n'),
    "decoupling-buck-double-star": buck_case(LOAD + 'c_library(name = "x", **y)\n'),
    "decoupling-buck-no-name": buck_case(LOAD + "(\nc_library(\n\nsrcs = []))\n"),
    "decoupling-buck-name-number": buck_case(LOAD + "c_library(name =\n 5)\n"),
    "decoupling-buck-name-list": buck_case(LOAD + 'c_library(name = ["cart", "b"])\n', facts={"cart": module("//parts/cart:cart")}),
    "decoupling-buck-name-empty-list": buck_case(LOAD + "c_library(name = [])\n"),
    "decoupling-buck-name-empty": buck_case(LOAD + 'c_library(name = "")\n'),
    "decoupling-buck-name-colon": decoupling_case(edited({"lib/x/BUCK": LOAD + call("c_enum", "a:b", values={}) + call("c_library", "q:r", headers=["src/a.h", "b.h"]),
                                                          "lib/x/b.h": '#include "lib/x:a/b.h"\n#include "src/a.h"\n', "lib/x/src/a.h": ""}), base=SHOP),
    "decoupling-buck-name-repeated-keyword": buck_case(LOAD + 'c_library(name = "x", name = 5)\n'),
    "decoupling-buck-srcs-repeated-keyword": buck_case(LOAD + 'c_library(name = "x", srcs = 5, srcs = [])\n'),
    "decoupling-buck-surrogate-name": buck_case(LOAD + 'c_library(name = "\\ud800")\n'),
    "decoupling-buck-odd-name": buck_case(LOAD + 'c_library(name = "a -> b\\n\\x00é")\nc_library(name = "c", deps = [":a -> b\\n\\x00é"])\n'),
    "decoupling-buck-second-target": buck_case(SHOP["parts/cart/BUCK"] + call("c_test", "cart")),
    "decoupling-buck-second-target-first": buck_case(SHOP["parts/cart/BUCK"] + call("c_test", "cart") + "x = 1\n"),
    "decoupling-buck-error-before-second": buck_case(SHOP["parts/cart/BUCK"] + "x = 1\n" + call("c_test", "cart")),
    "decoupling-buck-second-target-in-root": decoupling_case(edited({"a/BUCK": LOAD + 'c_library(name = "b:c")\n', "a:b/BUCK": LOAD + 'c_library(name = "c")\n'}), base=SHOP),
    "decoupling-buck-order-of-arguments": buck_case(LOAD + 'c_library(name = "x", exported_deps = 1, headers = 2,\n srcs = 3,\n deps = 4)\n'),
    "decoupling-buck-order-of-files": buck_case(LOAD + 'c_library(name = "x", exported_deps = 1, headers = 2,\n srcs = 3)\n'),
    "decoupling-buck-generated-srcs": value_case("5", macro="c_embed"),
    "decoupling-buck-generated-deps": value_case("5", key="deps", macro="c_enum"),
    "decoupling-buck-runtime": value_case('[":a", "//lib/base:base"]', key="runtime", macro="c_catalog"),
    "decoupling-buck-runtime-number": value_case("5", key="runtime", macro="c_catalog"),
    "decoupling-buck-runtime-elsewhere": value_case("5", key="runtime"),
    "decoupling-buck-apk": value_case('":lib"', key="so", macro="c_apk"),
    "decoupling-buck-fuzz": value_case("[]", macro="c_fuzz"),
    "decoupling-buck-sim": value_case("[]", macro="c_sim"),
    "decoupling-buck-so": value_case("[]", macro="c_android_so"),
    "decoupling-value-string": value_case('"a.c"'),
    "decoupling-value-joined-string": value_case('"a" ".c"'),
    "decoupling-value-raw-string": value_case('r"a\\.c"'),
    "decoupling-value-bytes": value_case('b"a.c"'),
    "decoupling-value-formatted": value_case('f"a.c"'),
    "decoupling-value-number": value_case("\n5"),
    "decoupling-value-mixed-list": value_case('\n["a",\n 5]'),
    "decoupling-value-nested-list": value_case('[["a"]]'),
    "decoupling-value-tuple": value_case('(\n"a", "b")'),
    "decoupling-value-group": value_case('(\n\n"a")'),
    "decoupling-value-dict": value_case('{"a": "b"}'),
    "decoupling-value-name": value_case("\nSRCS"),
    "decoupling-value-call": value_case("(\nfoo)(\n)"),
    "decoupling-value-glob-none": value_case("glob()"),
    "decoupling-value-glob-two": value_case('glob(["*.c"], ["b.c"])'),
    "decoupling-value-glob-keyword": value_case('glob(["*.c"], exclude = 5)'),
    "decoupling-value-glob-string": value_case('glob("*.c")'),
    "decoupling-value-glob-number": value_case("glob(\n5)"),
    "decoupling-value-glob-starred": value_case("glob(*\nx)"),
    "decoupling-value-glob-generator": value_case("glob(\nx for x in y)"),
    "decoupling-value-glob-nested": value_case('glob(glob(["*.c"]))'),
    "decoupling-value-glob-method": value_case('native.glob(["*.c"])'),
    "decoupling-value-glob-empty": value_case("glob([])"),
    "decoupling-value-plus": value_case('["a.c"] + glob(["*.c"]) + "b.c" + ([] + [])'),
    "decoupling-value-plus-number": value_case('["a.c"] + (\n5 + 6)'),
    "decoupling-value-plus-group": value_case('(\n["a.c"] - ["b"])'),
    "decoupling-value-minus": value_case('(\n["a.c"]) - ["b"]'),
    "decoupling-value-plus-deps": value_case('[":a"] +\n [":b"]', key="deps"),
    "decoupling-value-comprehension": value_case("[\nx for x in y]"),
    "decoupling-value-lambda": value_case("lambda: 1"),
    "decoupling-value-conditional": value_case("(\n1) if 2 else 3"),
    "decoupling-value-compare": value_case("(\n1) < 2"),
    "decoupling-value-not": value_case("not 1"),
    "decoupling-value-subscript": value_case("(\na)[0]"),
    "decoupling-value-absolute": value_case('["/lib/base/base.h", "//x", "../base/base.h", ""]', key="headers"),
    "decoupling-joined-many": value_case(joined(900)),
    # -------------------------------------------------------------------------------------------------------- globs
    "decoupling-glob-forms": glob_case(GLOB_PATTERNS),
    # ------------------------------------------------------------------------------------------------------ includes
    "decoupling-include-none": include_case("int main(void) { return 0; }\n"),
    "decoupling-include-angle": include_case("#include <parts/cart/cart.h>\n#include <lib/base/color.h>\n"),
    "decoupling-include-beside": include_case('#include "../parts/cart/cart.h"\n#include "../main/.././lib//base/color.h"\n'),
    "decoupling-include-above-root": include_case('#include "../../parts/cart/cart.h"\n'),
    "decoupling-include-spaces": include_case(' \t# \v include\f"parts/cart/cart.h" junk\n#include"lib/base/color.h"\n'),
    "decoupling-include-digraph": include_case('%:include "parts/cart/cart.h"\n??=include "lib/base/color.h"\n'),
    "decoupling-include-splice": include_case('#incl\\\nude "parts/ca\\\r\nrt/cart.h"\n#include "lib/base/col\\ \t\nor.h"\n'),
    "decoupling-include-comments": include_case('/* a */ #/* b */include/* c */"parts/cart/cart.h"\n/*\n*/#include "lib/base/color.h"\n'),
    "decoupling-include-comment-lines": include_case('#include /*\n*/ "parts/cart/cart.h"\n# /*\n*/ include "lib/base/color.h"\n'),
    "decoupling-include-commented": include_case('/* #include "parts/cart/cart.h" */\n// #include "lib/base/color.h"\n'),
    "decoupling-include-if-zero": include_case('#if 0\n#include "parts/cart/cart.h"\n#endif\n'),
    "decoupling-include-in-string": include_case('char *s = "\\\n#include \\"parts/cart/cart.h\\"";\n'),
    "decoupling-include-macro": include_case('#define H "parts/cart/cart.h"\n#include H\n#include_next "lib/base/color.h"\n#import "lib/base/color.h"\n'),
    "decoupling-include-slashes": include_case('#include <parts//cart/cart.h>\n#include "lib/*base*/color.h"\n'),
    "decoupling-include-unclosed": include_case('#include "parts/cart/cart.h\n#include <lib/base/color.h\n'),
    "decoupling-include-empty": include_case('#include ""\n#include <>\n'),
    "decoupling-include-after-error": include_case('#error "a /* b\n#include "parts/cart/cart.h"\n#warning don\'t /*\n#include "lib/base/color.h"\n'),
    "decoupling-include-open-comment": include_case('#include "parts/cart/cart.h"\n/* never\n#include "lib/base/color.h"\n'),
    "decoupling-include-nul": include_case('#\0include "parts/cart/cart.h"\n#include "lib/base\0/color.h"\n'),
    "decoupling-include-unicode": include_case('#\u00a0include\u2003"parts/cart/cart.h"\n\\u0020#include "lib/base/color.h"\n'),
    "decoupling-include-not-utf8": decoupling_case(edited({"main/main.c": b'#include "parts/cart/cart.h"\n\xff\xc3(\n#include "lib/base/color.h"\n'}), base=SHOP),
    "decoupling-include-crlf": include_case('#include "parts/cart/cart.h"\r\n#include "lib/base/color.h"\r'),
    "decoupling-include-bom": include_case('\ufeff#include "parts/cart/cart.h"\n\ufeff#include "lib/base/color.h"\n'),
    "decoupling-include-two-owners": decoupling_case(edited({
        "lib/two/BUCK": LOAD + call("c_library", "one", headers=["../base/base.h", "../base/base.h"]) +
        call("c_library", "three", srcs=["t.c"], deps=[":one", "//lib/base:base"]), "lib/two/t.c": '#include "lib/two/../base/base.h"\n'}), base=SHOP,
        facts={"three": module("//lib/two:three")}),
    "decoupling-include-listed-not-there": decoupling_case(edited({
        "lib/two/BUCK": LOAD + call("c_library", "one", headers=["ghost.h"]) + call("c_library", "three", srcs=["t.c", "gone.c"], deps=[":one"]),
        "lib/two/t.c": '#include "ghost.h"\n'}), base=SHOP, facts={"three": module("//lib/two:three")}),
    # ------------------------------------------------------------------------------------------------- dependencies
    "decoupling-unused-dep": decoupling_case(UNUSED, base=SHOP),
    "decoupling-unused-in-both-lists": decoupling_case(edited({"lib/base/BUCK": LOAD + call(
        "c_library", "base", srcs=["base.c"], headers=["base.h"], deps=[CALLS], exported_deps=[CALLS]) + call("c_enum", "color", values={})}), base=SHOP),
    "decoupling-dep-not-a-target": decoupling_case(edited({"lib/base/BUCK": LOAD + call(
        "c_library", "base", srcs=["base.c"], headers=["base.h"], deps=["gate//rt:require", ":ghost", "", ":"]) + call("c_enum", "color", values={})}), base=SHOP),
    "decoupling-dep-itself": decoupling_case(edited({"lib/base/BUCK": LOAD + call(
        "c_library", "base", srcs=["base.c"], headers=["base.h"], deps=[":base"]) + call("c_enum", "color", values={})}), base=SHOP),
    "decoupling-dep-by-symbol": decoupling_case(UNUSED, base=SHOP, facts={
        "base": module("//lib/base:base", ["base_add"], ["tick"]), "clock": module("//contracts/clock:clock", ["tick"])}),
    "decoupling-dep-by-own-symbol": decoupling_case(UNUSED, base=SHOP, facts={
        "base": module("//lib/base:base", ["base_add", "tick"], ["tick"]), "clock": module("//contracts/clock:clock", ["tick"])}),
    "decoupling-dep-of-units": decoupling_case(UNUSED, base=SHOP, facts={
        "base": fact("//lib/base:base", units=[unit("a.o", undefined=["a"]), unit("b.o", undefined=["tick"], defined=["a"])]),
        "clock": fact(CALLS, units=[unit("c.o", defined=["x"]), unit("d.o", defined=["tick"])])}),
    "decoupling-missing-export": decoupling_case(edited({"parts/cart/BUCK": SHOP["parts/cart/BUCK"].replace("exported_deps = [\"//contracts/clock:clock\"], deps = [", "deps = [\"//contracts/clock:clock\", ")}), base=SHOP),
    "decoupling-needless-export": decoupling_case(edited({"parts/cart/cart.h": "int cart_total(void);\n", "parts/cart/src/cart.c": SHOP["parts/cart/src/cart.c"] + '#include "contracts/clock/clock.h"\n'}), base=SHOP),
    "decoupling-private-header": decoupling_case(edited({"parts/cart/src/inner.h": '#include "lib/base/base.h"\n'}), base=SHOP),
    "decoupling-test-exports": decoupling_case(edited({"itest/BUCK": LOAD + call("c_test", "all", srcs=["all.c"], headers=["all.h"], exported_deps=["//parts/cart:cart"]), "itest/all.h": '#include "lib/base/base.h"\n'}), base=SHOP),
    "decoupling-no-facts-for": decoupling_case(facts={"base": None, "shop": None}),
    "decoupling-no-facts-without-sources": decoupling_case(facts={"clock": None}),
    "decoupling-no-facts-file-order": decoupling_case(edited({"a/BUCK": LOAD + call("c_library", "z", srcs=["z.c"]) + call("c_library", "a", srcs=["a.c"])}), base=SHOP),
    "decoupling-generated-unused": decoupling_case(edited({"main/main.c": SHOP["main/main.c"].replace("color.h", "colour.h")}), base=SHOP),
    # -------------------------------------------------------------------------------------------------- tests and levels
    "decoupling-test-links-component": decoupling_case(LINKED, base=SHOP, facts=OTHER),
    "decoupling-test-links-bound": decoupling_case(edited({**{k: v for k, v in LINKED.items()}, "main/BUCK": SHOP["main/BUCK"] + call("c_test", "main_test", srcs=["t.c"], deps=["//parts/cart:cart", "//parts/other:other"]),
                                                           "main/t.c": '#include "parts/cart/cart.h"\n#include "parts/other/other.h"\n'}), base=SHOP, facts=dict(OTHER, main_test=module("//main:main_test", kind="c_test"))),
    "decoupling-test-links-composition": decoupling_case(edited({"parts/cart/BUCK": SHOP["parts/cart/BUCK"].replace('deps = [":cart", ', 'deps = [":cart", "//main:shop", ')}), base=SHOP),
    "decoupling-test-links-cycle": decoupling_case(edited({"lib/base/BUCK": LOAD + call("c_library", "base", srcs=["base.c"], headers=["base.h"], deps=["//parts/cart:cart"]) + call("c_enum", "color", values={}) +
                                                           call("c_test", "base_test", srcs=["t.c"], deps=[":base"]), "lib/base/t.c": ""}), base=SHOP, facts={"base_test": module("//lib/base:base_test", kind="c_test")}),
    "decoupling-unleveled": decoupling_case(edited({"loose/BUCK": LOAD + call("c_test", "t", srcs=["t.c"]) + call("c_fuzz", "f", srcs=["t.c"]), "loose/t.c": ""}), base=SHOP,
                                            facts={"t": module("//loose:t", kind="c_test"), "f": module("//loose:f", kind="c_fuzz")}),
    "decoupling-fake-only-package": decoupling_case(edited({"contracts/clock/BUCK": LOAD + call("c_library", "fake", srcs=["fake.c"], headers=["fake.h", "clock.h"]) + call("c_test", "t", srcs=[])}),
                                                    base=SHOP, facts={"t": module("//contracts/clock:t", kind="c_test")}),
    "decoupling-simulation": decoupling_case(edited({"sim/BUCK": LOAD + call("c_test", "t", srcs=["t.c"]) + call("c_library", "world", srcs=["t.c"]), "sim/t.c": ""}), base=SHOP,
                                             config=CONFIG.replace('"//itest/**"', '"//itest/**", "//sim:*"'), facts={"t": module("//sim:t", kind="c_test"), "world": module("//sim:world")}),
    "decoupling-library-in-tests": decoupling_case(edited({"itest/BUCK": SHOP["itest/BUCK"] + call("c_library", "kit", srcs=[]) + call("c_binary", "bin", srcs=[]) + call("c_embed", "data")}), base=SHOP),
    # ---------------------------------------------------------------------------------------------------- contracts
    "decoupling-contract-dep": decoupling_case(edited({"contracts/clock/BUCK": SHOP["contracts/clock/BUCK"].replace('headers = ["clock.h"]', 'headers = ["clock.h"], deps = ["//lib/base:base", ":fake", "gate//rt:require"]')}), base=SHOP),
    "decoupling-contract-may-use": decoupling_case(edited({"contracts/clock/BUCK": SHOP["contracts/clock/BUCK"].replace('headers = ["clock.h"]', 'headers = ["clock.h"], deps = ["//lib/base:base"]')}), base=SHOP,
                                                   config=CONFIG + '[contract]\nmay_use = ["//lib/base:base"]\n'),
    "decoupling-contract-symbols": decoupling_case(facts={"clock": module(CALLS, ["own"], ["memcpy", "memset", "puts", "own", "abort"])}),
    "decoupling-contract-allow": decoupling_case(facts={"clock": module(CALLS, [], ["memcpy", "puts"])}, config=CONFIG + '[contract]\nallow = ["puts"]\n'),
    "decoupling-contract-allow-nothing": decoupling_case(facts={"clock": module(CALLS, [], ["memcpy"])}, config=CONFIG + "[contract]\nallow = []\n"),
    "decoupling-contract-dep-symbol": decoupling_case(edited({"contracts/clock/BUCK": SHOP["contracts/clock/BUCK"].replace('headers = ["clock.h"]', 'headers = ["clock.h"], deps = ["//lib/base:base"]')}), base=SHOP,
                                                      facts={"clock": module(CALLS, [], ["base_add", "other"])}),
    "decoupling-contract-state": decoupling_case(facts={"clock": module(CALLS, data=[("a", "ro"), ("b", "tls")])}),
    "decoupling-contract-read-only": decoupling_case(facts={"clock": module(CALLS, data=[("a", "ro")])}),
    "decoupling-contract-no-facts": decoupling_case(facts={"clock": None}, config=CONFIG),
    "decoupling-contract-binary": config_case('[modules]\ncontract = ["//main:shop"]\n'),
    # ------------------------------------------------------------------------------------------------------- config
    "decoupling-config-empty": config_case(""),
    "decoupling-config-not-toml": config_case("[modules\n"),
    "decoupling-config-not-utf8": config_case(b"# \xff\n"),
    "decoupling-config-long-integer": config_case("a = " + "9" * 4301 + "\n"),
    "decoupling-config-unknown-top": config_case("[module]\n"),
    "decoupling-config-modules-number": config_case("modules = 5\n"),
    "decoupling-config-unknown-module-key": config_case("[modules]\nfakes = []\n"),
    "decoupling-config-unknown-contract-key": config_case("[contract]\nuse = []\n"),
    "decoupling-config-unknown-test-key": config_case("[tests]\nunit = []\n"),
    "decoupling-config-order-of-tables": config_case("[tests]\nunit = []\n[contract]\nuse = []\n[modules]\ncomponent = 5\n"),
    "decoupling-config-not-a-list": config_case('[modules]\nfrozen = "//a:b"\n'),
    "decoupling-config-not-strings": config_case('[modules]\ncontract = ["//a:b", 5]\n'),
    "decoupling-config-duplicates": config_case('[modules]\ncontract = ["bad", "bad"]\n'),
    "decoupling-config-order-of-lists": config_case('[contract]\nmay_use = 5\n[tests]\nsimulation = 5\n[modules]\nfrozen = ["x"]\nfake = ["y"]\n'),
    "decoupling-config-order-of-contract": config_case("[contract]\nmay_use = 5\nallow = 5\n"),
    "decoupling-config-bad-pattern": config_case('[modules]\ncomponent = ["//a/*:b"]\n'),
    "decoupling-config-empty-pattern": config_case('[modules]\ncomponent = [""]\n'),
    "decoupling-config-quoted-pattern": config_case('[modules]\ncomponent = ["it\'s \\u00e9\\n"]\n'),
    "decoupling-config-layer-without-architecture": config_case('[modules]\ncontract = ["low"]\n'),
    "decoupling-config-layers": config_case('[modules]\ncontract = ["low"]\ncomponent = ["high", "//main:*"]\n', architecture=ARCHITECTURE),
    "decoupling-config-unknown-layer": config_case('[modules]\ncontract = ["middle"]\n', architecture=ARCHITECTURE),
    "decoupling-config-testkit": decoupling_case(edited({"lib/kit/BUCK": LOAD + call("c_library", "kit", srcs=[])}), base=SHOP, config='[modules]\ncomponent = ["//lib/**"]\n[tests]\nintegration = ["//lib/kit:*"]\n',
                                                 architecture=ARCHITECTURE),
    "decoupling-config-allow-not-a-list": config_case("[contract]\nallow = 5\n"),
    "decoupling-config-allow-duplicates": config_case('[contract]\nallow = ["a", "a"]\n'),
    "decoupling-config-allow-bad-symbol": config_case('[contract]\nallow = ["a b"]\n'),
    "decoupling-architecture-first": config_case("[modules\n", architecture="[layers\n"),
    "decoupling-architecture-not-utf8": config_case("", architecture=b"\xff"),
    "decoupling-architecture-missing": config_case("", inputs={"architecture": "ghost.toml"}),
    "decoupling-architecture-bad": config_case("", architecture="[layers]\norder = []\n"),
    # ----------------------------------------------------------------------------------------------------- baseline
    "decoupling-baseline-empty": baseline_case(""),
    "decoupling-baseline-missing": decoupling_case(inputs={"baseline": "ghost.toml"}),
    "decoupling-baseline-not-toml": baseline_case("unused-dep = [\n"),
    "decoupling-baseline-not-utf8": baseline_case(b"\xff"),
    "decoupling-baseline-unknown": baseline_case('zeta = 1\nunused-dep = 5\nalpha = []\n"" = 1\n'),
    "decoupling-baseline-unknown-empty": baseline_case('"" = 1\n'),
    "decoupling-baseline-not-a-list": baseline_case('unused-dep = "a"\n'),
    "decoupling-baseline-not-strings": baseline_case("missing-export = [5]\nunused-dep = []\n"),
    "decoupling-baseline-bad-key": baseline_case('unused-dep = ["a  -> b"]\n'),
    "decoupling-baseline-three-parts": baseline_case('unused-dep = ["a -> b -> c"]\n'),
    "decoupling-baseline-unsorted": baseline_case('unused-dep = ["b", "a"]\n'),
    "decoupling-baseline-duplicates": baseline_case('unused-dep = ["a", "a"]\n'),
    "decoupling-baseline-order-of-rules": baseline_case('contract-has-behaviour = ["b", "a"]\nunused-dep = ["b", "a"]\n'),
    "decoupling-baseline-stale": baseline_case('unused-dep = ["a -> b", "a : b", "z"]\ncontract-has-behaviour = ["//x:y : puts"]\n'),
    "decoupling-baseline-tolerated": decoupling_case(UNUSED, base=SHOP, baseline='unused-dep = ["//a:a -> //b:b", "//lib/base:base -> //contracts/clock:clock", "//z:z"]\n'),
    "decoupling-baseline-after-violations": baseline_case("x = [\n", facts={"base": None}),
    # ------------------------------------------------------------------------------------------------ the merge base
    "decoupling-frozen-null": decoupling_case(files={"gitfacts/gitfacts.json": json.dumps(gitfacts(None)).encode()}),
    "decoupling-frozen-error": decoupling_case(frozen={"error": "no model: x"}),
    "decoupling-frozen-error-number": decoupling_case(frozen={"error": [1, "a", None]}),
    "decoupling-frozen-list": decoupling_case(frozen=["a"]),
    "decoupling-frozen-list-error": decoupling_case(frozen=["error"]),
    "decoupling-frozen-string": decoupling_case(frozen="an error"),
    "decoupling-frozen-plain-string": decoupling_case(frozen="text"),
    "decoupling-frozen-number": decoupling_case(frozen=5),
    "decoupling-frozen-no-files": decoupling_case(frozen={"paths": []}),
    "decoupling-frozen-no-paths": decoupling_case(frozen={"files": {}}),
    "decoupling-frozen-paths-number": decoupling_case(frozen={"files": {}, "paths": 5}),
    "decoupling-frozen-paths-mixed": decoupling_case(frozen={"files": {}, "paths": ["a", None]}),
    "decoupling-frozen-file-not-listed": decoupling_case(frozen={"files": {}, "paths": ["a/BUCK"]}),
    "decoupling-frozen-files-list": decoupling_case(frozen={"files": ["a/BUCK"], "paths": ["a/BUCK"]}),
    "decoupling-frozen-files-string": decoupling_case(frozen={"files": "a/BUCK", "paths": ["a/BUCK"]}),
    "decoupling-frozen-files-number": decoupling_case(frozen={"files": 5, "paths": ["a/BUCK"]}),
    "decoupling-frozen-blob-number": decoupling_case(frozen={"files": {"a/BUCK": 5}, "paths": ["a/BUCK"]}),
    "decoupling-frozen-blob-bad": decoupling_case(frozen={"files": {"a/BUCK": "../x"}, "paths": ["a/BUCK"]}),
    "decoupling-frozen-blob-missing": decoupling_case(frozen={"files": {"a/BUCK": "a" * 40}, "paths": ["a/BUCK"]}),
    "decoupling-frozen-buck-bad": header_case(CLOCK, frozen={"files": {"a/BUCK": blob(CLOCK)}, "paths": ["a/BUCK"]}),
    "decoupling-frozen-buck-nul-path": decoupling_case(frozen={"files": {"a\0/BUCK": blob("")}, "paths": ["a\0/BUCK"]}, files={"gitfacts/blobs/" + blob(""): b""}),
    "decoupling-frozen-header-not-read": decoupling_case(frozen={"paths": sorted(SHOP), "files": {path: blob(text) for path, text in SHOP.items() if path.endswith("BUCK")}}),
    "decoupling-gitfacts-bad": decoupling_case(files={"gitfacts/gitfacts.json": b"[]"}),
    "decoupling-gitfacts-unread": config_case("", files={"gitfacts/gitfacts.json": b"["}),
    # ------------------------------------------------------------------------------------------------ the interfaces
    "decoupling-interface-same": header_case(CLOCK.replace("\n", "  \r\n").replace("(void)", "(/* none */ void)")),
    "decoupling-interface-changed": header_case(CLOCK.replace("int clock_now", "long clock_now")),
    "decoupling-interface-removed-declaration": header_case(CLOCK.replace("int clock_now(void);\n", "")),
    "decoupling-interface-reordered": header_case("int b(void);\nint a(void);\nint c(void);\n", "int a(void);\nint b(void);\nint c(void);\n"),
    "decoupling-interface-repeated": header_case("int a(void);\nint b(void);\nint a(void);\n", "int a(void);\nint a(void);\nint a(void);\n"),
    "decoupling-interface-extended": header_case(CLOCK.replace("#endif", "int clock_more(void);\nstruct late { int x; };\n#endif")),
    "decoupling-interface-header-removed": decoupling_case(edited({"contracts/clock/clock.h": None}), base=SHOP),
    "decoupling-interface-header-not-listed": decoupling_case(edited({"contracts/clock/BUCK": LOAD + call("c_library", "clock") + call("c_library", "fake", srcs=["fake.c"], headers=["fake.h"])}), base=SHOP),
    "decoupling-interface-module-gone": decoupling_case(edited({"contracts/clock/BUCK": LOAD + call("c_library", "fake", srcs=["fake.c"], headers=["fake.h"])}), base=SHOP),
    "decoupling-interface-not-shared": header_case("", path="parts/cart/src/inner.h", config=CONFIG + ""),
    "decoupling-interface-frozen-list": decoupling_case(edited({"lib/base/base.h": ""}), base=SHOP, config='[modules]\nfrozen = ["//lib/**"]\n'),
    "decoupling-interface-frozen-fake": decoupling_case(edited({"lib/base/base.h": ""}), base=SHOP, config='[modules]\nfrozen = ["//lib/**"]\nfake = ["//lib/base:base"]\n'),
    "decoupling-interface-reached-private": decoupling_case(
        edited({"parts/cart/src/inner.h": "#define INNER 2\n", "parts/cart/cart.h": '#include "src/inner.h"\n'}),
        base=edited({"parts/cart/cart.h": '#include "src/inner.h"\n#include "cart.h"\n'}), config='[modules]\nfrozen = ["//parts/**"]\n'),
    "decoupling-interface-shadowed": header_case(CLOCK + "#define clock_now other\n#undef clock\n#define nothing 1\n#define void int\n#define clock_now again\n"),
    "decoupling-interface-shadowed-directive": header_case("#define A B\n#if C\n#endif\n#define B 1\n#define C 1\n#define define 1\n", "#define A B\n#if C\n#endif\n"),
    "decoupling-interface-shadow-in-literal": header_case("char *a = \"word\" 'w';\n#error some text\n#define word 1\n#define some 1\n#define w 2\n", "char *a = \"word\" 'w';\n#error some text\n"),
    "decoupling-interface-pragma": header_case(CLOCK + "#pragma once\n#pragma pack(1)\n# /**/ pragmatic\n"),
    "decoupling-interface-function-body": header_case("static inline int f(void) { if (1) { return 2; } return 3; }\nint g(void)\n{\n  return 1;\n}\nint h;\n",
                                                      "static inline int f(void) { if (1) { return 2; } return 3; }\nint h;\n"),
    "decoupling-interface-braces": header_case("struct a { int x; } a;\nenum { B, C };\nint x[] = { 1, 2 };\n} ) ; int z;\n", "struct a { int x; } a;\nenum { B, C };\nint x[] = { 1, 2 };\n"),
    "decoupling-interface-directive-in-braces": header_case("struct a {\n#if X\n int x;\n#endif\n};\nint\n#define Q 1\nb;\n", "struct a {\n int x;\n};\nint b;\n"),
    "decoupling-interface-unclosed": header_case("int a(\nint b;\n", "int a(\nint c;\n"),
    "decoupling-interface-tokens": header_case("x = 0x1fULL + 1.5e3 - .5 ... \"a\\\"b\" 'c' @ é ;\n", "x = 0x1fULL + 1.5e-3 - .5 ... \"a\\\"b\" 'c' @ é ;\n"),
    "decoupling-interface-unclosed-literals": header_case("a = \"x \\\" y;\nb = 'q;\nc;\n", "a = \"x \\\"  y;\nb = 'q;\nc;\n"),
    "decoupling-interface-odd-spaces": header_case("int\u00a0a;\n#define\u2003X\u00a0\u00a01\n#\u180edefine Y\n#define Z \x1c \x85 2\n", "int a;\n#define X 1\n"),
    "decoupling-interface-macro-forms": header_case("#define M(a) a\n#define N (a)\n%:define P 1\n# define  \t Q\n#define\n#define 1\n", "#define M (a) a\n#define N(a)\n#define P 1\n#define Q\n"),
    "decoupling-interface-splices": header_case("int a\\\n;\n\n\nint b;\nint d;\n", "int \\\n\\\na;\nint b;\nint\nc\n;\n"),
    "decoupling-interface-comment-lines": header_case("/* a\nb\nc */ int x;\n", "/* a\nb\nc */ int a;\n/*\n*/\nint b; int c; /*\n*/ int d;\n"),
    "decoupling-interface-open-comment": header_case("int a;\n/* int b;\n", "int a;\nint b;\n"),
    "decoupling-interface-not-utf8": decoupling_case(edited({"contracts/clock/clock.h": b"int \xff\xfe;\n"}), base=edited({"contracts/clock/clock.h": b"int \xff;\n"})),
}
DEPTHS = (("a1", 493), ("as", 492), ("t", 328))
CASES.update(depth_cases("decoupling-config", lambda text: config_case(text), DEPTHS))
CASES.update(depth_cases("decoupling-architecture", lambda text: config_case("", architecture=text), DEPTHS))
CASES.update(depth_cases("decoupling-baseline", lambda text: baseline_case(text), DEPTHS))
CASES.update({"decoupling-joined-%d" % count: value_case(joined(count)) for count in (988, 989)})
CASES.update({"decoupling-joined-glob-%d" % count: value_case('glob(["*.c"]) + ' + joined(count - 1)) for count in (979, 980)})


def clock_base(headers):
    """The contract's BUCK file of the merge base lists HEADERS; the head is SHOP."""
    return decoupling_case(base=edited({"contracts/clock/BUCK": LOAD + call("c_library", "clock", headers="=" + headers)}))


# The merge base is modelled one Python frame deeper than the head.
CASES.update({"decoupling-joined-base-%d" % count: clock_base(joined(count, '["clock.h"]')) for count in (987, 988)})
CASES.update({"decoupling-joined-base-glob-%d" % count: clock_base('glob(["cl*.h"]) + ' + joined(count - 1, '["clock.h"]')) for count in (978, 979)})


def deep_argument(count):
    return call("c_library", "deep", visibility="=a" + ".b" * count)


# The deepest argument ast.parse takes, in one the judge does not read: CPython has three levels less for the first file.
CASES.update({"decoupling-nested-first-%d" % count: decoupling_case(edited({"a/BUCK": deep_argument(count)})) for count in (9990, 9991)})
CASES.update({"decoupling-nested-later-%d" % count: decoupling_case(edited({"z/BUCK": deep_argument(count)})) for count in (9993, 9994)})
CASES.update({"decoupling-nested-base-%d" % count: decoupling_case(base=edited({"a/BUCK": deep_argument(count)})) for count in (9993, 9994)})
CASES.update({"decoupling-nested-base-first-%d" % count: decoupling_case({"a/a.h": ""}, base={"a/BUCK": deep_argument(count)}) for count in (9990, 9991)})
