"""stand_in.py PACK [ID...]: run grade.bxl over the trees a kept pack of the Python gate left (PACK/<id>/grade) and compare.

It stands in for the C driver until that exists (docs/driver.md): what the driver decides and writes between the commands, this
takes from the record of the Python grade. It goes with the Python gate. Environment: BUCK2 (the pinned one), GATE (a checkout of
c-rigor-gate at the frozen commit), GATE_TREE (what gate/make_tree.sh made of it; the programs are built there), JOBS."""
import glob
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
BUCK2, GATE, GATE_TREE = (os.environ[name] for name in ("BUCK2", "GATE", "GATE_TREE"))
sys.path.insert(0, os.path.join(GATE, "gate"))
from rigor_lib import contract, facts_third_party, grade_oracle, grade_tree, oracle_bundle, oracle_judge, sim_policy  # noqa: E402

FIRST = ["contract", "suppressions", "buckfiles", "semantic-suppressions", "symbols", "layering", "decoupling", "build", "structure",
         "mode-divergence", "applicability", "tests-release", "tests-san", "tests-msan", "tests-tsan", "tests-stub"]
LATER = ["fuzz", "sim", "oracle", "perf", "mutants", "witness-tests", "mutants-witness"]
GENERATED = ("\n[buck2]\n  file_watcher = fs_hash_crawler\n", "\n[rigor]\n  tools = project//grade/tools\n")   # more of the `.buckconfig`
COUNTS = {"actions", "seconds", "executed_actions", "cached_actions", "stderr_tail"}
NOTHING_TO_DO = {"no-fuzz-targets", "no-sim-targets", "not-applicable"}   # nothing was built for such a result: no word of the driver
BESIDE_PRODUCT = ["product.toml", "policy.toml", "ram-budget.toml", "expected-tests.json", "expected-tests.previous.json", "architecture.toml",
                  "decoupling.toml", "decoupling-baseline.toml", "fuzz-regressions.json", "sim.toml", "sim-regressions.json",
                  "oracle-policy.toml", "oracle-normalise.toml", "oracle-excluded.toml"]


def load(path):
    with open(path, "rb") as file:
        return json.loads(file.read())


def load_if(path):
    return load(path) if os.path.isfile(path) else None


def write(path, data):
    with open(path, "wb") as file:
        file.write(data)


def build_programs():
    """The directory with the programs of the commit of GATE_TREE, built now: an older build would prove nothing about this tree."""
    if subprocess.run(["git", "-C", GATE_TREE, "status", "--porcelain"], check=True, capture_output=True).stdout:
        sys.exit("%s is not what gate/make_tree.sh made" % GATE_TREE)
    call = [BUCK2, "build", "--target-platforms", "toolchains//:linux_release", "--show-full-simple-output", "gate//native:programs"]
    built = subprocess.run(call, cwd=GATE_TREE, check=True, stdout=subprocess.PIPE, text=True).stdout.strip()
    subprocess.run([BUCK2, "kill"], cwd=GATE_TREE, check=True, capture_output=True)
    return built


def use_gate(root):
    """Put the gate of GATE_TREE, at its commit, where the Python gate was."""
    commit = subprocess.run(["git", "-C", GATE_TREE, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout
    mark = os.path.join(os.path.dirname(root), "gate-of-" + os.path.basename(root))
    if os.path.isfile(mark) and load_text(mark) == commit:
        return
    shutil.rmtree(os.path.join(root, "gate"))
    os.mkdir(os.path.join(root, "gate"))
    with subprocess.Popen(["git", "-C", GATE_TREE, "archive", commit.strip()], stdout=subprocess.PIPE) as archive:
        left_out = ["--exclude=" + name for name in sorted(grade_tree._GATE_SKIPPED)]
        subprocess.run(["tar", "-x", "--anchored", *left_out, "-C", os.path.join(root, "gate")], stdin=archive.stdout, check=True)
    if archive.returncode != 0:
        raise RuntimeError("git archive failed")
    write(mark, commit.encode())


def load_text(path):
    with open(path, encoding="utf-8") as file:
        return file.read()


def refusal(out, log, plan):
    """Why the driver must not read the answer of a command that ended with exit 0, or None (docs/driver.md)."""
    if load(out)["plan"] != plan:
        return "the command read another plan"
    failed = infrastructure_failures(log)
    return "the farm failed, not the product: %s" % failed[0] if failed else None


def infrastructure_failures(log):
    """The actions of an event log that failed without a verdict of their program: the last try ended with anything but an exit
    code or a time limit. Buck2 gives both kinds to a BXL script as the same error text."""
    failed = []
    with gzip.open(log, "rt", encoding="utf-8") as lines:
        next(lines)
        for line in lines:
            action = ((((json.loads(line).get("Event") or {}).get("data") or {}).get("SpanEnd") or {}).get("data") or {}).get("ActionExecution")
            if action and action["failed"]:
                status = [command["status"] for command in action["commands"]][-1:]
                if not status or not {"Failure", "Timeout"} & set(status[0]):
                    failed.append("%s: %s" % (action["name"], json.dumps(status)[:300]))
    return failed


PROGRAMS = build_programs()


class Grade:
    """The kept grade at `work`, with one of its trees ("tree" or "tree-witness") made ready for grade.bxl."""

    def __init__(self, work):
        self.work, self.kept, self.answers, self.refused, self.packed = work, {}, {}, None, {}

    def record(self, name):
        return load_if(os.path.join(self.work, "judges", name + ".json"))

    def make_ready(self, tree):
        root = os.path.join(self.work, tree)
        with open(os.path.join(root, ".buckconfig"), "r+") as config:
            text = config.read()
            config.write("".join(added for added in GENERATED if added not in text))
        use_gate(root)
        self.kept[tree] = os.path.join(self.work, "python-packages-" + tree)
        generated = os.path.join(root, "grade", "product")
        if os.path.isdir(generated) and not os.path.isdir(self.kept[tree]):
            os.rename(generated, self.kept[tree])
        shutil.rmtree(os.path.join(root, "grade"), ignore_errors=True)
        inputs = os.path.join(root, "grade", "inputs")
        os.makedirs(inputs)
        write(os.path.join(inputs, "BUCK"), b"")
        shutil.copy(os.path.join(PROGRAMS, "rigor"), os.path.join(inputs, "rigor"))
        tools = os.path.join(root, "grade", "tools")
        shutil.copytree(PROGRAMS, tools, ignore=lambda _, __: ["rigor"])
        exported = ['export_file(name = "%s", visibility = ["PUBLIC"])\n' % name for name in sorted(os.listdir(tools))]
        write(os.path.join(tools, "BUCK"), "".join(exported).encode())
        given = os.path.join(self.work, "inputs")
        for source in [os.path.join(self.work, "approvals.resolved.json"), os.path.join(given, "TASK.toml"), os.path.join(given, "sim-salt")] + [
                os.path.join(given, "product", name) for name in BESIDE_PRODUCT]:
            if os.path.isfile(source):
                shutil.copyfile(source, os.path.join(inputs, os.path.basename(source)))
        self.packed[tree] = {}
        for name, directory in (("gitfacts", os.path.join(self.work, "gitfacts")), ("witness", os.path.join(given, "witness")),
                                ("oracle", os.path.join(given, "oracle")), ("perf", os.path.join(given, "perf")),
                                ("product", os.path.join(root, "product"))):
            if os.path.isdir(directory):
                self.packed[tree][name + ".tar"] = self.pack_once(directory, os.path.join(inputs, name + ".tar"), tree + "-" + name)
        paths = self.record("buckfiles.plan") or {"product_paths": []}
        write(os.path.join(inputs, "product-paths.json"), json.dumps(paths).encode())
        return inputs

    def pack_once(self, directory, archive, name):
        """The product's archive is made before the files Buck2 cannot hold (a backslash in the name) leave the directory it reads. Returns the
        sha256 and the size of what was packed, for the plan, as the driver takes them."""
        kept = os.path.join(self.work, "archive-" + name)
        if not os.path.isfile(kept):
            pack(directory, kept)
            if name.endswith("-product"):
                for base, _, files in os.walk(directory):
                    for file in [file for file in files if "\\" in file]:
                        os.unlink(os.path.join(base, file))
        shutil.copyfile(kept, archive)
        with open(kept, "rb") as packed:
            data = packed.read()
        return {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}

    def use_package(self, tree, name):
        source = os.path.join(self.kept[tree], name)
        if os.path.isdir(source):
            shutil.copytree(source, os.path.join(self.work, tree, "grade", "product", name))

    def write_oracle(self):
        given = os.path.join(self.work, "inputs")
        sibling = {name: os.path.join(given, "product", name) if os.path.isfile(os.path.join(given, "product", name)) else None
                   for name in (grade_oracle.POLICY_NAME, grade_oracle.EXCLUDED_NAME)}
        if not os.path.isdir(os.path.join(given, "oracle")):
            return
        bundle = oracle_bundle.load(os.path.join(given, "oracle"))
        excluded = oracle_judge.load_excluded(sibling[grade_oracle.EXCLUDED_NAME])
        due = [name for name in bundle.ids if name not in excluded.entries]
        replayer = oracle_judge.load_policy(sibling[grade_oracle.POLICY_NAME]).replayer
        package = os.path.join(self.work, "tree", "grade", "product", "gate-oracle")
        os.makedirs(os.path.join(package, "files"))
        write(os.path.join(package, "BUCK"), grade_oracle.build_file_text("product" + replayer, due).encode())
        for name in due:
            shutil.copyfile(os.path.join(given, "oracle", "files", name + ".trace"), os.path.join(package, "files", name + ".trace"))

    def flags(self):
        salt = os.path.join(self.work, "inputs", "sim-salt")
        self.salt = sim_policy.load_salt(salt)[0].hex() if os.path.isfile(salt) else ""
        policy = sim_policy.load_policy(os.path.join(self.work, "inputs", "product", "policy.toml"))
        days = policy.soak_required(self.tier())
        self.soak = policy.target if days else None
        return (["-c", "rigor.sim_salt=" + self.salt] if self.salt else []) + (["-c", "rigor.sim_soak_days=%d" % days] if days else [])

    def test_author(self):
        return contract.load_contract(os.path.join(self.work, "inputs", "TASK.toml")).role == contract.ROLE_TEST_AUTHOR

    def tier(self):
        plan = self.record("sim.plan")
        return plan["tier"] if plan else "nightly"

    def command(self, tree, stage, plan, flags):
        """Run one command of grade.bxl; its answer, or None with the reason in `refused` when the driver could not trust it."""
        root = os.path.join(self.work, tree)
        packages = sorted(os.listdir(root + "/grade/product")) if os.path.isdir(root + "/grade/product") else []
        inputs = sorted({"plan.bzl", *os.listdir(root + "/grade/inputs")})
        whole = {"cell": "product", "inputs": inputs, "packages": packages, "test_author": self.test_author(), "tier": self.tier(), "trusted": sorted(facts_third_party.load(os.path.join(GATE, "third_party")).trusted), "archives": self.packed.get(tree, {}), **plan}
        whole["id"] = hashlib.sha256(("%s %s" % (stage, json.dumps(whole, sort_keys=True))).encode()).hexdigest()
        text = json.dumps(json.dumps(whole, ensure_ascii=True), ensure_ascii=True)
        write(os.path.join(root, "grade", "inputs", "plan.bzl"), ("PLAN = %s\n" % text).encode())
        log = "%s/c-%s.json-lines.gz" % (self.work, stage)
        if os.path.exists(log):   # Buck2 writes over it and leaves the rest of a longer one
            os.unlink(log)
        environment = {"HOME": self.work + "/home", "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TMPDIR": self.work + "/tmp"}
        call = [BUCK2, "bxl", "--target-platforms", "toolchains//:linux_release", "--event-log", log]
        with open("%s/c-%s.out" % (self.work, stage), "wb") as out, open("%s/c-%s.err" % (self.work, stage), "wb") as errors:
            code = subprocess.run(call + flags + ["gate//rules:grade.bxl:" + stage], cwd=root + "/product", env=environment, stdin=subprocess.DEVNULL,
                                  stdout=out, stderr=errors).returncode
        self.refused = "exit %d" % code if code else refusal("%s/c-%s.out" % (self.work, stage), log, whole["id"])
        self.answers[stage] = None if self.refused else load("%s/c-%s.out" % (self.work, stage))
        self.answers[stage + " tree"] = root
        return self.answers[stage]

    def stop(self, tree):
        """Stop the tree's daemon and forget where it listened: another grade's daemon may have that port by the next run."""
        root = os.path.join(self.work, tree, "product")
        if os.path.isdir(root):
            subprocess.run([BUCK2, "kill"], cwd=root, env={"HOME": self.work + "/home", "PATH": "/usr/bin:/bin"}, capture_output=True)
            shutil.rmtree(os.path.join(self.work, "home", ".buck", "buckd", os.path.realpath(self.work).lstrip("/"), tree), ignore_errors=True)

    def result(self, gate):
        return load_if(os.path.join(self.work, "results", gate + ".json"))

    def ran(self, gate):
        return self.result(gate) is not None

    def run(self):
        self.make_ready("tree")
        flags = self.flags()
        self.use_package("tree", "gate-perf")
        if self.command("tree", "first", {}, flags) is None:
            return
        self.take_table()
        if any(self.ran(gate) for gate in LATER):
            self.run_later(flags)

    def take_table(self):
        answer = self.answers["first"]["judged"].get("applicability")
        table = os.path.join(self.work, "tree", answer, "table") if answer else ""
        if os.path.isfile(table):
            shutil.copyfile(table, os.path.join(self.work, "tree", "grade", "inputs", "applicability.json"))

    def run_later(self, flags):
        self.use_package("tree", "gate-mutants")
        tests, mutants = self.record("witness-tests"), self.record("mutants-witness.plan") or {}
        elsewhere = ["witness-tests", "mutants-witness"] if tests and tests["inputs"]["status"] else []
        if mutants.get("modules"):   # built in the witness tree, though the results of the tests may be the head's
            elsewhere = ["mutants-witness"] + elsewhere[:1]
        elsewhere = [gate for gate in elsewhere if self.ran(gate)]
        gates = [gate for gate in LATER if self.ran(gate) and gate not in elsewhere]
        if "oracle" in gates and self.record("oracle")["inputs"]["plan"]:
            self.write_oracle()
        plan = self.record("witness-tests.plan") or {}
        inputs = os.path.join(self.work, "tree", "grade", "inputs")
        write(os.path.join(inputs, "witness-tests.plan.json"), json.dumps(plan).encode())
        manifest = self.record("mutants-witness")
        witness = {"equals_head": plan.get("equals_head", False), "judged": mutants.get("judged", []), "same": mutants.get("same", []), "layout": None,
                   "head": bool(manifest and manifest["inputs"]["head"])}
        layout = (self.record("mutants.plan") or plan).get("layout", {})
        common = {"apart": layout.get("apart", []), "soak": self.soak}
        if self.command("tree", "later", dict(common, gates=gates, witness=witness), flags) is None or not elsewhere:
            return
        self.stop("tree")
        self.run_witness(dict(common, gates=elsewhere, witness=dict(witness, layout=plan["layout"])), plan)

    def run_witness(self, plan, tests):
        inputs = self.make_ready("tree-witness")
        self.use_package("tree-witness", "gate-mutants")
        write(os.path.join(inputs, "witness-tests.plan.json"), json.dumps(tests).encode())
        mutants = self.answers["later"]["judged"].get("mutants")
        head = os.path.join(self.work, "tree", mutants, "result.json") if mutants else ""
        if plan["witness"]["head"] and os.path.isfile(head):
            shutil.copyfile(head, os.path.join(inputs, "mutants.json"))
        self.command("tree-witness", "witness", plan, [])

    # ---- the comparison

    def judged(self, gate):
        """(exit code, result or None, the driver's part, the stage) of our judgement of `gate`, or None."""
        for stage in ("witness", "later", "first"):
            answer = self.answers.get(stage)
            if answer and gate in answer["judged"]:
                directory = os.path.join(self.answers[stage + " tree"], answer["judged"][gate])
                with open(os.path.join(directory, "exit")) as file:
                    code = int(file.read())
                return code, load_if(os.path.join(directory, "result.json")), answer["driver"].get(gate, {}), stage
        return None

    def python_judgement(self, gate):
        pattern = os.path.join(glob.escape(self.work), "tree*", "buck-out/v2/art/project/*/grade/*/gate-judges/__j_%s__/judgement.json" % gate.replace("-", "_"))
        found = [load(path) for path in sorted(glob.glob(pattern))]
        return found[-1] if found else None

    def compare(self):
        same, different = [], []
        for gate in FIRST + LATER:
            ours, theirs, recorded = self.judged(gate), self.python_judgement(gate), self.result(gate)
            if recorded is None:
                continue   # NOT_RUN under Python: the C driver decides that from the gates before it
            why = difference(gate, ours, theirs, recorded)
            (different if why else same).append((gate, why))
        if self.other_layout():
            different.append(("the layout", self.other_layout()))
        return same, different

    def other_layout(self):
        """Where the layout of `first` is not the one Python planned from: the C driver writes `gate-mutants` from it."""
        plan = self.record("mutants.plan") or self.record("witness-tests.plan")
        if not plan or not self.answers["first"]:
            return None
        ours = dict(self.answers["first"]["layout"] or {}, apart=plan["layout"]["apart"])
        return None if ours == plan["layout"] else "python %s\n   ours   %s" % (json.dumps(plan["layout"])[:900], json.dumps(ours)[:900])


def difference(gate, ours, theirs, recorded):
    if theirs is None and "internal-error" in [item["rule"] for item in recorded["findings"]] and (ours is None or ours[0] == 2):
        return None   # Python stopped before its judge, and here nothing is judged either
    if theirs is None:
        return "the Python engine stopped before its judge: %s" % json.dumps(recorded)[:200]
    if ours is None:
        return "not judged by grade.bxl"
    code, result, driver, _ = ours
    if theirs["outcome"] == "error":
        return None if code == 2 and result["metadata"].get("error") == theirs["error"] else "error %s, ours %s" % (theirs["error"], json.dumps(result)[:300])
    if theirs["outcome"] == "not-run":
        return None if code == 1 and result is None else "not-run, ours exit %d" % code
    if result != theirs["result"] or code != (0 if result["status"] == "PASS" else 1):
        return "exit %d\n   python %s\n   ours   %s" % (code, json.dumps(theirs["result"], sort_keys=True)[:900], json.dumps(result, sort_keys=True)[:900])
    extra = without_counts(subtract(recorded["metadata"], result["metadata"]))
    for name in ("baseline", "package_sha256", "table"):   # the C driver adds them after the judge
        extra.pop(name, None)
    if NOTHING_TO_DO & {item["rule"] for item in result["findings"]}:
        driver = {}
    return None if extra == without_counts(driver) else "driver metadata: python %s, ours %s" % (extra, driver)


def subtract(whole, part):
    """`whole` without the keys of `part`, at any depth."""
    return {key: subtract(value, part[key]) if isinstance(value, dict) and isinstance(part.get(key), dict) else value
            for key, value in whole.items() if key not in part or (isinstance(value, dict) and isinstance(part[key], dict) and value != part[key])}


def without_counts(value):
    if not isinstance(value, dict):
        return value
    cleaned = {key: without_counts(item) for key, item in value.items() if key not in COUNTS}
    return {key: item for key, item in cleaned.items() if item != {}}


def pack(directory, archive):
    names = []
    for base, directories, files in os.walk(directory):
        names += [os.path.relpath(os.path.join(base, name), directory) for name in files]
        names += [os.path.relpath(os.path.join(base, name), directory) for name in directories if not os.listdir(os.path.join(base, name))]
    listed = b"".join(os.fsencode(name) + b"\0" for name in sorted(names, key=os.fsencode))
    subprocess.run(["tar", "--format=posix", "--pax-option=delete=atime,delete=ctime", "--mtime=@0", "--owner=0", "--group=0", "--numeric-owner",
                    "--mode=u=rwX,go=rX", "--no-recursion", "--null", "--verbatim-files-from", "-cf", archive, "-C", directory, "-T", "-"],
                   input=listed, check=True)


def forget_pages(directory):
    """Give the page cache of a tree back. It counts as memory of this run, and a pack has 17 GB of files."""
    for base, _, files in os.walk(directory):
        for name in files:
            try:
                file = os.open(os.path.join(base, name), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            except OSError:
                continue
            try:
                os.fdatasync(file)   # a dirty page stays
                os.posix_fadvise(file, 0, 0, os.POSIX_FADV_DONTNEED)
            except OSError:
                pass
            finally:
                os.close(file)


def one(work):
    grade = Grade(work)
    try:
        grade.run()
        return work, grade.compare(), {name: answer is not None for name, answer in grade.answers.items() if " " not in name}
    finally:
        grade.stop("tree")
        grade.stop("tree-witness")
        forget_pages(os.path.dirname(work))


def main():
    pack_directory, chosen = os.path.abspath(sys.argv[1]), sys.argv[2:]
    names = chosen or sorted(os.listdir(pack_directory))
    works = [os.path.join(pack_directory, name, "grade") for name in names if os.path.isdir(os.path.join(pack_directory, name, "grade", "tree", "product"))]
    equal = wrong = 0
    with ThreadPoolExecutor(int(os.environ.get("JOBS", "3"))) as pool:
        for work, (same, different), commands in pool.map(one, works):
            name = os.path.basename(os.path.dirname(work))
            equal, wrong = equal + len(same), wrong + len(different)
            print("%s: %d equal, %d different%s" % (name, len(same), len(different), "" if all(commands.values()) else " FAILED COMMANDS %s" % commands), flush=True)
            for gate, why in different:
                print("  %s: %s" % (gate, why), flush=True)
    print("%d trees, %d judgements equal, %d different" % (len(works), equal, wrong))
    sys.exit(wrong != 0)


if __name__ == "__main__":
    main()
