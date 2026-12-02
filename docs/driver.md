# The grade driver

`rigor grade` without Python. It replaces the graph engine of c-rigor-gate at `64b6e93`. The in-process engine is not ported (docs/parity.md).
Line counts are `wc -l` at that commit, under `gate/rigor_lib/` unless a path is given.

## Shape
One C host program runs git and at most three Buck2 commands. The commands are entries of one BXL script, `rules/grade.bxl`:

```
C: arguments, sealed environment, snapshots, clone, git facts, approvals, head tree, toolchain check, gate-perf
   buck2 bxl grade.bxl:first     query, all evidence up to the sanitizer modes, 16 judges
C: read judgements, apply baselines, decide what runs, write gate-mutants and gate-oracle
   buck2 bxl grade.bxl:later     fuzz, sim, oracle, perf, mutants: evidence and judges; the witness gates when nothing is built for them
C: only for a grade that builds the witness: stop the head's daemon, assemble the witness tree
   buck2 bxl grade.bxl:witness   its evidence and judges, in its own daemon
C: baselines, results, verdict, stop the daemons, check the trees, sign
```

The script plans, builds with failures as values, and declares each judge as an action that runs `rigor judge`. The Python does this with a
query, up to three builds of the head tree, build reports, and packages it writes for the structure facts and the judges.
Generated packages remain where a package is the interface: `gate-perf`, `gate-mutants` and `gate-oracle`.

## Stages

| Stage | Python | Done by | State |
|---|---|---|---|
| Arguments, gate order, `--only`, tier | `grade` 247, `grade_pipeline` 85, `grade_tier` 24 | new C | to write |
| Work directory, sealed environment, daemons, written-file check | `grade_context` 351 | new C | to write |
| Snapshots of inputs and bundles | `verdict_inputs` 544 | C commands | in #33, #40, #42 |
| Clone, tree listing, blobs | `grade_tree` 244, `gitrun` 143 | git, called by C | `git_run`, `git_objects` exist; clone to write |
| Git facts | `gitfacts` 215 | C command | in #34 |
| Approvals | `approvals_resolve` 64 | C command | in #29 |
| Assembly of the tree, `.buckconfig`, manifest | `grade_steps` 197, `cells` 69, `grade_tree` | new C | to write |
| Product layout (which file is copied) | `product_layout` 221 | C of the judges | exists |
| Toolchain check (`--uncached` only) | `toolchain_verify` 106, `grade_toolchain` 64 | Buck2 targets, called by C | to write |
| Query, plan | `graph_layout` 166, `graph_plan` 499, `grade_structure` 377, `grade_sanmodes` 166, `grade_checks` 236, `grade_applicability` 45, `grade_decoupling` 73 | BXL | prototype works |
| Build of evidence | `grade_build` 246, `graph_evidence` 230 | BXL | prototype works |
| Judge actions | `graph_judges` 265, `grade_judge` 66, `rules/grade_graph.bzl` 124 | BXL and `rigor judge` | prototype works |
| Gates after `tests-stub` | `graph_later` 483, `grade_fuzz` 157, `grade_sim` 200, `perf_gate` 88, `grade_mutants` 402, `grade_oracle` 162 | BXL | prototype works; the texts of `gate-mutants` and `gate-oracle` are C to write |
| Generated packages | `grade_packages` 101, `perf_package` 35 | new C | to write |
| Witness: scope, overlay, reuse of the head's results | `grade_witness` 231 | `witness_scope` (C) decides, new C assembles, BXL builds | evidence and judges work |
| Order of stages, gate conditions | `graph_engine` 291 | new C | to write |
| Action counts, failure kinds | `graph_events` 67 | new C over the event log | to write |
| Baselines | `baselines` | C command | in #30 |
| Verdict and its inputs | `verdict` 165, `verdict_inputs` | C command | in #33 |
| `rigor lane-mutants` | `lane_mutants` 159 | new C over the same parts | to write, last |

BXL replaces 3,985 lines. 2,271 lines remain to be ported: the rows "to write", `grade_witness` and `graph_events`. Part of `grade_mutants` and
`grade_oracle` is counted as replaced although their package texts need C.

**Dropped, with no counterpart:** the in-process steps of the `grade_*` files, because there is one engine; the evidence packages and build report
readers (`graph_plan`, `graph_evidence`), because the script has the artifacts; `tools/engine_compare.py` and `selftest/grade_engine.sh`, because they
compare the two engines.

**Resume and reuse.** A grade never resumes: the work directory is cleared first, as today. Reuse is Buck2's: the action cache for evidence and
judgements, the daemon within one grade. `witness-tests` takes the head's results only when the witness tree equals the head, file by file.

## Between the driver and the script
- **In:** files under `<tree>/grade/inputs`: the judge binary, the gate-owned product files, tars of the git facts and bundles, and `plan.bzl` with
  a JSON document (gates, tier, the names of all these files, generated packages, witness scope, and `id`, the sha256 of the rest). The script
  has no other parameters, except the two `rigor.sim_*` settings that exist today.
- **Out:** one JSON document: the plan's `id`, per gate the output directory of its judge and the driver's metadata, the packages that do not load,
  the modes that built clean, and the mutants layout.
- **File watcher:** `fs_hash_crawler`. Buck2's default, `notify`, missed a file in a directory made between two commands (seen with `gate-mutants`).
- **Odd names:** the crawler refuses a path with a backslash. Such a product file stays in the manifest and in the tar the judges read,
  but not in the directory Buck2 reads. The C assembly must do the same (canary `odd-file-names`).

## Exit codes and farm failures
0 is PASS, 1 is FAIL, 2 is an internal error, as today. The driver reads a command's answer only when all of these hold:
1. The command ended with exit 0. Otherwise the grade is exit 2. A product that does not load or build is data in the answer, not a failed command.
2. The answer has the `id` of the plan just written.
3. The event log is whole and in the format of the pinned Buck2, it has no unknown event that could hide a failure, and no action failed for a reason other than its program. A failed action's last command has the status `Failure` (an exit
   code) or `Timeout` when the program failed, and `Error` when the farm did.

Point 3 is needed. A farm outage of 4 s during a cached grade can end with **exit 0** and failed evidence: in one run 7 judges instead of 16. The script cannot
see it, because BXL gives both kinds as the same error text. Without the log a good product would fail.

**Retry.** The graph engine retries nothing. The in-process engine repeats fuzz, sim and mutants chunks once after a transport failure. So `first` is not
repeated, and `later` and `witness` are repeated once when the farm failed (point 3, or Buck2's own exit code 2). Then the grade is exit 2. Buck2's own retries absorbed some outages
of 2 to 5 s. The same command run again in the same daemon gave the whole answer each time.

**A limit that stays:** a worker that kills a program (out of memory) reports an exit code, so it counts as the product's failure. It does today.

## What could end as PASS, and what stops it
"Tested" is `driver/faults.py` in the pull request of the BXL stage. Every row marked "to test" or "to write" gets its fault test in the pull request that
writes the code, not at the end.

| # | Missing, stale or forged | Stopped by | State |
|---|---|---|---|
| 1 | A judge did not run | a gate of the order without a result is NOT_RUN, and the verdict is FAIL | to test |
| 2 | A judge crashed, ran out of memory, or wrote no result | its action fails, the command fails: exit 2 | tested |
| 3 | A judge's exit code and result disagree, or it names another gate | the driver compares both: exit 2 | to test |
| 4 | A build cut short | the command exits non-zero and its answer is not read | tested (daemon killed) |
| 5 | A farm outage | the event log: exit 2 | tested |
| 6 | An event log that is missing, cut, of another Buck2, or with an unknown event that could hide a failure | the reader refuses it: exit 2 | to test |
| 7 | An input left out | the plan names every input and the script fails when the directory holds other files. A judge that needs a missing one reports an internal error, and the driver ends with exit 2 | tested |
| 8 | An optional file the judge finds by itself, not declared: `ram-budget.toml`, the third-party lists | the driver declares them. The judge keeps the Python's behaviour, so this is the weak point: a file nobody declares is silently absent. CI traces every golden case and refuses an open outside the manifest's roles, so a new file of this kind fails a test | declared; trace to write |
| 9 | A stale plan or stale tree | plan `id`, crawler, work directory cleared first | plan tested |
| 10 | A product package that does not load | it is in `broken`, and `build` fails with `query-failed` | in the canaries |
| 11 | A generated package that is broken, empty, or for other modules | it does not load: exit 2. The `mutants` judge plans again and refuses a difference | tested |
| 12 | An unknown gate in the plan | the script fails | tested |
| 13 | A product target named like a generated one (`x_structure`) | the names are reserved in `buckfiles`, and a duplicate does not load | to write |
| 14 | A product file changed after assembly | hash, inode and ctime are compared at the end: exit 2 | to write |
| 15 | A verdict or result of an earlier run | removed before anything starts | to write |
| 16 | A baseline or approval that is not signed | the C commands verify signatures over the snapshot the judges read | in #29, #30 |
| 17 | A PASS with an input not bound | the verdict command refuses: exit 2 | in #33 |
| 18 | A dirty gate, or a daemon left running | never signed; exit 2 | to write |
| 19 | A forged entry in the action cache | nothing in a cached grade, as today. `--uncached` runs every action and verifies the toolchain trees by manifest, and refuses a verification that came from the cache | to write |
| 20 | A judge or host binary that is not the gate's | built from the gate commit and copied by the driver. An earlier build is used only under the rules of decision 3 below | to write |
| 21 | The evidence of one target under the file name of another (products with 1,000 targets and more) | every number has its own name | tested |
| 22 | A tool of the rules crashes, writes nothing, writes empty files, or is missing | its action fails, and a gate says so. A missing output counts as a farm failure (point 3 above), and a judge does not read an empty file: exit 2 | tested |

## Differences from the Python graph engine
The comparison is `canary/twice` (#39): the pack with two gates. It lists these and hides nothing else:
- `buckconfig_sha256`: the `file_watcher` and `tools` lines. `toolchain_buck_sha256`, the gate commit and the gate manifest: the gate's own files.
- `seconds`, `executed_actions` and `cached_actions`: the stages are cut differently. They are metadata, outside `core`.
- `stderr_tail`. Paths inside the text of an internal error can differ too. No canary shows one so far.
- An outage that gave `build-failed` gives exit 2.

## Rules and the gate tree
Nothing is pushed to c-rigor-gate before parity. `gate/make_tree.sh CHECKOUT OUT` builds the gate from `64b6e93`: `package/install`, the patches of `gate/patches`, the
files of `gate/files` and `driver/rules`, and the C sources below `native/`. It reads commits only, of both repositories, so a commit of this one gives one commit of the
gate. It stops when a patch does not apply at its own lines or a file would be written over, and then there is no tree. `gate/test_tree` tests that. The output is the
later pull request.

The rules `facts`, `structure`, `third_party`, `catalog`, `embed`, `enum`, `sim` and `mutate` call the C tools. Two rules still name `python3`: `rules/grade_graph.bzl`, the
judges of the Python graph engine, which `grade.bxl` does not use, and `rules/rigor_py.bzl`, the Python judges themselves. Both go with the Python.
The host binary is the same source, built once per gate commit. `gate/rigor` becomes a shell wrapper that builds it with the pinned Buck2 and starts it.

The proof that no Python is left is a run with a `python3` that logs its caller and fails, on the host and in the actions. Event logs do not show the
command lines of farm actions, so reading them proves nothing. For the rules I did it in the pinned worker image, with every action local and no cache: the recorded
judgements came out, and no action called `python3`.

## Order of the pull requests
1. All 23 judges through BXL, with a Python stand-in for the driver that takes its decisions from a recorded grade. The stand-in goes with the Python.
2. `make_tree.sh`, and the rules that call the C tools.
3. The C driver up to a graded control: work directory, clone, assembly, `first`, `later`, verdict.
4. Witness tree, baselines, `--uncached`, outages and the retry.
5. The pack, the tripwires, and timings against 4.5 to 4.9 s warm.

## Decisions on the open points
1. **The C tools are input files of a grading tree, and targets everywhere else.** The limit was 0.3 s. On the control (cold daemon, all in the farm's cache, medians
   of 6 interleaved runs, `first` plus `later`) the Python tools took 1.99 s, the C tools as targets 2.55 s, and as files 2.11 s. The driver writes them to `grade/tools`, and
   the generated `.buckconfig` names that package (`[rigor] tools`). `gate//native:programs` is the one target that has them all, with `rigor` itself.
2. **`--uncached` compiles the tools too:** the driver builds `gate//native:programs` again, without the cache.
3. **The wrapper may start a binary it built earlier** only for a cached grade, when the gate checkout is clean, the file is outside every product and work tree,
   and its sha256 equals the one recorded when it was built. An `--uncached` grade always builds it again. A dirty gate never signs, as today.
