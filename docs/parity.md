# Parity with the Python gate, and deleting it

Owner decision, 2026-12-02: work on the Python gate has stopped. All effort goes to this port, and the Python is deleted
as soon as the C version reaches parity.

The Python is frozen at c-rigor-gate commit `64b6e93`, about 37,000 lines plus 43,000 lines of unit tests. Nothing
merges to it any more, so every recording and comparison uses that commit. `oracle/GATE_COMMIT` names it since
2026-12-02, when all 23 judges were merged.

## What parity means
All of these hold, on one commit, with the output of each run kept:
1. **Nothing is left over.** Every Python file at the frozen commit is in the ledger below as ported, or as dropped with
   a reason the owner can read.
2. **Same bytes.** Every judge, fact scanner, generator and command gives the same output and exit code as Python on the
   golden cases and the recorded edge cases.
3. **Same verdicts.** The whole canary pack, the tripwires and every selftest that `tools/validate.sh` runs pass with the
   C gate. `canary/compare` finds the pack's results equal to the Python gate's.
4. **No Python needed.** Point 3 is run with no `python3` on the farm workers or the host. A missed call then fails
   loudly. The farm's pinned worker image is shared with other projects and keeps its Python (owner, 2026-12-03). So no
   action may name Python (`selftest/files.sh`), and the gate's actions are also run in that image with every Python
   replaced by a program that fails.
5. **At least as fast.** No grade is slower than under the Python graph engine. The Python measured 4.5 to 4.9 s for a
   warm grade and 405 s for the pack with `--jobs 10` (`docs/grade.md` at `64b6e93`). State: **holds** for warm grades,
   the pack and the grade itself, with one exception, accepted on 2026-12-03 (lead's decision, the owner informed): `gate/rigor --uncached`
   compiles the gate's programs without the cache before the grade, which the Python, having nothing to compile, never
   did (below).

A difference from Python that is accepted on purpose is written down in the README, and no canary may depend on it.

### Speed, measured 2026-12-03
Python is a clean clone of `64b6e93` with `--engine graph`, C the tree that `gate/make_tree.sh` and
`gate/delete_python.sh` build from `6d5d2a7e`. Both ran in turn (Python, C, C, Python, ...), with the same pinned Buck2,
the same farm, and for single grades the same product repository: one build of each canary, graded again and again. A
warm series started after one unrecorded grade on each side, the packs after one whole pack on each side. Wall is from
the start to the end of `gate/rigor`, CPU is that of the command's cgroup with its Buck2 daemons. The machine was
shared: a load of 16 to 30 on 32 cores. Every grade of a series had the same verdict and gate statuses on both sides.

| Grade | Pairs | Python, median (range) | C, median (range) | C minus Python, each pair |
|---|---|---|---|---|
| `control`, warm | 10 | 4.32 s (3.87 to 4.61) | 3.40 s (3.13 to 3.63) | -0.68 to -1.39 s, faster in 10 of 10 |
| `o2-folded-mutant` (mutants, a witness tree of its own), warm | 5 | 7.32 s (7.26 to 7.46) | 5.90 s (5.66 to 6.03) | -1.29 to -1.74 s, faster in 5 of 5 |
| `android-so-denied-symbol`, warm | 5 | 5.11 s (4.84 to 5.15) | 3.78 s (3.59 to 3.81) | -1.09 to -1.56 s, faster in 5 of 5 |
| `witness-green` (the witness is the head), warm | 5 | 5.11 s (4.98 to 5.29) | 3.79 s (3.44 to 3.85) | -1.16 to -1.79 s, faster in 5 of 5 |
| `control --uncached` | 3 | 65.7 s (64.8 to 69.1) | 132.5 s (125.0 to 135.9) | +60 to +67 s, slower in 3 of 3 |
| The pack, `--jobs 2` | 2, and a warm-up each | 814 and 928 s (warm-up 825) | 681 and 687 s (warm-up 691) | -133 and -241 s |

- **Warm.** C runs two `buck2` commands and a `kill` (1.2 s `first`, 1.0 s `later`, a third for a witness tree of its
  own), the Python a query, four builds and a `kill`. The C uses about two thirds of the Python's CPU. The noise within
  a side is 0.1 to 0.3 s, so the difference is larger than the noise in every pair.
- **The pack** ran with 2 jobs on both sides, because this machine allows no more than 3. The Python pack of 928 s lost
  one canary to a farm outage (blob uploads timed out, exit 2), at a load of 30; without it the packs differ by 133 s.
  Peak memory without the page cache was 0.74 to 0.78 GB on both sides. Per canary (medians of two packs) the C was
  faster in 214 of 222 and slower by more than a second in 6: the uncached canary (`weak-test`, 73 and 128 s), and the
  five that ran beside it in the other job while it compiled the programs, by 1.5 to 12 s each.
- **`--uncached` is slower, by an accepted exception.** The wrapper compiles the gate's programs without the cache
  before the grade starts (decision 2 of `docs/driver.md`): 486 C files, 6 archives and 8 links on the farm, 55 to 58 s,
  plus 4 s to verify the toolchain in its own daemon. The farm ran about 9 of these actions a second: each compile took
  0.4 s to run and 0.9 s to set up its inputs on the worker, the toolchain included. The grade itself takes about as
  long as the Python's (`first` 56 to 63 s against 53 to 57 s for the Python's first two builds, with 496 and 491
  actions run). Decision 2 is the check against a forged entry of the action cache for the programs. It is kept, and
  decision 3 with it (an uncached grade always compiles them again): the Python ran no program of its own that
  could come from the cache. In the pack this costs the uncached canary 55 s, and the canaries beside it 1.5 to 12 s
  each.
- **Later, with the same trust:** compile the programs in fewer and larger farm actions, so that the inputs are set up
  on a worker less often than once a file. Not measured yet.
- **The Buck2 client.** A client command that took 11 to 20 s was seen on a day with thousands of idle kernel threads,
  which the client reads in `/proc`. On these days the machine had 1,800 to 3,100 processes, and a command spent 0.1 s
  or less before its first event. With a PID namespace and a `/proc` of its own a warm control took the C 3.29 s
  against 3.21 s without, and the Python 3.82 s against 4.24 s: the Python runs twice as many client commands.

## Deleting it
1. The C sources move into c-rigor-gate, and its Buck2 rules call the C binaries, built from source by the pinned
   toolchain.
2. One PR deletes every Python file of the gate, its unit tests included. The commit before it is tagged. `gate/delete_python.sh` makes
   its commit out of the tree of `gate/make_tree.sh`. "The deletion" below says what goes and what stays.
3. The test harness here was Python too: 82 files with 19,586 lines at 24dd6c20. What replays the cases is now shell, perl's `prove` and C, and
   the recorders went with the Python (below, "The tests here without Python"). The tests of the grade driver are the last (`tests/ledger.md`).
4. Products pin a gate commit, so they keep working and move when they bump the pin.
5. Only after the deletion do the behaviours copied from Python on purpose get fixed: c-rigor-gate #421, #422, #424 and #426.

## The tests here without Python
What was right came from the Python gate at `64b6e93`. It was recorded once, and the programs that recorded it went: they ran that gate, and nobody
records from it again. A new or changed case is written by a person, with a `note` when it expects something else than Python would
(`tests/cases/README.md`). Each program went in the pull request that replaced it, and the recorders, 65 files with 15,585 lines, all in the last one;
the commit before it has them.

| What | Python | What it is now | Replaced in |
|---|---|---|---|
| The style check | `tools/style_check.py` | `tools/style`, `tools/style.awk`, with `rigor-scan` measuring the functions, and `tools/style_test` | #57 |
| The Unicode tables, the floors of entropy, the names of Python | `tools/unicode_*.py`, `tools/py_names.py`, `tools/entropy_floors.py` | the tables stay as data. `tests/unicode_vectors.txt` has the answer for every code point and `tests/unicode_check` finds the same in perl's Unicode 15.0.0; `tests/entropy_vectors.txt` has the values on both sides of each floor | #59 |
| The readers' vectors | `tests/*_vectors.py`, `pyparse_dump.py` | the recorded `tests/*_vectors.txt`, read by `tests/*_test.c`, with their sums in `tests/vectors.sums` | #59 |
| The golden cases | `oracle/run.py`, `oracle/pack_compare.py` | `oracle/run` with `oracle/counts`; `canary/compare` | #59 |
| The judges' edge cases | `tests/differential*.py` | `tests/cases/judge/` (3,607 cases), replayed by `tests/replay` | #59 |
| A failed look of a judge | `tests/judge_looks.py` | `tests/judge_looks` with `tests/trace/sweep.c` | #59 |
| The generators and the mutation tool | `tests/tool_*.py` | `tests/cases/tool/` (2,285 cases), with `tests/cases/stand_in` for the compiler, the linker and the linked tests | #64 |
| The fact scanners | `tests/scan/*.py`, `tests/case_*.py`, `tests/python_bin.py` | `tests/cases/scan/` (1,147 cases), and `tests/scan/probe.c` for single functions | #64 |
| Random inputs against Python | `tool_fuzz*.py`, `scan/fuzz*.py`, `command_fuzz.py`, `command_random*.py` | the inputs that reached an edge or a message no other case reached, recorded; `tests/changed` for inputs nobody recorded | #62, #64 |
| The commands | `tests/command_*.py`, `tests/command/probe.py` | `tests/cases/command/` (2,429 cases), `tests/command/steps`, the stand-ins of `git` and `ssh-keygen` in shell, `tests/command/real_signer` | #62 |
| What only rigor-c refuses | `tests/differences.py` | `tests/cases/command/differences.cases`, with a `note` on each case that Python would pass | this one |

`tools/no_python` runs in CI: no file of Python, no program of another interpreter than the shell and perl, and no call of Python by any name, with the
gate's rules (`gate/delete/files/selftest/files.sh`). Unlike the gate it takes perl, which `tests/replay`, `tests/changed` and `tests/unicode_check` use, and
it reads names of Python in text only where they call it: here every document and many messages name the Python gate.

## Ledger
Lines are code lines at the frozen commit, unit tests excluded. "Own directory" is where the C goes.

| Area | Python | Lines | Own directory | State |
|---|---|---|---|---|
| Judges and the readers they use | `*_judge.py`, `fuzz_gate`, `jsonio`, `facts_*`, `approvals`, `buckfiles`, ... | about 10,500 | `src/` | merged, 23 of 23 gates (#3 to #13, #15 to #17, #21, #31, #32, #38) |
| Fact scanners, run as build actions | `cscan`, `structure_scan`, `facts_modes`, `facts_inert`, `third_party/tp_facts` | about 4,100 | `scan/` | merged (#24 to #28) |
| Generators and mutation, run as build actions | `bin2c`, `enum2c`, `po2c`, `sim_merge`, `mutate/gen`, `mutate/tool` | about 2,400 | `generate/`, `mutate/` | merged (#18 to #20, #23) |
| Verdict and signing commands | `verdict`, `verdict_inputs`, `baselines`, `approve`, `ratchet`, `ledger`, `verify`, `gitfacts`, ... | about 3,500 | `command/` | merged (#29, #30, #33, #34, #36, #40, #42): `approve`, `countersign`, `approvals resolve`, `baseline`, `ratchet`, `verdict`, `verify`, `gitfacts`, the standalone checks `facts`, `buckfiles`, `structure`, `suppressions`, `policy-check`, `guards`, `fuzz`, `mutants`, `sim`, `oracle`, and the snapshots of the grade's inputs and bundles. What is dropped is listed below |
| Grade driver, graph engine only | `grade*`, `graph_*`, `cells`, `product_layout`, `profiles`, `toolchain_verify`, ... | about 6,000 | `driver/`, `grade/`, `gate/` | merged (#45 to #48, #50): the judges run through one BXL script, on a gate tree whose rules call the C tools |
| Agent trajectory check | `trajectory*`, with their fixtures and `trajectory_real.sh` | 6,181 | none | dropped (owner, 2026-12-02): it audits how an agent behaved, by hand, and no grade, canary or farm job runs it |
| Android, toolchain and third-party helpers | `rules/*.py`, `toolchains/*.py`, `third_party/extract.py`, `third_party/tls_peer/*.py`, `wasm_exports` | about 1,700 | `package/` | merged (#37): shell, Starlark and the pinned tools. `package/install` puts them into an unchanged tree of `64b6e93`, before the patches of `gate/` |
| Canary runner, witness and perf tools | `canaries/*.py`, `gate/tools/*.py`, `tools/sim`, `tools/lanes` | about 2,500 | `canary/` | merged (#39): `prove`, `jq` and shell. `canary/ledger.md` has each feature and what is left |
| The edit scripts of the canaries | here-documents in 29 `canaries/*/edit.sh` | about 300 | `gate/patches/3-canaries.patch`, `gate/files/canaries/` | merged (#54): `git apply` behind a check that the text is there once, and coreutils |
| The selftests | `selftest/*.sh`, `tools/validate.sh` | about 1,800 | `gate/patches/4-selftests.patch`, `5-selftests-driver.patch`, `gate/files/selftest/` | merged (#55, the driver group in #56): `jq` and shell. `gate.sh`, `rigor_py.sh`, `grade_engine.sh` and `trajectory_real.sh` go with the Python. What they said of the files of the gate, and not of the Python, is in `selftest/files.sh` |
| Development helpers | `tools/pydeps.py`, `tools/agents`, `tools/backlog_fold.py`, `tools/affected*.py`, `tools/job`, ... | about 1,500 | none | dropped. `pydeps`, `judge_cases` and `engine_compare` serve the Python only. `pack_compare` is `canary/compare`. The selection of selftests and canaries goes, because the whole run is mostly cache hits. `agents/queue`, `job`, `backlog_fold` and `lanes/buck2_stats` are no longer used |

Commands of the frozen gate that are not ported, because neither the graph engine, the canaries, the selftests nor a
documented step for people uses them:

| Command | Evidence at `64b6e93` |
|---|---|
| `contract` | Only unit tests run it. The grade judges with `judge contract`, the same check, ported. |
| `tests` | Only unit tests run it. The grade judges with `judge tests-*` and `judge witness-tests`. |
| `ledger append`, `ledger verify`, `ledger claims`; `--ledger` and `--signer-roles` of the commands that read approvals | `docs/trust.md`: "No existing gate calls them: nothing changes in any grade". `docs/gate.md`: "no gate passes it yet". The repository has no ledger, and the shipped `gate/signer_roles.toml` gives its one signer every kind, which is the rule without the file. Only unit tests run them. |

The graph engine is the only engine ported. The in-process engine exists to check the graph engine against, and goes
with the Python.

Order: the judges, the scanners and the generators do not depend on each other and run in parallel. The verdict and
signing commands come next, then the driver, which calls all of them, then the canary runner. The trajectory check is
not ported.

## The deletion
`gate/delete_python.sh TREE OUT` makes one commit on top of the tree of `gate/make_tree.sh`. What goes follows from rules, and the script refuses a result that has a Python file, a call of Python, or a text that
names something that went. `gate/test_delete` tests it.

**It goes:** every `*.py` and every program of a Python interpreter; every script, rule and workflow that calls `python3`; a directory that has only Python, its `BUCK` file and its data, with all of it; a `NAME.toml` beside its
`NAME.py`; and the five files of `gate/delete/more`, each with its reason.

**It stays, although it looks like Python:**

| What | Why |
|---|---|
| `selftest/mutate/attributes.c` and `.ast.json`, the only fixture of the unit tests that stays, at a new place | the input of `selftest/mutate.sh` |
| names like `cscan.py` in messages and in generated files of `native/`, and C helpers with `python` in their names | recorded outputs compare the messages byte for byte. They can change when the outputs no longer have to be those of the Python |
| the target `python_bootstrap` of `toolchains/BUCK`, with `false` as its interpreter | the C++ rules of Buck2's prelude depend on that name. No action runs it |
| the first line of `products/business-apps/decoupling-baseline.toml` | the file belongs to the product and changes with its list |
| `plan/`, `docs/design/`, `docs/problem-classes/` | records |

**New:** `selftest/files.sh`, a selftest without Buck2 and the farm, which also runs on GitHub for every push (`.github/workflows/files.yml`). It fails when Python comes back, when a text names a file that is not there,
and when one of the pairs differs that the unit tests compared (a rule and the C, a policy and a header, the gates and the tripwires).

## Where the tests go
After the deletion the C is developed in c-rigor-gate, so its tests, recordings and CI have to be there. This is a proposal.

| Here | In c-rigor-gate | |
|---|---|---|
| `src/`, `scan/`, `command/`, `grade/`, `mutate/`, `generate/`, `rules/c.bzl` | `native/` | there already |
| `canary/{pack,one,historical,compare,*.jq}` | `selftest/canary/` | there already |
| `tests/*_test.c`, `tests/command/`, `tests/trace/`, what becomes of `tests/grade*` | `native/tests/` | with `tests/TARGETS` as `BUCK`, by the same replacement of labels as for the sources |
| the recorded cases and the golden cases of `oracle/judges`, as one stream for each group (`tests/ledger.md`) | `native/tests/cases/` | |
| `canary/test`, `canary/test_rigor`, `gate/test`, `gate/tool_test` | `selftest/canary/test*`, `selftest/rigor_test`, `selftest/tool_test` | without `canary/twice`, `canary/accepted` and what else compares two gates |
| `driver/faults`, `driver/broken_tools` | `selftest/driver/` | by hand, with the farm |
| `tools/cc_build.sh`, `tools/test.sh`, `tools/style*` | `native/tools/` | |
| `.github/workflows/ci.yml` | `.github/workflows/native.yml` | c-rigor-gate is public, so GitHub runs it. `ci/` stays here |
| `docs/driver.md` | `docs/driver.md` | without the comparison with the Python |
| `gate/`, `package/`, `driver/rules`, `docs/parity.md`, `oracle/refresh.sh`, the recorders, `canary/twice` | nowhere | their work is done when both commits are merged. This repository stays as the record |

**The size.** The recordings are 44 MB in 51,000 files here (50,293 of them are `tests/cases`). Two things cost something, and they are not the same:
- *The repository.* All of it together is 5.5 MB compressed. That is paid once, and again for the parts that change, so a stream should have its cases in a fixed order and no compression of its own: then git stores only what changes.
- *Every grade.* A grading tree gets every file of the gate's commit, and Buck2's file watcher hashes them. After the deletion that is 8.8 MB in 3,100 files (before it: 5,100 files). The recordings as they are would make it
  54,000 files for each canary. As about ten streams they are 25 MB in ten files, which is still three times the rest.

So: streams, and the driver leaves `native/tests/` out of the grading tree. No target that a grade builds depends on it, and `gate_sha` binds the commit anyway. The same holds for `canaries/`, `tripwires/`, `selftest/`, `plan/`, `docs/` and
`products/`: without them a tree has 1,100 files instead of 3,100. That is a change of `grade/assemble.c` and of one line in `docs/grade.md`, with a canary pack before and after it, and it should come before the recordings.

Git LFS, a second repository or an archive that Buck2 fetches by its hash would keep the recordings out of the clone. Each makes a review of a changed expectation harder, for 5.5 MB. I would not do it.

**What I need from the tests that replace the Python ones** (`tests/ledger.md`):
1. Programs that find their files by their own place, and not by the root of the repository: `tests/` becomes `native/tests/`, and the sources are in `native/src` and so on.
2. In `TARGETS` only labels of the six source directories and of `tests`, and `load("//rules:c.bzl", ...)`. Then `make_tree.sh` can write the `BUCK` file as it does for the others.
3. Only `bash`, `git`, `jq`, `prove` and the GNU tools, so that `selftest/files.sh` passes. Recorded messages that say "Python" need one line in `selftest/files.txt`, for `native/tests/cases/`.
4. One command that runs all of it on a machine without the farm, and one target for the farm that no product target depends on.
5. The streams and the replay before the deletion lands, or right after it. In between the C in c-rigor-gate has the canary pack and the selftests, but not the recorded edge cases, and nobody should change a judge there.
