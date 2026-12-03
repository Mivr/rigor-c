"""A stand-in for the pinned Buck2 in the tests of `rigor grade`: it answers the commands of grade.bxl without building. `TWIST`, beside it in the
gate tree, names the fault to play."""
import hashlib
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tarfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TREE = os.path.dirname(os.path.dirname(HERE))
FIRST = ["contract", "suppressions", "buckfiles", "semantic-suppressions", "symbols", "layering", "decoupling", "build", "structure",
         "mode-divergence", "applicability", "tests-release", "tests-san", "tests-msan", "tests-tsan", "tests-stub"]
LAYOUT = {"apart": [], "binaries": [], "deps": {}, "external": [], "libs": [], "links": {}, "sourceless": [], "tests": []}
MODULE = {"apart": [], "binaries": [], "deps": {"//core:core": [], "//core:core_test": ["//core:core"]}, "external": ["gate//ctest:ctest"],
          "libs": ["//core:core"], "links": {"//core:core": [], "//core:core_test": ["//core:core", "gate//ctest:ctest"], "gate//ctest:ctest": []},
          "sourceless": [], "tests": ["//core:core_test"]}
COSTLY = {**MODULE, "binaries": ["//gate-perf:walk"], "deps": {**MODULE["deps"], "//gate-perf:walk": ["//core:core", "gate//ctest:perf"]},
          "links": {**MODULE["links"], "//gate-perf:walk": ["//core:core", "gate//ctest:perf"], "gate//ctest:perf": []}}
SECOND = {"//lib:lib": [], "//lib:lib_test": ["//lib:lib"]}
MODULES = {**MODULE, "deps": {**MODULE["deps"], **SECOND}, "libs": ["//core:core", "//lib:lib"], "tests": ["//core:core_test", "//lib:lib_test"],
           "links": {**MODULE["links"], "//lib:lib": [], "//lib:lib_test": ["//lib:lib", "gate//ctest:ctest"]}}
with open(os.path.join(HERE, "TWIST")) as given:
    TWIST = given.read().split()


def span(number, name, data):
    return [{"Event": {"span_id": number, "data": {"SpanStart": {"data": {name: {}}}}}},
            {"Event": {"span_id": number, "data": {"SpanEnd": {"data": {name: data}}}}}]


def action(status, failed):
    hit = "--no-remote-cache" not in sys.argv or "cached-anyway" in TWIST
    command = {"details": {"command_kind": {"command": {"RemoteCommand": {"cache_hit": hit}}}}, "status": status}
    return span(2, "ActionExecution", {"name": {"category": "judge"}, "failed": failed, "commands": [command]})


def events(tries):
    lines = [{"command_line_args": sys.argv, "trace_id": "t"}] + span(1, "Command", {}) + action({"Success": {}}, False)
    if "program-failed" in TWIST:
        lines += action({"Failure": {}}, True)
    if "farm-failed" in TWIST or ("farm-failed-once" in TWIST and tries == 1):
        lines += action({"Error": {"stage": "execute"}}, True)
    if "no-output" in TWIST:
        lines += action({"Success": {}}, True)
    if "no-command" in TWIST:
        lines += span(3, "ActionExecution", {"name": {}, "failed": True, "commands": []})
    if "not-fetched" in TWIST:
        lines += span(3, "Materialization", {"path": "buck-out/x", "success": False})
    if "unknown-span" in TWIST:
        lines += span(3, "SomethingNew", {})
    if "unknown-event" in TWIST:
        lines += [{"Event": {"data": {"SomethingNew": {}}}}]
    if "unknown-entry" in TWIST:
        lines += [{"SomethingNew": {}}]
    if "open-span" in TWIST:
        lines += span(3, "Load", {})[:1]
    if "end-without-start" in TWIST:
        lines += span(3, "Load", {})[1:]
    if "no-header" in TWIST:
        del lines[0]
    if "no-result" not in TWIST:
        lines.append({"Result": {"result": {"build_response" if "other-command" in TWIST else "bxl_response": {"errors": [{"message": "x"}] if "errors" in TWIST else []}}}})
    return lines + (span(4, "Load", {}) if "after-result" in TWIST else [])


def write_log(path, tries):
    if "no-log" in TWIST or ("log-of-first-try" in TWIST and tries == 2):
        return
    text = "".join(json.dumps(line) + "\n" for line in events(tries))
    with open(path, "w") as log:
        log.write(text[:-9] if "cut-log" in TWIST else text)


def judged(gate):
    document = {"findings": [], "gate": gate, "metadata": {}, "status": "PASS"}
    code = "0"
    if "wrong-code:" + gate in TWIST:
        code = "1"
    if "odd-code:" + gate in TWIST:
        code = "7"
    if "stop-code:" + gate in TWIST:
        code = "2"
    if "wrong-gate:" + gate in TWIST:
        document["gate"] = "other"
    if "wrong-status:" + gate in TWIST:
        document["status"] = "FAIL"
    if "hidden-error:" + gate in TWIST:
        document["findings"] = [{"rule": "r", "severity": "error"}]
    if "extra-member:" + gate in TWIST:
        document["more"] = 1
    if "fails:" + gate in TWIST:
        document.update(status="FAIL", findings=[{"rule": "r", "severity": "error"}])
        code = "1"
    if "internal:" + gate in TWIST:
        document.update(status="FAIL", findings=[{"rule": "internal-error", "severity": "error"}], metadata={"error": "InternalError: no"})
        code = "2"
    if "met-metadata:" + gate in TWIST:
        document["metadata"] = {"exit_code": 0}
    directory = os.path.join("product" if "in-product:" + gate in TWIST else "buck-out", "judged", gate)
    os.makedirs(os.path.join(TREE, directory), exist_ok=True)
    if "mutants-summary" in TWIST and gate == "mutants":
        document["metadata"] = {"approvals_used": [], "modules": {"//core:core": {"total": 1}, "//lib:lib": {"total": 1}}}
    if "no-result-file:" + gate in TWIST:
        return directory
    with open(os.path.join(TREE, directory, "result.json"), "w") as result:
        result.write("{" if "broken-result:" + gate in TWIST else json.dumps(document))
    if "only-exit:" + gate in TWIST:
        os.unlink(os.path.join(TREE, directory, "result.json"))
    if "no-exit:" + gate not in TWIST:
        with open(os.path.join(TREE, directory, "exit"), "w") as file:
            file.write(code + "\n")
    with open(os.path.join(TREE, directory, "table"), "w") as table:
        table.write("{}")
    return directory if "elsewhere:" + gate not in TWIST else "buck-out/../../results"


def touch_product(stage):
    product = os.path.join(TREE, "product")
    if "product-changed" in TWIST and stage == "first":
        with open(os.path.join(product, "core", "core.c"), "w") as file:
            file.write("int changed;\n")
    if "product-rewritten" in TWIST and stage == "first":
        path = os.path.join(product, "core", "core.c")
        with open(path, "rb") as file:
            data = file.read()
        os.unlink(path)
        with open(path, "wb") as file:
            file.write(data)
    if "product-grew" in TWIST and stage == "first":
        with open(os.path.join(product, "core", "new.c"), "w") as file:
            file.write("int added;\n")
    if "product-directory" in TWIST and stage == "first":
        os.mkdir(os.path.join(product, "core", "empty"))
    if "product-moved" in TWIST and stage == "first":   # the files stay what they are
        os.rename(os.path.join(product, "core"), os.path.join(TREE, "moved"))
        os.symlink(os.path.join(TREE, "moved"), os.path.join(product, "core"))
    if "product-shrank" in TWIST and stage == "first":
        os.unlink(os.path.join(product, "core", "core.c"))


def archives_of(inputs):
    """The sha256 and the size of every archive among the inputs: the plan must hold them."""
    found = {}
    for name in [name for name in os.listdir(inputs) if name.endswith(".tar")]:
        with open(os.path.join(inputs, name), "rb") as file:
            data = file.read()
        found[name] = {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
    return found


def change_archive(stage):
    """The product's archive is written again without its last entry, after the driver wrote it, for the next command. It ends as an archive
    should, so only the digest that the driver took of what it wrote tells the two apart."""
    path = os.path.join(TREE, "grade", "inputs", "product.tar")
    if "archive-changed" not in TWIST or stage != "first":
        return
    with tarfile.open(path) as archive:
        kept = [(member, archive.extractfile(member).read() if member.isfile() else None) for member in archive.getmembers()[:-1]]
    with tarfile.open(path, "w", format=tarfile.GNU_FORMAT) as archive:
        for member, data in kept:
            archive.addfile(member, None if data is None else io.BytesIO(data))


def verification(name, status, hit, errors="", category="verify_tree"):
    command = {"details": {"command_kind": {"command": {"RemoteCommand": {"cache_hit": hit}}}, "signed_exit_code": 1 if errors else 0, "stderr": errors},
               "status": {status: {}}}
    owner = {"TargetLabel": {"label": {"name": name, "package": "toolchains//"}, "configuration": {"full_name": "toolchains//:linux_release#1"}}}
    return span(2, "ActionExecution", {"name": {"category": category}, "key": {"owner": owner}, "failed": status != "Success", "commands": [command]})


def build():
    """The two commands that verify the toolchain. A twist for the daemon of the witness tree starts with `witness-`."""
    prefix = "" if TREE.endswith("/tree") else "witness-"
    step = "verify" if "--no-remote-cache" in sys.argv else "fetch"
    if "wait-" + step in TWIST:
        wait()
    targets = [word.rpartition(":")[2] for word in sys.argv if word.startswith("toolchains//:") and word != "toolchains//:linux_release"]
    lines, code = [{"trace_id": "t"}], 0
    if step + "-fails" in TWIST:
        code = 3
    for tree in [target.removesuffix("_ref") for target in targets] if step == "fetch" else []:
        if prefix + "unpacked-differently:" + tree in TWIST:
            lines += verification(tree, "Failure", False, "the tree is not the one of x.manifest:\nchanged: lib/a\nmissing: lib/a b.so\n", "fetched_tree")
            code = 3
        elif "not-unpacked:" + tree in TWIST:
            lines += verification(tree, "Failure", False, "tar: lib/a: Not found in archive\n", "fetched_tree")
            code = 3
        else:
            lines += verification(tree, "Success", True, "", "fetched_tree")
    for target in targets if step == "verify" else []:
        if prefix + "differs:" + target in TWIST:
            lines += verification(target, "Failure", False, "the tree is not the one of x.manifest:\nchanged: lib/a\nextra: lib/a b.so\n")
            code = 3
        elif "differs-and-says-nothing:" + target in TWIST:
            lines += verification(target, "Failure", False)
        elif "odd-verification:" + target in TWIST:
            lines += verification(target, "Success", False, None)
        elif "lost-farm:" + target in TWIST:
            lines += verification(target, "Error", False)
            code = 3
        elif prefix + "unverified:" + target not in TWIST:
            lines += verification(target, "Success", prefix + "from-cache:" + target in TWIST)
        if "twice:" + target in TWIST:
            lines += verification(target, "Success", False)
        if "often:" + target in TWIST:
            lines += 50 * verification(target, "Success", False)
    lines.append({"Result": {"result": {"build_response": {"errors": [{"message": "x"}] if code else []}}}})
    with open(sys.argv[sys.argv.index("--event-log") + 1], "w") as log:
        log.write("".join(json.dumps(line) + "\n" for line in lines)[:-9 if "cut-%s-log" % step in TWIST else None])
    print("BUILD FAILED" if code else "BUILD SUCCEEDED", file=sys.stderr)
    return code


def lane(stage, plan):
    """The two commands of `rigor lane-mutants`. The files of a module are REPORT-<its name> and PERF-<its name>, beside this file."""
    if stage == "lane_layout":
        module = COSTLY if os.path.isdir(os.path.join(TREE, "grade/product/gate-perf")) else MODULES if "two-modules" in TWIST else MODULE
        layout = "odd" if "odd-layout" in TWIST else None if "no-layout" in TWIST else module
        broken = None if "no-broken" in TWIST else {"product//core": "no rule"} if "broken" in TWIST else {}
        return {"broken": broken, "layout": layout, "plan": plan["id"]}
    made = {}
    for name in ["core", "lib"] if "two-modules" in TWIST else ["core"]:
        os.makedirs(os.path.join(TREE, "buck-out"), exist_ok=True)
        label = "//%s:%s" % (name, name)
        made[label] = {"perf": None, "report": None}
        for kind in ("perf", "report"):
            given, place = os.path.join(HERE, kind.upper() + "-" + name), "buck-out/%s-%s.json" % (kind, name)
            if os.path.exists(given) and not (kind == "report" and "not-built" in TWIST):
                shutil.copy(given, os.path.join(TREE, place))
                made[label][kind] = place
    for twist, place in (("elsewhere", "gate/tools/REPORT-core"), ("above", "buck-out/../gate/tools/REPORT-core")):
        if twist in TWIST:
            made["//core:core"]["report"] = place
    if "no-module" in TWIST:
        del made["//core:core"]
    return {"errors": ["core.c:1: no"] if "not-built" in TWIST else [], "modules": made, "plan": plan["id"]}


def daemon(command):
    """What Buck2 leaves behind: a process in the tree, which only `kill` with the same HOME finds."""
    info = os.path.join(os.environ["HOME"], "daemon-" + os.path.basename(TREE))
    if command == "kill" and os.path.exists(info):
        with open(info) as file:
            os.kill(int(file.read()), signal.SIGKILL)
        os.unlink(info)
    if command != "kill" and not os.path.exists(info):
        process = subprocess.Popen(["sleep", "90"], cwd=TREE, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        with open(info, "w") as file:
            file.write(str(process.pid))


def wait():
    """Until the test goes on."""
    here = os.path.join(TREE, "..", "..", "waits")
    open(here, "w").close()
    while os.path.exists(here):
        time.sleep(0.02)


def strange_environment():
    """What Buck2 would get from the caller."""
    strange = sorted(set(os.environ) - {"HOME", "LANG", "LC_CTYPE", "OLDPWD", "PATH", "PWD", "SHLVL", "TMPDIR", "_"})
    work = os.path.dirname(TREE)
    own = (os.environ["HOME"], os.environ["TMPDIR"]) == (os.path.join(work, "home"), os.path.join(work, "tmp"))
    return strange if own else strange + ["HOME", "TMPDIR"]


def main():
    if "sealed" in TWIST and strange_environment():
        print("got", strange_environment(), file=sys.stderr)
        return 1
    if "daemon" in TWIST:
        daemon(sys.argv[1])
    if sys.argv[1] == "kill":
        return 0
    if sys.argv[1] == "build":
        return build()
    if "wait-" + sys.argv[-1].rpartition(":")[2] in TWIST:
        wait()
    stage = sys.argv[-1].rpartition(":")[2]
    with open(os.path.join(TREE, "grade", "inputs", "plan.bzl")) as plan:
        plan = json.loads(json.loads(plan.read().partition(" = ")[2]))
    if plan["inputs"] != sorted(os.listdir(os.path.join(TREE, "grade", "inputs"))):
        print("the plan names other inputs", file=sys.stderr)
        return 1
    if plan["archives"] != archives_of(os.path.join(TREE, "grade", "inputs")):
        print("the plan's archives are not the files", file=sys.stderr)
        return 1
    with open(os.path.join(TREE, "plan-%s.json" % stage), "w") as kept:
        json.dump(plan, kept)
    counter = os.path.join(TREE, "tries-" + stage)
    tries = os.path.getsize(counter) + 1 if os.path.exists(counter) else 1
    with open(counter, "a") as file:
        file.write("x")
    write_log(sys.argv[sys.argv.index("--event-log") + 1], tries)
    touch_product("first" if stage == "lane_layout" else stage)
    change_archive(stage)
    if "daemon-stays" in TWIST and stage in ("first", "lane_layout"):
        subprocess.Popen(["sleep", "90"], cwd=TREE, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if "log-of-first-try" in TWIST and stage == "later" and tries == 1:
        return 2
    for twist in TWIST:
        if twist.startswith("exit-%s:" % stage):
            print("the farm is away", file=sys.stderr)
            return int(twist.partition(":")[2])
    if stage.startswith("lane_"):
        print(json.dumps(lane(stage, plan) | ({"plan": "0" * 64} if "stale-plan-lane" in TWIST else {})))
        return 0
    gates = [gate for gate in (FIRST if stage == "first" else plan["gates"]) if "not-judged:" + gate not in TWIST]
    answer = {"broken": {}, "driver": {"structure": {"exit_code": 0}}, "judged": {gate: judged(gate) for gate in gates}, "plan": plan["id"]}
    if "odd-driver" in TWIST:
        answer["driver"]["structure"] = "x"
    if "stale-plan" in TWIST:
        answer["plan"] = "0" * 64
    if stage == "first":
        answer.update(clean=["release"] if "one-mode-built" in TWIST else ["release", "san"], layout="odd" if "odd-layout" in TWIST else LAYOUT)
    if "with-module" in TWIST and stage == "first":
        answer["layout"] = MODULES if "two-modules" in TWIST else MODULE
    if "odd-layout" in TWIST:
        answer["layout"] = {"tests": [1]}
    if "short-layout" in TWIST:
        answer["layout"] = {"tests": []}
    if "no-layout" in TWIST:
        answer["layout"] = None
    if "broken-target" in TWIST:
        answer.update(broken={"product//core:core": "a select in deps"}, layout=None)
    if "broken-package" in TWIST:
        answer.update(broken={"product//core": "it does not parse"})
    if "no-broken" in TWIST:
        del answer["broken"]
    if stage == "later" and {"broken-target", "broken-package", "no-layout"} & set(TWIST) and {"fuzz", "sim", "oracle", "mutants"} & set(gates):
        return 1   # as the script does
    print("[]" if "odd-answer" in TWIST else json.dumps(answer))
    return 0


sys.exit(main())
