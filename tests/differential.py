#!/usr/bin/env python3
"""The recorder of tests/cases/judge: edge cases of the gates, and what the Python gate says to them. `tests/replay` runs them. Goes with the Python gate.
The streams have 25 more cases, which were added with `tests/replay` (tests/cases/README.md): do not write them again with `convert`.

    python3 -I tests/differential.py record GATE_DIR CASES_DIR [PREFIX...]  # run the Python gate, write CASES_DIR
    python3 -I tests/differential.py convert GATE_DIR CASES_DIR OUT_DIR     # CASES_DIR as the streams of tests/replay

The golden cases hold two judgements per gate. These add what a grade rarely records: malformed manifests, refused
roles and outputs, odd build statuses, odd contracts and git facts, malformed facts, policies and third-party lists,
every semantic rule (`differential_facts.py`), internal errors. Each case directory holds its
input files and `expected.json`: the exit code, stdout, the stderr line of an internal error and the result file
(or null), with the case directory written as @CASE@ and the scratch directory (a new one under $TMPDIR per run) as
@WORK@.
"""

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
import differential_applicability  # noqa: E402  (a sibling module: python3 -I leaves the script's directory off sys.path)
import differential_buckfiles  # noqa: E402
import differential_decoupling  # noqa: E402
import differential_facts  # noqa: E402
import differential_fuzz  # noqa: E402
import differential_modes  # noqa: E402
import differential_mutants  # noqa: E402
import differential_oracle  # noqa: E402
import differential_perf  # noqa: E402
import differential_sim  # noqa: E402
import differential_structure  # noqa: E402
import differential_suppressions  # noqa: E402
import differential_tests  # noqa: E402
import differential_witness  # noqa: E402
STATUS_OK = {"query": "ok", "targets": ["//a:t"], "modes": {"release": {"exit_code": 0, "outcomes": [["//a:t", "built"]]},
                                                          "san": {"exit_code": 0, "outcomes": [["//a:t", "built"]]}}}
TREE = [{"blob": "b" * 40, "kind": "blob", "mode": "100644", "path": "core/a.c"}]


def status_with(release=None, san=None, **top):
    document = json.loads(json.dumps(STATUS_OK))
    document["modes"]["release"].update(release or {})
    document["modes"]["san"].update(san or {})
    document.update(top)
    return document


def change(path, old_mode="100644", new_mode="100644", **extra):
    entry = {"added": [[1, "x"]], "new_blob": "c" * 40, "new_mode": new_mode, "old_blob": "d" * 40,
             "old_mode": old_mode, "patch_error": None, "path": path, "status": "M"}
    entry.update(extra)
    return entry


def facts(changed=(), tree=TREE, **top):
    document = {"base": "1" * 40, "changed": list(changed), "frozen": None, "head": "2" * 40, "merge_base": "3" * 40,
                "tree": list(tree), "version": 1}
    document.update(top)
    return document


TASK = 'id = "canary"\nallowed = ["core/**", "util/**"]\n'


def build_case(status, raw=None):
    data = raw if raw is not None else json.dumps(status).encode()
    return {"gate": "build", "files": {"status.json": data}, "inputs": {"status": "status.json"}}


def contract_case(task=TASK, document=None, raw=None):
    data = raw if raw is not None else json.dumps(document if document is not None else facts()).encode()
    return {"gate": "contract", "files": {"TASK.toml": task.encode() if isinstance(task, str) else task,
                                          "gitfacts/gitfacts.json": data},
            "inputs": {"gitfacts": "gitfacts", "task": "TASK.toml"}}


def manifest_case(manifest_bytes, gate="build", **extra):
    case = build_case(STATUS_OK)
    case.update({"gate": gate, "manifest": manifest_bytes})
    case.update(extra)
    return case


CASES = {
    "build-ok": build_case(STATUS_OK),
    "build-query-failed": build_case(dict(STATUS_OK, query="failed")),
    "build-query-number": build_case(dict(STATUS_OK, query=1)),
    "build-targets-empty": build_case(dict(STATUS_OK, targets=[])),
    "build-targets-empty-string": build_case(dict(STATUS_OK, targets="")),
    "build-targets-zero-float": build_case(dict(STATUS_OK, targets=0.0)),
    "build-targets-dict": build_case(dict(STATUS_OK, targets={"é": [1.5, None, True]})),
    "build-failed-and-missing": build_case(status_with(release={"outcomes": [["//a:t", "failed"], ["//b:u", "missing-output"]], "exit_code": 3})),
    "build-exit-nonzero-all-built": build_case(status_with(san={"exit_code": 2})),
    "build-exit-float-zero": build_case(status_with(release={"exit_code": 0.0}, san={"exit_code": False})),
    "build-exit-float": build_case(status_with(release={"exit_code": 1.5e-7}, san={"exit_code": 1e16})),
    "build-exit-string-zero": build_case(status_with(release={"exit_code": "0"})),
    "build-exit-missing": build_case(status_with(release={"exit_code": None}) | {"modes": {"release": {"outcomes": []}}}),
    "build-odd-outcome": build_case(status_with(release={"outcomes": [["//a:t", "weird"]]})),
    "build-odd-outcome-types": build_case(status_with(release={"outcomes": [[["l", 1], {"o": None}]]})),
    "build-outcomes-dict": build_case(status_with(release={"outcomes": {"ab": 1, "cd": 2}})),
    "build-outcomes-string": build_case(status_with(release={"outcomes": "ab"})),
    "build-outcomes-number": build_case(status_with(release={"outcomes": 7})),
    "build-outcome-triple": build_case(status_with(release={"outcomes": [["a", "built", "x"]]})),
    "build-outcome-single": build_case(status_with(release={"outcomes": [["a"]]})),
    "build-outcome-int": build_case(status_with(release={"outcomes": [5]})),
    "build-outcome-two-chars": build_case(status_with(release={"outcomes": ["xy"]})),
    "build-label-unicode": build_case(status_with(release={"outcomes": [["//ü:😀\u007f", "failed"]], "exit_code": 1})),
    "build-no-modes": build_case({"query": "ok", "targets": ["x"]}),
    "build-no-san": build_case({"query": "ok", "targets": ["x"], "modes": {"release": STATUS_OK["modes"]["release"]}}),
    "build-modes-list": build_case({"query": "ok", "targets": ["x"], "modes": []}),
    "build-status-list": build_case([1, 2]),
    "build-status-string": build_case("ok"),
    "build-status-null": build_case(None),
    "build-status-no-query": build_case({"targets": []}),
    "build-invalid-json": build_case(None, raw=b'{"query": "ok",}'),
    "build-duplicate-key": build_case(None, raw=b'{"query": "ok", "query": "failed"}'),
    "build-nan": build_case(None, raw=b'{"query": NaN}'),
    "build-bad-utf8": build_case(None, raw=b'{"query": "\xff"}'),
    "build-status-missing": {"gate": "build", "files": {}, "inputs": {"status": "missing.json"}},
    "build-status-directory": {"gate": "build", "files": {"dir/x": b""}, "inputs": {"status": "dir"}},
    "build-big-numbers": build_case(status_with(release={"exit_code": 123456789012345678901234567890}, san={"exit_code": -0.0})),
    "manifest-gate-mismatch": manifest_case(b'{"gate":"contract","inputs":{"status":"status.json"},"schema":1}'),
    "manifest-extra-role": manifest_case(b'{"gate":"build","inputs":{"status":"status.json","zz":null,"a":"x"},"schema":1}'),
    "manifest-missing-role": manifest_case(b'{"gate":"build","inputs":{},"schema":1}'),
    "manifest-null-required": manifest_case(b'{"gate":"build","inputs":{"status":null},"schema":1}'),
    "manifest-empty-path": manifest_case(b'{"gate":"build","inputs":{"status":""},"schema":1}'),
    "manifest-number-path": manifest_case(b'{"gate":"build","inputs":{"status":3},"schema":1}'),
    "manifest-schema-2": manifest_case(b'{"gate":"build","inputs":{"status":"status.json"},"schema":2}'),
    "manifest-schema-float": manifest_case(b'{"gate":"build","inputs":{"status":"status.json"},"schema":1.0}'),
    "manifest-schema-true": manifest_case(b'{"gate":"build","inputs":{"status":"status.json"},"schema":true}'),
    "manifest-schema-string": manifest_case(b'{"gate":"build","inputs":{"status":"status.json"},"schema":"1\'x"}'),
    "manifest-list": manifest_case(b'[]'),
    "manifest-extra-key": manifest_case(b'{"gate":"build","inputs":{},"schema":1,"x":0}'),
    "manifest-gate-number": manifest_case(b'{"gate":1,"inputs":{},"schema":1}'),
    "manifest-inputs-list": manifest_case(b'{"gate":"build","inputs":[],"schema":1}'),
    "manifest-invalid-json": manifest_case(b'{"gate":"build",'),
    "manifest-unicode-role": manifest_case('{"gate":"build","inputs":{"status":"status.json","ключ":null},"schema":1}'.encode()),
    "manifest-missing-file": manifest_case(None, inputs_path="nowhere.json"),
    "manifest-absolute-path": manifest_case(b'{"gate":"build","inputs":{"status":"@CASE@/status.json"},"schema":1}'),
    "manifest-root-slash": manifest_case(None, root="@CASE@/"),
    "manifest-relative-no-root": manifest_case(None, root=None),
    "manifest-empty-root": manifest_case(None, root=""),
    "outputs-garbage": manifest_case(None, extra=["--output", "x"]),
    "outputs-empty-name": manifest_case(None, extra=["--output", "=p"]),
    "outputs-duplicate": manifest_case(None, extra=["--output", "a=1", "--output", "a=2"]),
    "outputs-undeclared": manifest_case(None, extra=["--output", "table=@WORK@/t", "--output", "b=@WORK@/u"]),
    "out-directory-missing": manifest_case(None, out="@WORK@/no/such/dir/out.json"),
    "contract-ok": contract_case(),
    "contract-outside-and-protected": contract_case(
        'id = "c"\nallowed = ["core/**"]\nprotected = ["core/*.h", "**/BUCK", "core/**"]\n',
        facts([change("core/a.h"), change("core/BUCK"), change("docs/x.txt"), change("core/sub/x.c")])),
    "contract-modes": contract_case(document=facts([change("core/l", new_mode="120000"), change("core/s", old_mode="160000"),
                                                    change("core/u", new_mode="100664"), change("core/i", old_mode=100644),
                                                    change("core/n", old_mode="000000", new_mode="100755")])),
    "contract-mode-list": contract_case(document=facts([change("core/m", new_mode=["100644"])])),
    "contract-mode-dict-after-symlink": contract_case(document=facts([change("core/m", old_mode="120000", new_mode={})])),
    "contract-bad-paths": contract_case(document=facts([change("core/../x"), change("/abs"), change(""), change("core//x"),
                                                        change("core/./x"), change("a\u0000b")])),
    "contract-raw-bytes": contract_case(document=facts([change("x/\u00e9"), change("x/\u00c3\u00a9.c"), change("x/\u00e2\u0082x"),
                                                        change("x/\u007f\u0001\u00ff\u00f0\u009f\u0098\u0080")])),
    "contract-max-files": contract_case('id = "c"\nallowed = ["**"]\nmax_files = 1\n', facts([change("a"), change("b")])),
    "contract-max-files-zero": contract_case('id = "c"\nallowed = ["**"]\nmax_files = 0\n', facts([])),
    "contract-approval-files": contract_case(document=facts(tree=TREE + [
        {"blob": "e" * 40, "kind": "blob", "mode": "100644", "path": "x/" + "a" * 64 + ".json"},
        {"blob": "e" * 40, "kind": "blob", "mode": "100644", "path": "a" * 64 + ".json.human.sig"},
        {"blob": "e" * 40, "kind": "blob", "mode": "100644", "path": "A" * 64 + ".json"},
        {"blob": "e" * 40, "kind": "blob", "mode": "100644", "path": "a" * 63 + ".json.sig"}])),
    "contract-globs": contract_case('id = "c"\nallowed = ["core/*_test.c", "*/x*y*", "a/**/b", "**/z"]\n',
                                    facts([change("core/a_test.c"), change("q/xay"), change("a/b"), change("a/1/2/b"),
                                           change("z"), change("core/a_test.h"), change("q/xa")])),
    "contract-unknown-keys": contract_case('id = "c"\nallowed = []\nzeta = 1\nalpha = 2\n'),
    "contract-empty-id": contract_case('id = ""\nallowed = []\n'),
    "contract-id-number": contract_case('id = 3\nallowed = []\n'),
    "contract-no-allowed": contract_case('id = "c"\n'),
    "contract-allowed-not-list": contract_case('id = "c"\nallowed = "core/**"\n'),
    "contract-allowed-mixed": contract_case('id = "c"\nallowed = ["a", 1]\n'),
    "contract-bad-glob": contract_case('id = "c"\nallowed = ["core/../x"]\n'),
    "contract-absolute-glob": contract_case('id = "c"\nallowed = ["/x"]\n'),
    "contract-star-glob": contract_case('id = "c"\nallowed = ["core/a**"]\n'),
    "contract-protected-bad": contract_case('id = "c"\nallowed = ["**"]\nprotected = [1]\n'),
    "contract-role-bad": contract_case('id = "c"\nallowed = ["**"]\nrole = "boss"\n'),
    "contract-role-test-author": contract_case('id = "c"\nallowed = ["**"]\nrole = "test-author"\n'),
    "contract-max-files-negative": contract_case('id = "c"\nallowed = ["**"]\nmax_files = -1\n'),
    "contract-max-files-bool": contract_case('id = "c"\nallowed = ["**"]\nmax_files = true\n'),
    "contract-max-files-float": contract_case('id = "c"\nallowed = ["**"]\nmax_files = 1.5\n'),
    "contract-toml-error": contract_case('id = "c"\nallowed = [\n'),
    "contract-toml-bad-utf8": contract_case(b'id = "\xff"\n'),
    "contract-gitfacts-missing": {"gate": "contract", "files": {"TASK.toml": TASK.encode()},
                                  "inputs": {"gitfacts": "nowhere", "task": "TASK.toml"}},
    "contract-gitfacts-version": contract_case(document=facts(version=2)),
    "contract-gitfacts-version-float": contract_case(document=facts(version=1.0)),
    "contract-gitfacts-extra-key": contract_case(document=dict(facts(), extra=1)),
    "contract-change-missing-key": contract_case(document=facts([{"path": "core/a"}])),
    "contract-change-path-number": contract_case(document=facts([change(5)])),
    "contract-change-path-wide": contract_case(document=facts([change("core/ĀāxĂ")])),
    "contract-change-path-astral": contract_case(document=facts([change("core/x😀")])),
    "contract-change-added-bad": contract_case(document=facts([change("core/a", added=[[1, "x", 2]])])),
    "contract-change-added-wide": contract_case(document=facts([change("core/a", added=[[1, "€"]])])),
    "contract-change-added-number": contract_case(document=facts([change("core/a", added=7)])),
    "contract-changed-dict": contract_case(document=facts() | {"changed": {"x": 1}}),
    "contract-changed-null": contract_case(document=facts() | {"changed": None}),
    "contract-change-list": contract_case(document=facts([["core/a"]])),
    "contract-tree-missing-mode": contract_case(document=facts(tree=[{"path": "x"}])),
    "contract-tree-path-number": contract_case(document=facts(tree=[{"blob": "", "kind": "", "mode": "", "path": None}])),
    "contract-gitfacts-list": contract_case(raw=b"[]"),
    "contract-head-values": contract_case(document=facts(head=None, merge_base={"x": [1.0]})),
    "build-big-integer-limit": build_case(None, raw=b'{"query":"ok","x":' + b"1" * 4301 + b"}"),
    "build-duplicate-unprintable-key": build_case(None, raw=b'{"query":"ok","\\u0378\\u1680":1,"\\u0378\\u1680":2}'),
    "build-outcome-unprintable-label": build_case(status_with(release={"outcomes": [["//a:\u0378\u0600\U000e0001", "failed"]], "exit_code": 1})),
    "contract-big-integer-limit": contract_case('id = "c"\nallowed = ["**"]\nmax_files = ' + "1" * 4301 + "\n"),
    "contract-toml-arrays-494": contract_case('id = "c"\nallowed = ["**"]\nx = ' + "[" * 494 + "1" + "]" * 494 + "\n"),
    "contract-toml-arrays-495": contract_case('id = "c"\nallowed = ["**"]\nx = ' + "[" * 495 + "1" + "]" * 495 + "\n"),
    "contract-toml-strings-494": contract_case('id = "c"\nallowed = ["**"]\nx = ' + "[" * 494 + '"s"' + "]" * 494 + "\n"),
    "contract-toml-tables-329": contract_case('id = "c"\nallowed = ["**"]\nx = ' + "{a = " * 329 + "1" + "}" * 329 + "\n"),
    "contract-toml-tables-330": contract_case('id = "c"\nallowed = ["**"]\nx = ' + "{a = " * 330 + "1" + "}" * 330 + "\n"),
    "contract-toml-empty-table-330": contract_case('id = "c"\nallowed = ["**"]\nx = ' + "{a = " * 329 + "{}" + "}" * 329 + "\n"),
    "contract-toml-mixed-198": contract_case('id = "c"\nallowed = ["**"]\nx = ' + "[{a = " * 198 + "1" + "}]" * 198 + "\n"),
    "contract-toml-deep-5000": contract_case('id = "c"\nallowed = ["**"]\nx = ' + "[" * 5000 + "]" * 5000 + "\n"),
    "contract-toml-key-1001-parts": contract_case('id = "c"\nallowed = ["**"]\nx' + ".b" * 1000 + " = 1\n"),
    "out-is-directory": manifest_case(None, out="@CASE@/dir", files={"status.json": json.dumps(STATUS_OK).encode(), "dir/x": b""}),
    "out-trailing-slash": manifest_case(None, out="@WORK@/sub/"),
    "out-relative-missing-directory": manifest_case(None, out="no/such/dir/out.json"),
}
# The deepest array tomllib reads, and the first it refuses, by what is inside: each way to write a value or a key takes its own
# number of Python frames.
TOML_LEAVES = {"comment": (493, "1 #c\n"), "quoted-key": (491, "{'a' = 1}"), "escaped-key": (491, '{"\\t" = 1}'), "escape": (493, '"\\t"'),
               "character": (492, '"\\u00e9"'), "continuation": (492, '"""\\\n a"""'), "multiline-escape": (492, '"""\\t"""')}
for _leaf, (_limit, _text) in TOML_LEAVES.items():
    for _depth in (_limit, _limit + 1):
        CASES["contract-toml-%s-%d" % (_leaf, _depth)] = contract_case('id = "c"\nallowed = ["**"]\nx = ' + "[" * _depth + _text + "]" * _depth + "\n")
CASES.update(differential_facts.CASES)
CASES.update(differential_tests.CASES)
CASES.update(differential_modes.CASES)
CASES.update(differential_applicability.CASES)
CASES.update(differential_buckfiles.CASES)
CASES.update(differential_suppressions.CASES)
CASES.update(differential_structure.CASES)
CASES.update(differential_perf.CASES)
CASES.update(differential_sim.CASES)
CASES.update(differential_oracle.CASES)
CASES.update(differential_decoupling.CASES)
CASES.update(differential_witness.CASES)
CASES.update(differential_mutants.CASES)
CASES.update(differential_fuzz.CASES)


def render(value, case_dir, work):
    return None if value is None else value.replace("@CASE@", case_dir).replace("@WORK@", work)


def manifest_bytes(case):
    if case.get("manifest") is not None:
        return case["manifest"]
    return json.dumps({"gate": case["gate"], "inputs": case["inputs"], "schema": 1}, sort_keys=True).encode()


def unfit_name(name):
    """Buck2 lists no directory that holds a name that is not UTF-8, a build file in one makes it a package of ours, and a
    line break in a name breaks whatever reads a list of files line by line."""
    return any(letter < " " or "\udc80" <= letter <= "\udcff" for letter in name) or os.path.basename(name) in ("TARGETS", "TARGETS.v2")


def raw_files(case):
    """The files this repository cannot hold (`unfit_name`), as {hex of the name: hex of the bytes}: case.json
    carries them and `observe` makes them for the run."""
    return {os.fsencode(name).hex(): data.hex() for name, data in case["files"].items() if unfit_name(name)}


def raw_paths(directory, spec):
    return [(os.path.join(os.fsencode(directory), bytes.fromhex(name)), bytes.fromhex(data))
            for name, data in (spec.get("raw_files") or {}).items()]


def raw_links(case):
    """The links Buck2 cannot take as part of a source directory: one that leads back to itself (it overflows its stack)
    and one to nowhere (file not found). case.json carries them too."""
    links = case.get("links", {})
    made = set(case["files"]) | set(links) | set(case.get("dirs", []))

    def leads_nowhere(name):
        seen = set()
        while name in links and name not in seen:
            seen.add(name)
            name = os.path.normpath(os.path.join(os.path.dirname(name), links[name]))
        held = name == "." or name.startswith(("/", "..")) or any(path == name or path.startswith(name + "/") for path in made)
        return name in seen or not held
    return {name: target for name, target in links.items() if leads_nowhere(name)}


def write_case(directory, case):
    for name in case.get("dirs", []):
        os.makedirs(os.path.join(directory, name), exist_ok=True)
    looping = raw_links(case)
    for name, target in case.get("links", {}).items():
        if name in looping:
            continue
        os.makedirs(os.path.dirname(os.path.join(directory, name)), exist_ok=True)
        os.symlink(target, os.path.join(directory, name))
    raw = raw_files(case)
    for name, data in case["files"].items():
        if os.fsencode(name).hex() in raw:
            continue
        path = os.path.join(directory, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data)
    with open(os.path.join(directory, "manifest.json"), "wb") as handle:
        handle.write(manifest_bytes(case))
    with open(os.path.join(directory, "case.json"), "w", encoding="utf-8") as handle:
        spec = {key: case.get(key) for key in ("gate", "inputs_path", "out", "extra")} | {"root": case.get("root", "@CASE@")}
        made = {"dirs": case.get("dirs"), "raw_files": raw, "raw_links": looping}
        json.dump(spec | {key: value for key, value in made.items() if value}, handle, sort_keys=True)


def command(directory, work):
    with open(os.path.join(directory, "case.json"), encoding="utf-8") as handle:
        spec = json.load(handle)
    for name in spec.get("dirs", []):
        os.makedirs(os.path.join(directory, name), exist_ok=True)
    for path, data in raw_paths(directory, spec):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data)
    for name, target in spec.get("raw_links", {}).items():
        os.makedirs(os.path.dirname(os.path.join(directory, name)), exist_ok=True)
        os.symlink(target, os.path.join(directory, name))
    inputs = os.path.join(directory, spec.get("inputs_path") or "manifest.json")
    if os.path.exists(inputs) and b"@CASE@" in open(inputs, "rb").read():
        rendered = os.path.join(work, "manifest.json")
        with open(inputs, "rb") as source, open(rendered, "wb") as target:
            target.write(source.read().replace(b"@CASE@", directory.encode()))
        inputs = rendered
    argv = ["judge", spec["gate"], "--inputs", inputs,
            "--out", render(spec.get("out") or "@WORK@/out.json", directory, work)]
    if spec["root"] is not None:
        argv += ["--root", render(spec["root"], directory, work)]
    return argv + [render(item, directory, work) for item in spec.get("extra") or []]


def observe(rigor, directory):
    """What one run did, with the case and scratch directories replaced by @CASE@ and @WORK@. A case with files this
    repository cannot hold runs in a copy: a build of the same checkout must never meet them."""
    work = tempfile.mkdtemp(prefix="differential-")
    try:
        with open(os.path.join(directory, "case.json"), encoding="utf-8") as handle:
            spec = json.load(handle)
        if spec.get("raw_files") or spec.get("raw_links"):
            directory = shutil.copytree(directory, os.path.join(work, "case"), symlinks=True)
        out = os.path.join(work, "out.json")
        with open(out, "w", encoding="utf-8") as handle:
            handle.write("stale")
        done = subprocess.run(rigor + command(directory, work), cwd=directory, capture_output=True,
                              env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C"})
        result = open(out, "rb").read().decode("utf-8", "replace") if os.path.exists(out) else None
        stderr = done.stderr.decode("utf-8", "replace")
        internal = [line for line in stderr.splitlines() if line.startswith("rigor: internal error:")]

        def clean(text):
            if text is None:
                return None
            return re.sub(r"\.rigor-[A-Za-z0-9_]+", ".rigor-XXXXXX", text.replace(directory, "@CASE@").replace(work, "@WORK@"))
        return {"exit": done.returncode, "stdout": clean(done.stdout.decode("utf-8", "replace")),
                "internal_error": clean(internal[0]) if internal else None, "result": clean(result)}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def record(gate_dir, cases_dir, prefixes=()):
    """Record every case (CASES_DIR is replaced), or with PREFIXES only the cases whose names start with one."""
    rigor = [sys.executable, "-I", os.path.join(gate_dir, "rigor")]
    if not prefixes:
        shutil.rmtree(cases_dir, ignore_errors=True)
    for name, case in sorted(CASES.items()):
        if prefixes and not name.startswith(tuple(prefixes)):
            continue
        directory = os.path.join(os.path.abspath(cases_dir), name)
        shutil.rmtree(directory, ignore_errors=True)
        os.makedirs(directory)
        write_case(directory, case)
        with open(os.path.join(directory, "expected.json"), "w", encoding="utf-8") as handle:
            json.dump(observe(rigor, directory), handle, sort_keys=True, indent=1)
            handle.write("\n")
    return 0


def shell_word(text):
    """TEXT of a case.json as a word of the case's `run`."""
    if "@CASE@" not in text and "@WORK@" not in text:
        return shlex.quote(text)
    if re.search(r'["$`\\\\]', text):
        raise SystemExit("%r needs quotes of its own" % text)
    return '"%s"' % text.replace("@CASE@", "$CASE").replace("@WORK@", "$WORK")


def empty_directories(directory, spec):
    return [name for name in spec.get("dirs", []) if not any(files for _, _, files in os.walk(os.path.join(directory, name)))]


def unseen_text(case, empty):
    """The file `unseen`: the directories that are empty when `run` has made EMPTY."""
    lines = []
    for name in empty:
        path = os.path.join(case, name)
        if not (os.path.isdir(path) and os.listdir(path)) and not any(other.startswith(name + "/") for other in empty):
            lines.append("d case/%s\n" % name)
    return "".join(sorted(lines))


def run_text(directory, spec):
    """The shell text that does what `command` does."""
    lines = []
    empty = empty_directories(directory, spec)
    if empty:
        lines.append(shlex.join(["mkdir", "-p"] + empty))
    inputs = spec.get("inputs_path") or "manifest.json"
    if os.path.exists(os.path.join(directory, inputs)) and b"@CASE@" in read(os.path.join(directory, inputs)):
        lines.append('sed "s|@CASE@|$CASE|g" %s > "$WORK/manifest.json"' % shlex.quote(inputs))
        inputs = "@WORK@/manifest.json"
    else:
        inputs = "@CASE@/" + inputs
    words = ["judge", spec["gate"], "--inputs", inputs, "--out", spec.get("out") or "@WORK@/out.json"]
    words += (["--root", spec["root"]] if spec["root"] is not None else []) + (spec.get("extra") or [])
    lines.append('"$BIN/rigor" ' + " ".join(shell_word(word) for word in words))
    return "\n".join(lines) + "\n"


def read(path):
    with open(path, "rb") as handle:
        return handle.read()


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data.encode() if isinstance(data, str) else data)


# Cases that expect something else than the Python gate does, and why.
NOTES = {"buckfiles-parse-number-keyword": "Python also prints three `SyntaxWarning` lines on stderr. rigor-c does not, on purpose "
                                           "(README, known divergences of the commands).\n"}


def open_form(directory, tree, name):
    """Write a recorded case as tests/replay takes it: TREE/before/NAME and TREE/after/NAME."""
    spec, expected = (json.loads(read(os.path.join(directory, kind))) for kind in ("case.json", "expected.json"))
    before, after = (os.path.join(tree, side, name) for side in ("before", "after"))
    shutil.copytree(directory, before + "/case", symlinks=True, ignore=lambda at, names: ["case.json", "expected.json"] if at == directory else [])
    for path, data in raw_paths(before + "/case", spec):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data)
    for link, target in spec.get("raw_links", {}).items():
        os.makedirs(os.path.dirname(os.path.join(before, "case", link)), exist_ok=True)
        os.symlink(target, os.path.join(before, "case", link))
    put(before + "/run", run_text(directory, spec))
    put(before + "/work/out.json", "stale")
    if name in NOTES:
        put(before + "/note", NOTES[name])
    shutil.copytree(before, after, symlinks=True)
    put(after + "/exit", "%d\n" % expected["exit"])
    for kind, text in (("stdout", expected["stdout"]), ("stderr", expected["internal_error"])):
        if text:
            put(os.path.join(after, kind), text + ("\n" if kind == "stderr" else ""))
    unseen = unseen_text(before + "/case", empty_directories(directory, spec))
    if unseen:
        put(after + "/unseen", unseen)
    if "$WORK/manifest.json" in run_text(directory, spec):
        put(after + "/work/manifest.json", read(os.path.join(directory, "manifest.json")))
    if expected["result"] is None:
        os.unlink(after + "/work/out.json")
    else:
        put(after + "/work/out.json", expected["result"])


def add_unrecorded(gate_dir, tree, names):
    """A recording has neither the file of an `--output` nor what stderr says after the internal error. The Python gate says them now, and
    everything that was recorded must be what it says again."""
    with tempfile.TemporaryDirectory(prefix="differential-") as programs:
        put(os.path.join(programs, "rigor"), "#!/bin/sh\nexec %s -I -B %s \"$@\"\n" % (sys.executable, os.path.join(os.path.abspath(gate_dir), "rigor")))
        os.chmod(os.path.join(programs, "rigor"), 0o755)
        recorded = os.path.join(programs, "after")
        shutil.copytree(os.path.join(tree, "after"), recorded, symlinks=True)
        done = subprocess.run([os.path.join(HERE, "replay"), "accept", programs, tree] + names, capture_output=True, text=True)
        if done.returncode:
            raise SystemExit(done.stdout + done.stderr)
        for name in names:
            for directory, _, files in os.walk(os.path.join(recorded, name)):
                for path in (os.path.join(directory, file) for file in files):
                    now = os.path.join(tree, "after", os.path.relpath(path, recorded))
                    if os.path.basename(path) != "stderr" and read(path) != read(now) or not read(now).startswith(read(path)):
                        raise SystemExit("%s is not as it was recorded" % now)


def convert(gate_dir, cases_dir, out):
    """Write the case directories of CASES_DIR as OUT/<first word of the name>.cases."""
    groups = {}
    for name in sorted(os.listdir(cases_dir)):
        groups.setdefault(name.split("-")[0], []).append(name)
    os.makedirs(out, exist_ok=True)
    for group, names in sorted(groups.items()):
        with tempfile.TemporaryDirectory(prefix="differential-") as tree:
            for name in names:
                open_form(os.path.join(os.path.abspath(cases_dir), name), tree, name)
            if group in ("appl", "out"):
                add_unrecorded(gate_dir, tree, names)
            subprocess.run([os.path.join(HERE, "replay"), "close", tree, os.path.join(out, group + ".cases")], check=True)
    return 0


def main(argv):
    if argv[:1] == ["record"]:
        return record(argv[1], argv[2], argv[3:])
    if argv[:1] == ["convert"]:
        return convert(*argv[1:])
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
