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
| Arguments, gate order, `--only`, tier | `grade` 247, `grade_pipeline` 85, `grade_tier` 24 | new C | `grade_command`, `selection`, `turns` |
| Work directory, sealed environment, daemons, written-file check | `grade_context` 351 | new C | `work_directory`, `tree_daemon`, `untouched` |
| Snapshots of inputs and bundles | `verdict_inputs` 544 | C commands | in #33, #40, #42 |
| Clone, tree listing, blobs | `grade_tree` 244, `gitrun` 143 | git, called by C | `clone_gate`, `git_run`, `git_objects` |
| Git facts | `gitfacts` 215 | C command | in #34 |
| Approvals | `approvals_resolve` 64 | C command | in #29 |
| Assembly of the tree, `.buckconfig`, manifest | `grade_steps` 197, `cells` 69, `grade_tree` | new C | `assemble`, `tree_files`, `tree_config`, `archive` |
| Product layout (which file is copied) | `product_layout` 221 | C of the judges | exists |
| Toolchain check (`--uncached` only) | `toolchain_verify` 106, `grade_toolchain` 64 | Buck2 targets, called by C | `toolchain` |
| Query, plan | `graph_layout` 166, `graph_plan` 499, `grade_structure` 377, `grade_sanmodes` 166, `grade_checks` 236, `grade_applicability` 45, `grade_decoupling` 73 | BXL | works |
| Build of evidence | `grade_build` 246, `graph_evidence` 230 | BXL | works |
| Judge actions | `graph_judges` 265, `grade_judge` 66, `rules/grade_graph.bzl` 124 | BXL and `rigor judge` | works |
| Gates after `tests-stub` | `graph_later` 483, `grade_fuzz` 157, `grade_sim` 200, `perf_gate` 88, `grade_mutants` 402, `grade_oracle` 162 | BXL | works; the C plans and writes the packages (`planner`, `later`) |
| Generated packages | `grade_packages` 101, `perf_package` 35 | new C | `packages` |
| Witness: scope, overlay, reuse of the head's results | `grade_witness` 231 | `witness_scope` (C) decides, new C assembles, BXL builds | `witness_files`, `witness_choice`, `later` |
| Order of stages, gate conditions | `graph_engine` 291 | new C | `grade_run`, `turns` |
| Action counts, failure kinds | `graph_events` 67 | new C over the event log | `event_log` |
| Baselines | `baselines` | C command | in #30 |
| Verdict and its inputs | `verdict` 165, `verdict_inputs` | C command | in #33 |
| `rigor lane-mutants` | `lane_mutants` 159 | new C over the same parts | `lane*`, `rules/grade_lane.bzl` |

BXL replaces 3,985 lines. 2,271 lines remain to be ported: the rows "to write", `grade_witness` and `graph_events`. Part of `grade_mutants` and
`grade_oracle` is counted as replaced although their package texts need C.

**Dropped, with no counterpart:** the in-process steps of the `grade_*` files, because there is one engine; the evidence packages and build report
readers (`graph_plan`, `graph_evidence`), because the script has the artifacts; `tools/engine_compare.py` and `selftest/grade_engine.sh`, because they
compare the two engines.

**Resume and reuse.** A grade never resumes: the work directory is cleared first, as today. Reuse is Buck2's: the action cache for evidence and
judgements, the daemon within one grade. `witness-tests` takes the head's results only when the witness tree equals the head, file by file.

**`rigor lane-mutants`** has two commands of its own in `grade.bxl`, `lane_layout` and `lane_mutants`. They run no judge, and the driver judges the
reports itself, so nothing in a grade's script can narrow the mutants to chosen modules. It prints what the Python printed, except: a lane whose modules all failed to build
ends with exit 1 and the compiler's errors, where the Python ended with exit 2 and `no mutation reports`, a module that is asked for twice is refused,
one that did not build is followed by the reason, and a work directory that holds the checkout, the product file, the approvals or the signers, or is inside the checkout, is
refused. The Python clears `src`, `tree`, `home` and others in it, whatever they are. A lane writes no verdict and no result file, and a grade in the same work directory clears
what it left.

## Between the driver and the script
- **In:** files under `<tree>/grade/inputs`: the judge binary, the gate-owned product files, tars of the git facts and bundles, and `plan.bzl` with
  a JSON document (gates, tier, the names of all these files, generated packages, witness scope, and `id`, the sha256 of the rest). The script
  has no other parameters, except the two `rigor.sim_*` settings that exist today.
- **Out:** one JSON document: the plan's `id`, per gate the output directory of its judge and the driver's metadata, the packages that do not load,
  the modes that built clean, and the mutants layout.
- **File watcher:** `fs_hash_crawler`. Buck2's default, `notify`, missed a file in a directory made between two commands (seen with `gate-mutants`).
- **Odd names:** the crawler refuses a path with a backslash. See the next section.

## Product files that Buck2 does not see
Code that is not in the tree is code that no gate grades. Every way a file of the commit can stay out of it, and why nothing hides there:

| File | What happens |
|---|---|
| In a directory with a backslash in its name | exit 2, as under Python, also in a witness. The directory could hold a whole package |
| With a backslash in its own name | it is in the manifest and in the tar the judges read, but Buck2 does not get it. No target can use it: the package that names it does not load, and `buckfiles` refuses a `glob`. A build file `BUCK.x\y` is `forbidden-file` |
| Not in `layout.include` | `ungraded-path` |
| Taken out by the product, or always | `excluded-code`, `ignored-code` |
| Not UTF-8, or an unsafe path | `bad-path` |
| A symlink or a submodule | `unsupported-entry` or `ungraded-path` |

Twenty-seven other odd directory names (a dot, a space, a line break, `...`, 250 letters, `cache`) with a BUCK file that does not parse all end with `query-failed`,
so Buck2 reads them. `TARGETS`, `PACKAGE`, `BUCK.v2` and `buck` are `forbidden-file`.

## The caller's repository
The driver reads the product's repository once, with `git clone --no-local --no-hardlinks` and without alternates. Git hashes every object again on this way, so
an object that is not what its name says ends the grade with exit 2. All that follows reads the clone.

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
The tests are `driver/faults` and `driver/broken_tools` (against the farm), and `tests/grade_faults` and `tests/grade_runs` (in CI, with a stand-in for Buck2 that plays the fault, `tests/grade/buck2`). A row
names its cases: "farm: " those of `driver/faults` and `driver/broken_tools`, "faults: " and "runs: " those of the other two. Every row marked "to test" or "to write" gets its fault test in the
pull request that writes the code, not at the end.

| # | Missing, stale or forged | Stopped by | State |
|---|---|---|---|
| 1 | A judge did not run | a gate of the order without a result is NOT_RUN, and the verdict is FAIL; a gate that may not be absent stops the grade | faults: "a judge that may be absent did not run", "a judge of the first command did not run", "a judge of the second command did not run", "the witness judge did not run"; farm: "judge exits 1 and says nothing" |
| 2 | A judge crashed, ran out of memory, or wrote no result | its action fails, the command fails: exit 2 | farm: "judge exits 3", "judge is killed", "judge says PASS, no result", "judge is out of memory"; faults: "a judge stopped", "a judgement without files", "a judgement without an exit code" |
| 3 | A judge's exit code and result disagree, or it names another gate | the driver compares both, the gate and the findings: exit 2 | faults: "the exit code says FAIL, the result PASS", "an unknown exit code", "a result of another gate", "a status that is not that of the findings", "a PASS with an error among its findings" |
| 4 | A build cut short | the command exits non-zero and its answer is not read | farm: the daemon is killed; faults: "the first command fails", "the second command fails", and each "after its answer" |
| 5 | A farm outage | the event log: exit 2 | farm: the farm is away; faults: "the farm fails", "an action failed and ran no command", "an output that cannot be fetched" |
| 6 | An event log that is missing, cut, of another Buck2, or with an unknown event that could hide a failure | the reader refuses it: exit 2 | faults: every case with a log, a span or an event |
| 7 | An input left out | the plan names every input and the script fails when the directory holds other files. A judge that needs a missing one reports an internal error, and the driver ends with exit 2 | farm: "an input is not there", "an input nobody planned", and the inputs that are missing, cut or nonsense |
| 8 | An optional file the judge finds by itself, not declared: `ram-budget.toml`, the third-party lists | the driver declares them. The judge keeps the Python's behaviour, so this is the weak point: a file nobody declares is silently absent. CI traces every golden case and refuses an open outside the manifest's roles, so a new file of this kind fails a test | `oracle/trace`, in CI |
| 9 | A stale plan or stale tree | plan `id`, crawler, work directory cleared first | farm: "stale plan"; faults: "an answer to another plan", "earlier work"; runs: "links in the work directory" |
| 10 | A product package that does not load | it is in `broken`, and `build` fails with `query-failed` | canaries; farm: "package does not load", "select in a package"; faults: "a package does not load, and everything else passes", "a target does not load" |
| 11 | A generated package that is broken, empty, or for other modules | it does not load: exit 2. The `mutants` judge plans again and refuses a difference | farm: "mutants package empty", "mutants package does not load" |
| 12 | An unknown gate in the plan | the script fails | farm: "unknown gate"; faults: "unknown gate" |
| 13 | A product target named like a generated one (`x_structure`) | `buckfiles` reserves the name, which the Python does not. The package does not load either: `build` fails with `query-failed` | `tests/cases/command/differences.cases`; farm: "a target named core_structure" |
| 14 | A product file changed after assembly | hash, inode and ctime are compared at the end, before the verdict is written: exit 2 and no verdict | faults: "a product file changed", "a product file written again with its bytes", "a product file written again in its place, with its bytes", "a file added to the product", "a directory added to the product", "a directory of the product is a link now", "a product file removed", "not signed" |
| 15 | A verdict or result of an earlier run | removed before anything starts | faults: "earlier verdict", "earlier verdict without a grade", "earlier work" |
| 16 | A baseline or approval that is not signed | the C commands verify signatures over the snapshot the judges read | in #29, #30 |
| 17 | A PASS with an input not bound | the verdict command refuses: exit 2 | #33; faults: "worker images" |
| 18 | A dirty gate, or a daemon left running | a dirty gate never signs. The driver compares its copies of the gate's order and signers with the blobs of the commit, so a change that `git status` does not show (`assume-unchanged`, `skip-worktree`, a filter, another git in the PATH) is exit 2. A gate that got another commit after the wrapper looked is exit 2 too. With a daemon left there is exit 2 and no verdict | faults: "dirty gate", "a process that stays", "a process that stays below the tree", and those of hidden changes and of a gate that moved |
| 19 | A forged entry in the action cache | nothing in a cached grade, as today. `--uncached` runs every action and verifies the toolchain trees by manifest in each daemon that builds. A verification or any other action that came from the cache is refused, and so is a verification that did not run. The wrapper does the same for the programs | faults: "a toolchain tree that differs", "a verification from the cache", "a verification that did not run", "actions from the cache", and those of the witness's daemon; `gate/test` |
| 20 | A judge or host binary that is not the gate's | built from the gate commit and copied by the driver. An earlier build is used only under the rules of decision 3 below | `gate/test`; faults: "other programs", "tools of the gate" |
| 21 | The evidence of one target under the file name of another (products with 1,000 targets and more) | every number has its own name | farm: "numbers of 1,200 targets" |
| 22 | A file beside `product.toml` that is there but cannot be copied: a link, a directory, no permission, one failed read. Its gate would judge as if the product had no such file | the names that the driver knows are looked up again after the copy, and one that is there but not copied ends the grade with exit 2 | runs: "beside product.toml, link", "beside product.toml, directory", "beside product.toml, unreadable", "beside product.toml, every file" |
| 23 | The planner in the driver cannot read what the judge reads (a policy, a decoupling map, an oracle, a layout), so it plans without a salt, a soak, a generated package or the modules set apart | the failure is kept and the judge has to fail too: a PASS of that judge is exit 2 | runs: "what the planner of sim cannot read", and the same of `decoupling`, `oracle`, `perf` and `mutants` |
| 24 | Two grades in one work directory: each clears and writes what the other reads | the work directory is locked: the second ends with exit 2 | runs: "two grades in one work directory" |
| 25 | The grade is interrupted | SIGHUP, SIGINT, SIGQUIT and SIGTERM stop the running command and the daemons, then exit 2. After SIGKILL the next grade in the work directory stops the daemon that was left | runs: "SIGTERM in the command first" and the others, "a grade after one that was killed" |
| 26 | A full disk, few descriptors, files that may not grow, closed standard descriptors | every failed call ends the grade with exit 2 | runs: "few descriptors", "small files", "descriptors that the caller closed", "odd callers"; faults: "nothing of the caller's environment" |
| 27 | A tool of the rules crashes, writes nothing, writes empty files, or is missing | its action fails, and a gate says so. A missing output counts as a farm failure (point 3 above), and a judge does not read an empty file: exit 2 | farm: "rigor-scan", "mutate_gen" and "mutate_tool", each "exits 3", "is killed", "writes nothing", "writes empty files", "is gone"; `driver/broken_tools`: whole grades with a tool that fails for one file or target; faults: "an action that ended well and left an output out" |
| 28 | The tools of the rules are not the programs of the gate: one too many, one missing, another name. No rule compares their bytes with the gate's commit | the driver takes exactly the programs of `gate//native:programs`, and copies them and the judge from one directory. The wrapper builds that directory from the gate's clean commit and keeps the hashes: after any change it builds again, so a tool that was swapped is never used. A build gets a directory of its own and is moved into place when it is done, so a build whose wrapper was killed cannot write into the programs of another | faults: "tools of the gate", "other programs"; `gate/test`: "the judge binary and the tools are from one build of the commit", "a tool that was swapped is built again" |
| 29 | One look at a file or a directory fails, for another reason than that nothing is there. Absence can help a product: a directory that cannot be listed hides its files from `buckfiles`, and a second approval of a baseline is an error | only ENOENT and ENOTDIR count as absent, in the judges, the commands, the driver and `mutate_tool`. Any other failure is exit 2 | `tests/judge_looks`: every look of a judge fails once, in turn; `tests/grade_looks`: every look of the driver at approvals and baselines |
| 30 | An input archive cut short, swapped, or whole with an entry left out. tar takes an archive that ends in a header for a shorter one, so a judge would see a smaller product | the plan holds the sha256 and the size of the bytes the driver packed, taken before it writes them and not read back, so an archive changed later never carries its own digest. A file beside `product.toml` named like an archive stays out of the inputs, and an archive there that the driver did not pack is exit 2. The judge's action copies the archive once, compares the copy and wants its two zero blocks at the end before it unpacks it: otherwise the action fails, exit 2, also when a tool of these checks is missing | `tests/judge_archives`: every cut, a whole archive with an entry left out, odd digests, each tool missing; faults: "an input archive changed after the driver wrote it"; runs: "beside product.toml, an archive"; every grade of the stand-in compares the plan's `archives` with the files; farm: "product.tar cut short", "gitfacts.tar cut short", and for each of the two "cut at its second header", "cut in a header", "cut in the data of a file", "without its last block", "cut in a header, with the digest of what is left", "with an entry left out"; "witness.tar changed after the first command" |

**What the driver does not protect against:** somebody who can write the gate's checkout. He can change `gate/rigor` itself, which the caller starts, and hide that from git. He can
forge objects of the repository: the wrapper clones it with `--shared`, so git does not hash them again (the Python did not either). He can also write `gate/programs` between the
wrapper's check and the start of a program. The same holds for who runs processes as the user of the grade, or chooses its `BUCK2_BIN`. The protection has to come from outside: a
grade that counts uses a gate that was cloned freshly, over a connection or with `git clone --no-local`, because then git hashes every object (a clone of a local path links
them), and a user that no product's code runs as.

A file of 8 GiB or more does not fit a tar header, and the driver refuses it with exit 2 (`tests/archive_test`). But git's blobs (in the history
and the assembly) and the files of a bundle beside `product.toml` are read whole into memory first, so such a file can end the driver for want of
memory instead: then there is no verdict, and no PASS.

A wrapper that gets SIGKILL leaves its build: the directory `rigor-programs.*` in TMPDIR, `gate/programs.*` and perhaps a Buck2 daemon. No later command uses them. They can be deleted.

## Differences from the Python graph engine
The comparison is `canary/twice` (#39): the pack with two gates. It lists these and hides nothing else:
- `buckconfig_sha256`: the `file_watcher` and `tools` lines. It is in three places.
- `toolchain_buck_sha256`, the hashes of the six toolchain manifests in an uncached grade, and the digest of the finding that lists them: `package/` changes these files.
  `canary/accepted` lists all these fields. `canary/compare` computes the value of each side from that side's gate and refuses any other.
- The gate commit and the gate's own files in the manifest.
- `seconds`, `executed_actions` and `cached_actions`: the stages are cut differently. They are metadata, outside `core`. The counts of a gate are now those of its
  platform in the command that built its evidence, where the Python counts the build of that mode.
- `stderr_tail`. Paths inside the text of an internal error can differ too. No canary shows one so far.
- A failed look at a file or a directory is exit 2. The Python takes most of them for an absent file (row 29).
- A gate whose order or signers are not those of its commit, although git says that it is clean, is exit 2, and with `--allow-dirty-gate` it is not clean. The Python uses the
  changed files and can sign. A gate that gets another commit while the command waits for its programs is exit 2 (row 18).
- An uncached grade with an action from the cache is exit 2. The Python only counts them.
- An outage that gave `build-failed` gives exit 2, and so does one while the toolchain is verified, which gave `toolchain-mismatch`.
- A toolchain archive that is not what its manifest says now fails while it is unpacked (`package/`). The driver finds that action in the event log and writes the finding
  of the Python: step `verify`, manifest, first path.
- But `gate/rigor --uncached` compares the toolchain before it compiles the programs. There a toolchain that is not what its manifest says ends with exit 2 and no verdict, and
  the last line names the manifest and the first path. The Python ended with exit 1 and a FAIL. It is a broken gate and not a failed product, and it never passes. The
  driver's own check, with its verdict, is for the daemons of the grade.
- A link, a directory or an unreadable file in the place of a known file beside `product.toml` is exit 2. The Python grades as if it were not there.
- A fault that is found last (a product file changed, a daemon that stays) leaves no verdict. The Python leaves an unsigned one that can say PASS.
- Two grades in one work directory are refused, and a signal stops the daemons before the grade ends.
- A grade that ends with exit 2 can stop one gate earlier or later than the Python, with more or fewer results, when a missing or odd input is first read at another place:
  no `policy.toml` and no witness (C: `contract`, Python: `semantic-suppressions`), an oracle bundle without `oracle-policy.toml` (C: the first gate after `tests-stub`,
  Python: `oracle`). The text of such an error can also differ in its paths, in the excerpt of Buck2's message, and in the names it lists.

## What the later commands judge, and who proves it
`first` judges the same gates in every grade. For `later` and `witness` the driver chooses. Each choice below is in the pack, where the result files are compared with the
Python, or has a run of its own. `tests/grade_choices` has all of them in CI with a stand-in for Buck2 (21 cases). The numbers are of 224 grades on 2026-12-02.

| Choice | Canaries (number, examples) |
|---|---|
| `later`: all seven gates, no module of the witness | 99: `control`, `alloc-deny` |
| all seven, the witness is the head | 52: `decoupling-control` (2 modules), `third-party-link` (3), `catalog-ok` |
| all seven, and no witness tree although a module is due, because `witness-tests` already failed | 4: `foreign-tests-only`, `system-lib-not-declared` |
| the five gates of the head only, the witness has a tree of its own | 28: `witness-copy-weak-tests`, `external-dir-header` |
| `perf` and the witness gates, the head did not build or a test failed | 13: `failing-test`, `heap-overflow`, `deleted-target` |
| `perf` alone: no layout to trust | 20: `case-collision`, `bzl-load` |
| `perf` alone: the head did not build, and the witness has a tree of its own | 6: `catalog-empty-bg`, `buckconfig-nested` |
| nothing, no tree | 2: `symlink`, `bad-ref` |
| `witness`: both gates; nothing of it is the head's | 27: `hollow-module`, `buckconfig-nested` (the head was not judged) |
| both gates, some modules or all are the head's | 7: `witness-copy-skipped` (1 of 2), `catalog-empty-bg` |
| only `mutants-witness`: the tests are the head's, its mutants cannot stand in | 2: `test-removal`, `stub-passes-test` |
| a test author's head | 3: `stub-green`, `stub-passes-test`, `witness-copy-weak-tests` |
| tests set apart by `decoupling.toml` | 2: `decoupling-control`, `decoupling-library-in-test-package` |
| `sim` with facts, a salt, profiles | 6: `sim-green`, `ui-profile-dropped` |
| a tier other than nightly | 1: `tier-forged` |
| a soak that runs | none. `sim-green` with one day, `--uncached`: 76 files of 3 grades equal to the Python graph engine, together with the next row and `control` |
| `perf` left out, because there is a cost to measure and a test failed | none. `perf-class-exceeded` with the change of `failing-test` |
| no table of the pure modules although the product built | none, as `applicability` is judged whenever the build passed. CI only |

## Rules and the gate tree
Nothing is pushed to c-rigor-gate before parity. `gate/make_tree.sh CHECKOUT OUT` builds the gate from `64b6e93`: `package/install`, the patches of `gate/patches`, the
files of `gate/files` and `driver/rules`, and the C sources below `native/`. It reads commits only, of both repositories, so a commit of this one gives one commit of the
gate. It stops when a patch does not apply at its own lines or a file would be written over, and then there is no tree. `gate/test_tree` tests that. The output is the
later pull request. `gate/delete_python.sh TREE OUT` makes the next one out of it: one more commit, without any Python (docs/parity.md, "The deletion").

Rules that called Python and now call C: `facts`, `structure`, `third_party`, `catalog`, `embed`, `enum`, `sim` and `mutate`. `package/`
replaces the rest (`android`, `apk`, `toolchains/`, `third_party/extract.py`, `third_party/tls_peer`) with shell and Starlark. The tools are compiled by the pinned toolchain.
Two rules still call Python: `rules/grade_graph.bzl`, the
judges of the Python graph engine, which `grade.bxl` does not use, and `rules/rigor_py.bzl`, the Python judges themselves. `gate/delete_python.sh` takes both out.
The host binary is the same source, built once per gate commit. `gate/rigor` is a shell wrapper that builds all programs with the pinned Buck2 in a temporary clone of the gate's
commit, keeps them in `gate/programs` with their hashes, and starts `gate/programs/rigor`. The pinned Buck2 allows no isolation directory of its own (ADR 0039), so the clone is
what separates this build from others. A command holds a lock on the programs until it ends.

The proof that no Python is left is a run with a Python interpreter that logs its caller and fails, on the host and in the actions. Event logs do not show the
command lines of farm actions, so reading them proves nothing. For the rules I did it in the pinned worker image, with every action local and no cache: the recorded
judgements came out, and no action called Python.

## Order of the pull requests
1. All 23 judges through BXL, with a Python stand-in for the driver that takes its decisions from a recorded grade. The stand-in goes with the Python.
2. `make_tree.sh`, and the rules that call the C tools.
3. The C driver up to a graded control: work directory, clone, assembly, `first`, `later`, verdict.
4. Witness tree, baselines, `--uncached`, outages and the retry.
5. The pack, the tripwires, and timings against 4.5 to 4.9 s warm.

## Measured
On 2026-12-02, against `64b6e93`, on a busy machine, on the gate tree that `gate/make_tree.sh` builds: the pack (223 canaries, 5,640 files) and the 5 tripwires (130 files) are
equal, apart from the fields in `canary/accepted`. No grade called Python: every one of the machine logged its caller and failed. The pack of Python is that of its in-process engine. Before `package/` came in, both engines of the Python were compared
with both packs and were equal.

Seconds for the Python graph engine and C, before `package/`: control from the cache 5.4 and 4.2, control with a new comment in two files 14.5 and 12.1, pack with 2 jobs and
a full cache 813 and 744. `--uncached` takes the C about 55 s more (69 and 124), because it compiles its own programs first (decision 2 below).

## Decisions on the open points
1. **The C tools are input files of a grading tree, and targets everywhere else.** The limit was 0.3 s. On the control (cold daemon, all in the farm's cache, medians
   of 6 interleaved runs, `first` plus `later`) the Python tools took 1.99 s, the C tools as targets 2.55 s, and as files 2.11 s. The driver writes them to `grade/tools`, and
   the generated `.buckconfig` names that package (`[rigor] tools`). `gate//native:programs` is the one target that has them all, with `rigor` itself.
2. **`--uncached` compiles the tools too:** the driver builds `gate//native:programs` again, without the cache.
3. **The wrapper may start a binary it built earlier** only for a cached grade, when the gate checkout is clean, the file is outside every product and work tree,
   and its sha256 equals the one recorded when it was built. An `--uncached` grade always builds it again. A dirty gate never signs, as today.
