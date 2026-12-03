# What became of the Python runner and measuring tools

Frozen gate: c-rigor-gate 64b6e93. "Who uses it" is `git grep -l NAME 64b6e93 -- ':!plan' ':!gate/tests/test_*' ':!gate/tests/fixtures'`, without the file itself.

## Features
### `canaries/runner.py` (720 lines): kept in `pack`, `plan.jq`, `one`, `judge.jq`
Who uses it: `selftest/canaries.sh`, `selftest/tripwires.sh`, `selftest/grade.sh`, `tools/engine_compare.py`, `tools/validate.sh` (through the first two).

| Feature | Now |
|---|---|
| `--select` | kept, but only `validate.sh` passes it today, and that ends with the selection (below) |
| `--root`, `--jobs`, `--only`, `--uncached`, `--keep`, `--tier`, `--engine`, `--product-cell`, `--hist-repo` | kept, with the same names |
| exact failing gates and rules, NOT_RUN gates, exit code, `contains`, `absent`, `verify`, `control` | kept |
| the verdict lists every gate, and each result file agrees with it | new |
| the verdict is of the commits, the gate and the tier that were asked for, in canonical JSON, with the digest of its core | new |
| the `--uncached` canary ran its actions, none from the cache | new. The runner only passed the option |
| an `expect.json` that expects nothing, in whole or in part, or has a key twice | refused. The Python accepted it |
| a hidden directory of the pack, and a name that is not letters, digits and `._-` | refused |
| coverage: each gate of `gate/order.txt` but `toolchain` is the expected failure of a live canary | kept |
| a selection names only known canaries and every control | kept |
| a directory of the pack without `expect.json` | refused. It was skipped |
| an empty pack | refused. An empty pack of tripwires was green |
| an `--uncached` canary that does not exist | refused. It was ignored |
| the uncached canary: `weak-test`, and in the tripwires the one at day number (UTC, since 1970) modulo their number, in the order of their names | kept |
| the search for daemons left in the grading tree | kept |
| pending canaries | kept |
| what a miss prints: the reasons, the internal errors and the last 12 lines of its logs, for the first three | kept |
| the lines `SELECTION: ...` and `SUMMARY: ..., scratch DIR`, which `gate/rigor_lib/trajectory.py` reads | kept, same text |
| order: the controls, the uncached canary, then the ones that run the most gates | kept, but the rest no longer waits for the controls to end |
| the table with the expected and the actual column | dropped. Nothing reads it: `validate.sh` prints the last line of the log, and the farm comment quotes its tail. `prove` prints a line for each canary with its time |

### `tools/hist_canary.py` (469): `verify` kept in `historical`, the rest by standard commands
Who uses it: `canaries/runner.py`, `docs/canaries.md`.

| Feature | Now |
|---|---|
| `verify`: provenance, ancestry, `fix_ref`, `fix_repo`, pinned paths, stale patches, the shape of `pin.toml` | kept. The unit of a change is a run of changed lines, not a hunk of three lines of context, so a patch may take one of two neighbouring changes of a fix |
| `show` (the hunks of the fix) | `git show FIX` |
| `make` (write `regress.patch`) | `git checkout -B canary BASE && git diff FIX FIX^ -- PATH... \| git apply`, then `git checkout -p` to drop hunks and `git diff > regress.patch`. `historical` judges the result, whoever wrote it |

### `tools/pack_compare.py` (212): kept in `compare`, `results.jq`
Who uses it: `tools/engine_compare.py`, `selftest/grade.sh`, `docs/grade.md`, `docs/judges.md`, `docs/trust.md`. It makes the same things equal in the same
places, but the time, the action counts and the stderr must be there, and only 40 hex digits are a commit id. A pack in a tar file is dropped: unpack it
first. A canary without results, a file that is not canonical JSON, and the comparison of a pack with itself are refused.

### `tools/engine_compare.py` (81): kept in `twice`
Who uses it: `selftest/grade_engine.sh`, `docs/grade.md`. `twice` also compares two gates, which is the parity run.

### `tools/judge_cases.py` (134): kept in `record`
Who uses it: `docs/judges.md`, for each new judge.

### `canaries/measure.py` (279): standard commands
Who uses it: `docs/canaries.md`, `docs/grade.md` and `docs/design/grade-graph.md` quote its numbers. No script, selftest or CI job runs it.

| Feature | Now |
|---|---|
| wall time, CPU time with detached daemons, memory peak | `systemd-run --user --wait --pipe --collect COMMAND` |
| peak scratch | `du -s` of a pack kept with `--keep` |
| `--breakdown`: time before the first `buck2` command, in each command, and between them | dropped. `buck2 log summary` and `buck2 log critical-path` explain one command. The breakdown was made to compare the in-process engine with the graph engine, and the in-process engine goes with the Python |

### `tools/lanes/buck2_stats.py` (311): standard commands
Who uses it: `canaries/measure.py` in its documentation, `docs/canaries.md`, `docs/lanes.md`. No script, selftest or CI job runs it.

| Feature | Now |
|---|---|
| actions run, cached and failed, bytes, duration | `tools/buck2 log summary LOG` |
| the longest actions | `tools/buck2 log critical-path LOG`, `tools/buck2 log what-ran --format json LOG` |
| sums of worker and queue time | the command below, checked against `buck2_stats.py` on a build of 21 remote actions: the same two sums |

```
tools/buck2 log show LOG | jq -n '[inputs | .Event.data.SpanEnd?.data.ActionExecution? // empty | .commands[-1]? // empty
  | select(.details.command_kind.command.RemoteCommand.cache_hit == false) | .details.metadata // .metadata]
  | {actions: length, worker_us: (map(.execution_time_us // 0) | add), queue_us: (map(.queue_duration_us // 0) | add)}'
```

### `gate/tools/*.py` (406)
| Tool | Who uses it | Now |
|---|---|---|
| `expected.py add` (69) | `docs/grade.md`, `docs/witness.md`, and people who update a product's test list | the first command below. It only adds, as before. A wrong id is found by the next grade (`missing-test`) |
| `decoupling.py baseline` (112) | `docs/decoupling.md`, `docs/lessons-decoupling.md` | `jq -j -f canary/decoupling_baseline.jq WORK/results/decoupling.json` after a grade without a baseline. `--check` is `diff` with the committed file, whose comment names the old tool until it is written again. The estimate without a build (no `--facts`) is dropped: the documentation asks for `--facts` for the file that is pinned |
| `witness.py from-commit` (171 with the two below) | `selftest/grade.sh`, `docs/witness.md` | the second command below |
| `witness.py digest`, `check`, `perf.py digest`, `check` (54) | `docs/witness.md`, `docs/perf.md` | dropped. No script runs them. `rigor grade --witness` and `--perf` make the same checks at `clone` and put the digest into the verdict, in C with #40, which is open |

```
jq -n --slurpfile old products/P/expected-tests.json \
  '{ids: ($old[0].ids + [inputs.findings[] | select(.rule | startswith("unexpected-")).id] | unique)}' WORK/results/tests-{release,san}.json > new.json

mkdir -p DIR/files && git -C REPO archive COMMIT core/core.c | tar -x -C DIR/files
printf 'product = "P"\n\n[module."//core:core"]\norigin = "from-commit"\nwritten_against = "%s"\n' "$(git -C REPO rev-parse COMMIT)" > DIR/witness.toml
```

Each command was run beside its Python tool on kept grades: the same ids, the same baselines for six canaries, and the same bundle.
The first one takes the ids from the results of the two test gates, because a grade of the C driver keeps no `test-results/`. The ids are those of the result files.

### `tools/sim/fixture_to_fr.py` (184): left
Who uses it: `docs/sim.md`, and a unit test that checks the committed output. It made `sim/inv/tests/fixtures_data.{h,c}` from two recordings of a relay board.
The output is the fixture. The converter goes with the Python unless the board is recorded again before that.

## Where the gate called Python, and what it calls now
The lines are those of 64b6e93. `gate/patches/4-selftests.patch` changes the scripts. `gate/make_tree.sh` puts
`pack` and what it calls into the gate as `selftest/canary/`.

### The runner and its tools
| Place | Called | Calls |
|---|---|---|
| `selftest/canaries.sh:11` | `canaries/runner.py "$@"` | `selftest/canary/pack "$@"` |
| `selftest/tripwires.sh:11` | `canaries/runner.py --root tripwires "$@"` | `selftest/canary/pack --root tripwires "$@"` |
| `selftest/grade.sh:933` | `canaries/runner.py --jobs 3 --keep --product-cell CELL --only ...` | `selftest/canary/pack`, same options |
| `selftest/grade.sh:937` to `987` | an inline program around `pack_compare.py`: the results under three names of the product's cell | `sed` for the digest of `.buckconfig`, then `selftest/canary/compare`; `sha256sum` for the generated package; `test` for the file checks |
| `selftest/grade.sh:234` | `gate/tools/witness.py from-commit` | `git show` and `printf` |
| `selftest/grade_engine.sh:256` | `tools/engine_compare.py --jobs 6 --only ...` | left: it goes with the in-process engine |

### The edit scripts of the canaries
Done: `gate/patches/3-canaries.patch`. 29 scripts called Python to change the product or to make a secret's text, and one named it in a comment. The 26 that
changed the product now show the change as a patch, for `canaries/_edit/change` (`gate/files/canaries/_edit/change`). It is `git apply`, and stops when the old lines
and those around them are not in their file exactly once. The old scripts replaced the first text or every one, and some did not look whether there was one.
The three `secret-*` scripts use `sha256sum`, `basenc` and `base64`. The products are the same, byte for byte and with the modes, for all 227 canaries and tripwires
that make their product themselves. `canary/test` has the cases in which `change` has to stop.

### The selection
| Place | Called | Calls |
|---|---|---|
| `tools/validate.sh:88` | `tools/affected.py BASE HEAD`: which selftests a change needs | nothing. `validate.sh` always runs every selftest. `--full` is still accepted |
| `tools/validate.sh:122` | `tools/affected_canaries.py --why BASE HEAD`: which canaries | nothing. `validate.sh` always runs the whole pack: it takes 13 minutes, and a wrong selection rule could skip the canary that matters |
| `.github/workflows/unit.yml` | `tools/affected.py --check`, `selftest/gate.sh` | left: goes with the unit tests |
| `selftest/gate.sh:12`, `18`, `20` | `unittest`, `gate/tests/run_parallel.py` | left: goes with the unit tests |
| `selftest/rigor_py.sh` (whole) | `tools/pydeps.py`, and a build of the Python judges | left: goes with them, and so does its call in `selftest/product_checks.sh` |
| `selftest/worker_image.sh:64` to `88` | `tools/pydeps.py --closures`, and a build of the Python judges | a build of one of the gate's C programs |
| `gate/tests/trajectory_real.sh:28` | the trajectory check | left: goes with it (docs/parity.md) |

### `rigor` itself
`fuzz.sh`, `mutate.sh`, `product_checks.sh`, `profiles.sh`, `require.sh`, `structure.sh` and `third_party.sh` run `gate/rigor` and needed no change. These had
the Python interpreter (with `-I -B`) in front of it, and `gate/patches/5-selftests-driver.patch` takes it away. `tools/mutants` is a file of its own (#50). `selftest/grade_engine.sh:29` goes with
the in-process engine. What each script needs of the C driver:

| Script | Needs |
|---|---|
| `android.sh` (4 places), `sim.sh` | `gate/rigor` with `facts`, `buckfiles`, `mutants`, `sim` and `oracle`, and their exit codes |
| `mutants_cache.sh` | the event logs `WORK/commands/first.json-lines` and `later.json-lines`, Buck2's own ones in `WORK/tree/buck-out/v2/log`, and `gate/tools/buck2` for `buck2 log what-ran`. A log that is gone, empty or has no end is an error |
| `mutants_lane.sh` | the same; `rigor lane-mutants` with its table, `mutant actions: N executed` and `WORK/mutants-reports/` (#50). A grade keeps no reports, so the test builds the one target again in the grade's tree. Every action must be one of that grade by its digest, and come from the cache |
| `grade.sh`, all steps | the results, the verdict, `executed_actions` and `cached_actions` of each gate, no daemon left, and the work directory's `tree` |
| `grade.sh`, "old tests fail on a stubbed function" | nothing of its own: a grade keeps no `test-results/`, so the test builds the three `_results` targets again in the grade's tree, in the same way |
| `grade.sh`, "toolchain mismatch" | `gate/rigor grade --uncached` ends with exit 2 and no verdict, and names the manifest and the first path. `gate/programs/rigor`, which any command builds, gives the FAIL verdict |

### Inline programs that imported the gate's library
| Place | Imported | Calls |
|---|---|---|
| `selftest/perf.sh:184`, `539` | `perf_judge` | `gate/rigor judge perf` |
| `selftest/grade.sh:183`, `selftest/worker_image.sh:36` | `grade_tree`, for the worker image that `.buckconfig` names | `selftest/tool.sh pin` |
| `selftest/toolchain.sh:171` | `toolchain_verify` | the two builds that a grade does, and what the comparison printed. `selftest/grade.sh` has the same case through the driver, for one tree |
| `selftest/grade_engine.sh:87`, `204` | `cells`, `graph_events`, and the runner's names | left: goes with the in-process engine. What it says about the graph engine (no judge runs twice) has to become `buck2 log what-ran` and `jq` |

### Single programs
| Place | Called | Calls |
|---|---|---|
| `selftest/sim.sh:14` | `gate/rigor_lib/sim_merge.py` | the C `sim_merge` |
| `selftest/mutate.sh:672` to `699` | `mutate/gen.py` with one function replaced | a C generator built with a fault in the same function |
| `selftest/android.sh:80`, `82`, `83` | `rules/elf_check.py` | `package/` (#37) |
| `selftest/toolchain.sh:340` | `gate/rigor_lib/wasm_exports.py` | `package/` (#37) |
| `selftest/sim.sh:387` | `selftest/sim/oracle/gen_traces.py`, which writes the committed bundle again | `gen_traces.sh` beside it, which writes the same bytes. `gen_traces.py` stays for a unit test and goes with it |

### Inline programs that read JSON and compared
About 110 one-line Python programs and here-documents loaded a result, checked a few fields and exited 1. They and the four `tool.py` and `check.py`, which the scripts wrote for themselves, are now calls of one
`selftest/tool.sh` with `jq` (`gate/files/selftest/tool.sh`). What it does on a missing, empty or torn file, a null and a failing `jq` is tested by `gate/tool_test`, without a farm.

`android.sh`, `ctest.sh`, `embed.sh`, `grade.sh`, `mutants_cache.sh`, `mutants_lane.sh`, `mutate.sh`, `perf.sh`, `product_checks.sh`, `profiles.sh`, `require.sh`, `sanmodes.sh`, `sim.sh`,
`structure.sh`, `third_party.sh`, `toolchain.sh` and `worker_image.sh` have none left.

## Steps for the move into c-rigor-gate
- The image of the farm validator needs `jq` 1.7 and `perl` (for `prove`).
