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
jq -n --slurpfile old products/P/expected-tests.json '{ids: ($old[0].ids + [inputs | .id // empty] | unique)}' WORK/test-results/*/*.jsonl > new.json

mkdir -p DIR/files && git -C REPO archive COMMIT core/core.c | tar -x -C DIR/files
printf 'product = "P"\n\n[module."//core:core"]\norigin = "from-commit"\nwritten_against = "%s"\n' "$(git -C REPO rev-parse COMMIT)" > DIR/witness.toml
```

Each command was run beside its Python tool on kept grades: the same ids, the same baselines for six canaries, and the same bundle.

### `tools/sim/fixture_to_fr.py` (184): left
Who uses it: `docs/sim.md`, and a unit test that checks the committed output. It made `sim/inv/tests/fixtures_data.{h,c}` from two recordings of a relay board.
The output is the fixture. The converter goes with the Python unless the board is recorded again before that.

## Where the gate calls Python, and what will be called instead
Nothing here changes the gate. The lines are those of 64b6e93.

### The runner and its tools
| Place | Calls | Will call |
|---|---|---|
| `selftest/canaries.sh:11` | `canaries/runner.py "$@"` | `canary/pack "$@"` |
| `selftest/tripwires.sh:11` | `canaries/runner.py --root tripwires "$@"` | `canary/pack --root tripwires "$@"` |
| `selftest/grade.sh:933` | `canaries/runner.py --jobs 3 --keep --product-cell CELL --only ...` | `canary/pack`, same options |
| `selftest/grade.sh:937` to `987` | an inline program around `pack_compare.py`: the results under three names of the product's cell | `sed` for the run's directory and the digest of `.buckconfig`, then `canary/compare`; `cmp` for the generated package; `test` for the file checks |
| `selftest/grade.sh:234` | `gate/tools/witness.py from-commit` | `git archive` and `printf`, as above |
| `selftest/grade_engine.sh:256` | `tools/engine_compare.py --jobs 6 --only ...` | `canary/twice inprocess graph --jobs 6 --only ...`. It goes with the in-process engine |
| `tools/validate.sh:44` | no call: `GUARDED_RE` names `canaries/runner.py` | names `canary/*` |
| `tools/affected.toml`, `tools/affected_canaries.toml` | no call: the rules of the selection | dropped with the selection, see below |

### The edit scripts of the canaries
Done: `gate/patches/3-canaries.patch`. 29 scripts called `python3` to change the product or to make a secret's text, and one named it in a comment. The 26 that
changed the product now show the change as a patch, for `canaries/_edit/change` (`gate/files/canaries/_edit/change`). It is `git apply`, and stops when the old lines
and those around them are not in their file exactly once. The old scripts replaced the first text or every one, and some did not look whether there was one.
The three `secret-*` scripts use `sha256sum`, `basenc` and `base64`. The products are the same, byte for byte and with the modes, for all 227 canaries and tripwires
that make their product themselves. `canary/test` has the cases in which `change` has to stop.

### The selection
| Place | Calls | Will call |
|---|---|---|
| `tools/validate.sh:88` | `tools/affected.py BASE HEAD` (157 lines): which selftests a change needs | dropped. `validate.sh` always runs every selftest, as it does today when there is no answer |
| `tools/validate.sh:122` | `tools/affected_canaries.py --why BASE HEAD` (276 lines): which canaries | dropped. `validate.sh` always runs the whole pack: it takes 13 minutes, and a wrong selection rule could skip the canary that matters |
| `.github/workflows/unit.yml` | `tools/affected.py --check`, `selftest/gate.sh` | goes with the unit tests |
| `selftest/gate.sh:12`, `18`, `20` | `unittest`, `gate/tests/run_parallel.py` | the tests of rigor-c (`tools/test.sh`) |
| `selftest/rigor_py.sh` (whole), `selftest/worker_image.sh:64` to `88` | `tools/pydeps.py --closures`, and a build of the Python judges | goes: the judges are one C program, whose sources Buck2 knows |
| `gate/tests/trajectory_real.sh:28` | the trajectory check | goes: the check is dropped (docs/parity.md) |

### `rigor` itself
`fuzz.sh`, `mutate.sh`, `product_checks.sh`, `profiles.sh`, `require.sh`, `structure.sh` and `third_party.sh` run `gate/rigor` and need no change. These put
`python3 -I -B` in front of it, which has to go: `selftest/android.sh:113`, `157`, `158`, `283`; `selftest/grade.sh:16`, `882`; `selftest/grade_engine.sh:29`;
`selftest/mutants_cache.sh:73`; `selftest/mutants_lane.sh:71`; `selftest/sim.sh:13`; `tools/mutants:6`.

### Inline programs that import the gate's library
`jq` cannot replace these as they are.

| Place | Imports | Will call |
|---|---|---|
| `selftest/perf.sh:184`, `539` | `perf_judge` | `gate/rigor judge perf` |
| `selftest/grade.sh:183`, `selftest/worker_image.sh:36` | `grade_tree`, for the worker image that `.buckconfig` names | `sed` on `.buckconfig`, or the driver when it is in C |
| `selftest/toolchain.sh:171` | `toolchain_verify` | the toolchain check of the driver in C. Until then nothing |
| `selftest/grade_engine.sh:87`, `204` | `cells`, `graph_events`, and the runner's names | goes with the in-process engine. What it says about the graph engine (no judge runs twice) becomes `buck2 log what-ran` and `jq` |

### Single programs
| Place | Calls | Will call |
|---|---|---|
| `selftest/sim.sh:14` | `gate/rigor_lib/sim_merge.py` | the C `sim_merge` (merged) |
| `selftest/mutate.sh:672` to `699` | `mutate/gen.py` with one function replaced | a C generator built with the fault (#23) |
| `selftest/android.sh:80`, `82`, `83` | `rules/elf_check.py` | `package/elf_check.sh` (#37) |
| `selftest/toolchain.sh:340` | `gate/rigor_lib/wasm_exports.py` | #37 |
| `selftest/sim.sh:387` | `selftest/sim/oracle/gen_traces.py` of the fixture, whose output is committed | the committed traces are the fixture; the generator goes |
| `tools/job` | is a Python program (416 lines): background jobs of an agent | comes after the driver |

### Inline programs that read JSON and compare
These come after the driver. The numbers include the few of the section above. Each is a `python3 -c` or a here-document that loads a result, checks a few fields and exits 1. Each becomes `jq -e`, the two that compute with numbers become shell arithmetic,
and the ones that write a fixture (a flipped byte, a longer header) become `printf` and `dd`.

| Script | Number of them |
|---|---|
| `selftest/android.sh` | 5 |
| `selftest/ctest.sh` | 2, and `check.py` (146 lines, written by the script) |
| `selftest/embed.sh` | 3 |
| `selftest/grade.sh` | 22 without the one above |
| `selftest/grade_engine.sh` | 2 |
| `selftest/mutants_cache.sh` | 7 |
| `selftest/mutants_lane.sh` | 5 |
| `selftest/mutate.sh` | 20, with `json.tool`, which is `jq -S .` |
| `selftest/perf.sh` | 3 |
| `selftest/product_checks.sh` | 5, and `tool.py` (130 lines) |
| `selftest/profiles.sh` | `tool.py` (77 lines) |
| `selftest/require.sh` | `tool.py` (154 lines) |
| `selftest/sanmodes.sh` | 1 |
| `selftest/sim.sh` | 19 |
| `selftest/structure.sh` | 10 |
| `selftest/third_party.sh` | 3, and `tool.py` (194 lines) |
| `selftest/toolchain.sh` | 7 |
| `selftest/worker_image.sh` | 5, of which 3 go with the Python judges |

The four `tool.py` do the same few things (collect the facts of a build, write a policy, compare the rules of a result), so one shared `selftest/tool.sh` with `jq` can serve them all.

## Steps for the move into c-rigor-gate
- The image of the farm validator needs `jq` 1.7 and `perl` (for `prove`).
- `tools/validate.sh` loses its selection, and the two selftests that call `canaries/runner.py` call `canary/pack`.
