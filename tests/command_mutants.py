"""Cases of `rigor mutants`: the reports and the perf evidence of the judge's own cases (`differential_mutants.py`) under a
policy of the command's own form, and what only the command does."""

import command_approvals as approvals
import command_baselines as baselines
import command_checks as checks
import command_judged
import differential_mutants as judge

PERF_TABLE = '[module."%s".perf."%s"]\nclass = "O(n)"\n' % (judge.CORE, judge.PERF)
MODULES = '[module."%s"]\n[module."%s"]\n' % (judge.CORE, judge.UTIL)


def mutants(world, policy="modules.toml", reports="reports", *more):
    return ["mutants", "--results", world.at(reports), "--policy", world.at(policy), *more]


def alone(case):
    case.stand_in_only = True
    return case


def judged(case):
    """The case's reports with and without its perf evidence, judged for the grade's cell and for the default one."""
    def made(world):
        kept = {name: data for name, data in case["files"].items() if name.split("/")[0] in ("reports", "perf")}
        checks.placed(world, dict(case, files=kept))
        modules = "".join('[module."%s"]\n' % label for label in (judge.CORE, judge.UTIL) if any(label.encode() in data for data in kept.values())) or MODULES
        world.write("modules.toml", modules)
        world.write("perf.toml", modules + (PERF_TABLE if any(name.startswith("perf/") for name in kept) else ""))
        world.hidden += ["modules.toml", "perf.toml"]
        return [mutants(world, "perf.toml", "reports", "--perf-results", world.at("perf"), "--product-cell", "product", "--out", world.at("perf.json")),
                mutants(world, "modules.toml", "reports", "--out", world.at("out.json"))]
    made.case = case
    return alone(made)


def of_the_judge():
    """One command case for every different set of reports and evidence."""
    found, seen = {}, set()
    for name, case in judge.CASES.items():
        given = tuple(sorted((path, data) for path, data in case["files"].items() if path.split("/")[0] in ("reports", "perf")))
        odd = case.get("dirs") or case.get("links")
        if case.get("manifest") is None and (odd or given not in seen) and case["inputs"]["reports"] == "reports":
            seen.add(given)
            found["judged-" + name] = judged(case)
    return found


def put_reports(world, *reports, directory="reports"):
    for number, report in enumerate(reports):
        world.write("%s/%03d.json" % (directory, number), judge.raw(report))


def policies(*texts):
    def case(world):
        put_reports(world, judge.report(), judge.UTIL_REPORT)
        return [mutants(world, world.write("%d.toml" % number, text)) for number, text in enumerate(texts)]
    return alone(case)


def of_perf(text, module="//a:a"):
    return '[module."%s"]\nperf = %s\n' % (module, text)


def skipping(labels, *files, cell="root"):
    """Functions the generator could not reach, in FILES, under a policy with the modules LABELS."""
    def case(world):
        skipped = [{"name": "f%d" % number, "file": file, "reason": reason} for number, (file, reason) in enumerate((file, reason) for file in files for reason in ("header", "macro"))]
        put_reports(world, judge.report(sources=[judge.source(skipped=skipped)], label=labels[0]))
        world.write("policy.toml", "".join('[module."%s"]\n' % label for label in labels))
        return [mutants(world, "policy.toml", "reports", "--product-cell", cell, "--out", world.at("out.json"))]
    return alone(case)


TREE = "buck-out/v2/gen/root/abc/core/__core__/buck-headers/"
HEADERS = [TREE + name for name in ("core/a.h", "core", "coreless/a.h", "core/buck-headers/util/b.h", "x/buck-headers/core/c.h", "x/buck-headers/y.h", "/x.h", "", "util/deep/d.h", "util/e.h")] + [
    "buck-out/v2/art/root/abc/a.h", "buck-out/v2/gen/gate/abc/buck-headers/core/a.h", "./buck-out//v2/gen/root/x/../buck-headers/core/a.h", "/usr/include/a.h", "/usr", "/home/buck-out/v2/gen/x/a.h",
    "core/a.h", "external/a.h", "buck-out/v2/gen/root", "buck-headers/core/a.h", "../buck-out/v2/gen/x/y"]


def approved(*made, reports=None, **options):
    """Survivors with real approvals."""
    def case(world):
        approvals.start(world)
        world.hidden.append("repo")
        put_reports(world, *(reports or [judge.report([judge.mutant(1), judge.SURVIVOR, dict(judge.SURVIVOR, id="%016x" % 4)]), judge.UTIL_REPORT]))
        world.write("modules.toml", MODULES)
        for changes in made:
            approvals.put(world, approvals.canonical(approvals.approval(world, **{"scope": "%016x" % 3, "kind": "equivalent-mutant", **changes})), **options)
        return [mutants(world, "modules.toml", "reports", "--out", world.at("out.json"), *checks.signed(world), "--repo", world.at("repo"), "--head", world.head)]
    return alone(case)


def options(world):
    approvals.start(world)
    world.hidden.append("repo")
    put_reports(world, judge.report(), judge.UTIL_REPORT)
    world.write("modules.toml", MODULES)
    world.mkdir("none")
    world.link("linked", "reports")
    runs = [mutants(world, "gone.toml"), mutants(world, "modules.toml", "gone"), mutants(world, "gone.toml", "gone"), mutants(world, "modules.toml", "none"), mutants(world, "modules.toml", "linked"),
            mutants(world, "reports"), mutants(world, "gone.toml", "reports", "--approvals", "x"), mutants(world, "modules.toml", "reports", "--approvals", "x"),
            mutants(world, "modules.toml", "reports", "--approvals", "x", "--repo", world.at("repo")), mutants(world, "modules.toml", "reports", "--approvals", world.at("gone"), "--repo", world.at("repo"), "--head", "nope"),
            mutants(world, "modules.toml", "reports", "--perf-results", "gone"), mutants(world, "modules.toml", "reports", "--perf-results", ""), mutants(world, "modules.toml", "reports", "--perf-results", world.at("reports")),
            mutants(world, "modules.toml", "reports", "--product-cell", ""), mutants(world, "modules.toml", "reports", "--repo", "", "--head", "")]
    return runs


def nested(depth):
    return of_perf("[" * depth + "]" * depth)


CASES = {
    "mutants-usage": baselines.usage(["mutants"], ["mutants", "--results", "r"], ["mutants", "--results", "r", "--policy", "p", "x"], ["mutants", "--perf"]),
    "mutants-options": alone(options),
    "mutants-policy": policies("", "x = 1\n", "module = 1\n", "module = []\n", "[module]\nx = 1\n", "[module.bad]\n", '[module."//a:a"]\nx = 1\n', '[[module."//a:a"]]\n', "[module", b"\xff", MODULES,
                               MODULES + "[other]\n", '[module."gate//a:a"]\n[module."//b:b"]\n', '[module."//a:a"]\nperf = {}\n', '[module."//b:b"]\n[module."//a:a"]\nx = 1\n[module.bad]\n', "[module]\n"),
    "mutants-policy-perf": policies(*map(of_perf, ("1", "[]", '"x"', "{x = 1}", '{"//t:t" = 1}', '{"//t:t" = {}}', '{"//t:t" = {class = 1}}', '{"//t:t" = {class = "O(1)", x = 1}}', '{"//t:t" = {class = "o(1)"}}',
                                                     '{"//t:t" = {class = ["O(1)"]}}', '{"//t:t" = {class = "O(n log n)"}, bad = {class = "O(1)"}}', '{"é\\u0001" = {class = "O(1)"}}', '{"//t:t" = {class = "O(log n)"}}'))),
    "mutants-policy-perf-module": policies(of_perf("1", "//b:b\\u00e9"), of_perf("1", "x"), '[module."//b:b"]\nperf = 1\n[module."//a:a"]\nperf = 2\n'),
    "mutants-policy-depth": policies(*map(nested, (100, 490, 492, 493, 494, 495, 496, 497, 1000))),
    "mutants-headers": skipping(("//core:core", "//util/deep:deep"), *HEADERS),
    "mutants-headers-cell": skipping(("//core:core", "//util/deep:deep"), *HEADERS, cell="gate"),
    "mutants-headers-top-package": skipping(("//:core",), *HEADERS),
    "mutants-headers-other-cell": skipping(("gate//core:core", "root//util:x"), *HEADERS),
    "mutants-headers-odd-package": skipping(("//core/:core", "//core//util:x", "///:x"), *HEADERS, TREE + "core//a.h", TREE + "core//util/x.h", TREE + "//a.h"),
    "mutants-approved": approved({}, {"scope": "%016x" % 4}, {"scope": "%016x" % 5}),
    "mutants-approved-other-kind": approved({"kind": "witness-equivalent-mutant"}, {"kind": "suppression", "scope": "%016x" % 4}),
    "mutants-approved-forged": approved({}, sign_with="stranger"),
    "mutants-approved-foreign": approved({"repo_sha": "a" * 40}),
    "mutants-approved-twice": approved({}, {"reason": "again"}),
    "mutants-order": alone(lambda world: [put_reports(world, judge.UTIL_REPORT, judge.report(label="//z:z"), judge.report()), world.write("modules.toml", MODULES + '[module."//a:a"]\n[module."//zz:z"]\n')]
                           and [mutants(world, "modules.toml", "reports", "--out", world.at("out.json"))]),
    **command_judged.kept("mutants", of_the_judge()),
}
