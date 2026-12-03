# The Python of rigor-c, and what becomes of it

Point 3 of "Deleting it" in `docs/parity.md`. `main` at 24dd6c20 had 82 Python files with 19,586 lines. After #57 and the judges' replay it has 74 with 18,595, and after the commands and the scanners and generators 78 with 19,779: the replays of `command_cases.py`, `tool_cases.py`, `scan/replay.py` and `scan/probe.py` went, and five recorders came, which go with the Python gate.
Every program that ran in CI or by hand then is in one of the tables below, and `done` says that its new form is here.

- **R, a recorder.** It makes cases and has the Python gate say what is right. It stays while that gate exists and is deleted with it. Its recorded cases stay.
- **N, has a new form.** The old program is deleted in the PR that brings the new one.
- **D, deleted** without a new form, with the reason.

## What runs today

| Where | What | Time, with other work on the machine |
|---|---|---|
| CI, both jobs | `tools/test.sh`: 9 test programs in C, the shell and perl programs below, 1 Python program (`differences.py`), and `oracle/trace_test` in a release build | 169 and 190 s of `test.sh` with 3 jobs, 182 and 217 s before the scanners and generators (run in turn, with other work on the machine) |
| | the test programs in C | 1.7 s |
| | `tests/replay` 3,607 judge cases (was `differential.py run`) | 5 s with 3 jobs (was 7.5 s with one) |
| | `oracle/run` 65 golden cases, twice, beside the 95 tests of the replay (was `oracle/run.py`) | beside the replay (was 0.4 s, without red tests) |
| | `tests/judge_looks` 17,526 failed looks (was `judge_looks.py`) | 8 s with 6 jobs, 10 s with 4 (was 10 s with 4) |
| | `tests/replay` 3,432 runs of the generators, the mutation tool and the scanners (was `tool_cases.py`, `scan/replay.py` and `scan/probe.py`) | 36 s with 2 jobs, beside the grade tests and `differences.py` below |
| | `tests/changed` 300 changed inputs of those, without Python | after them, 14 s alone with 3 jobs |
| | `tests/cases/command` 2,429 command cases in the judges' replay (was `command_cases.py`, 2,468 runs), and `tests/command/real_signer` 219 of them with the real ssh-keygen beside it; `differences.py` 10 cases | 20 s with 3 jobs, and 22 s with 2 jobs beside it: the replays with them take 30 s with 3 jobs, as long as the replays and `command_cases.py` did (was 22 s) |
| | `tests/grade_faults` 118, `tests/grade_runs` 34, `tests/grade_choices` 26, `tests/lane_faults` 45 and `tests/grade_looks` 6 cases with the stand-in `tests/grade/buck2` (were the same `.py`, 205 cases) | 82 s with 3 jobs, 31 s of it the two cases that wait for a process that stays (was 100 s with 4 threads) |
| CI, both jobs | `tools/style` (was `tools/style_check.py`) | 16 s with 3 jobs (was 1 s) |
| The farm, by hand | `//tests/...` and `//oracle:report`: the same programs as Buck2 actions | |
| The farm, by hand | `driver/*.py` (`driver/README.md`) | |
| By hand, with the gate at `64b6e93` | the recorders and the random comparisons | |

## How the replays will work

One shell script runs the recorded cases of every group, and git stores and compares them:

- The cases of a group are streams for `git fast-import`, one for each group, with two commits: what is there before, and what is there afterwards (exit code, stdout, stderr, every file).
- The script imports the stream into a scratch repository, checks out the first commit, runs each case's `run` (a line of shell) in its directory, replaces the names
  that differ from run to run, and is green when `git diff` finds nothing against the second commit.
- A new expectation is accepted by writing the stream again. It is text, so a review sees the changed lines.
- The recorders use the same script with the Python gate in place of the C program. So there is one replay, and it is the one that was used to record.

The judges' cases are done (`tests/cases/README.md`). 50,273 files (14.6 MB, 204 MB on the disk) are 26 of 9.1 MB, and 0.3 MB in git. Fewer cases would save little of that
and lose checks, so all of them stay.

Random comparisons have no recordings. Each group's PR runs them once more and records the inputs that reach an edge or a message which the recorded cases do not.

## Tools (`tools/`)

| File | Lines | What it protects | | What becomes of it |
|---|---|---|---|---|
| `style_check.py` | 149 | the style bar of our C | N | `tools/style`, `tools/style.awk`, done (#57). See below |
| `unicode_tables.py`, `unicode_classes.py`, `unicode_printable.py`, `py_names.py` | 408 | write the tables of Unicode 15.0.0 in `src/` and `scan/` from CPython | D | done. The tables are data that stays. `tests/unicode_vectors.txt` holds the answer for every code point for all of them, and `tests/unicode_check` finds the same in perl's Unicode 15.0.0 |
| `entropy_floors.py` | 43 | writes `src/entropy_floors.c` from the gate | D | done. `tests/entropy_vectors.txt` has the values on both sides of each floor. The judge cases alone missed a change of 0.1 in about half of the 36 floors |

## Judges (`tests/cases`, `oracle/judges`)

| File | Lines | What it protects | | What becomes of it |
|---|---|---|---|---|
| `oracle/run.py` | 200 | the golden cases of the gate, also in a hostile environment, and that no gate of `IMPLEMENTED` refuses | N | done: `oracle/run`, with the number of judgements of each gate in `oracle/counts`. `oracle/trace_test` runs the same cases and stays |
| `oracle/pack_compare.py` | 212 | a copy of the gate's comparison of two packs | D | done: `canary/compare` does it since #39 |
| `differential.py` | 427 | exit code, stdout, internal error and result of every case | N, R | done: `run` is `tests/replay`. `record` and `convert`, which writes the recordings as streams, stay until the deletion |
| `differential_*.py` (15 files) | 5,837 | the inputs of those cases | R | |

## The readers (`tests/*_vectors.txt`)

The tests that read these files are C already (`tests/*_test.c`). `json_vectors.py`, `toml_vectors.py`, `regex_vectors.py`, `pyparse_vectors.py`, `pyparse_dump.py`,
`pyint_vectors.py` and `unicode_vectors.py` (1,480 lines) wrote them from CPython: **R**. `entropy_vectors.py` took its from the gate.
The files take 15.7 MB, 6 of them for `regex`, and 1 MB in git. A quarter of the 28,889 `regex` vectors misses 3 of the 161 weakenings of `src/regex*.c` that all of them
notice (of 200 that were tried), and would save 0.2 MB in git. So all of them stay.
`tests/vectors.sums` has the sha256 of each file, so one that was cut is red. After a change: `cd tests && sha256sum *_vectors.txt > vectors.sums`.

## Generators and the mutation tool (`tests/cases/tool`)

| File | Lines | What it protects | | What becomes of it |
|---|---|---|---|---|
| `tool_cases.py` | 212 | arguments, exit code, stdout, stderr, written files, what is left behind, and what a child inherits | N, R | done: `run` is `tests/replay`, with `tests/cases/stand_in` for the compiler, the linker and the linked tests. `record` stays |
| `tool_written.py`, `tool_written_mutate.py`, `tool_harvest.py`, `tool_harvest_mutate.py` | 892 | the inputs, written here or taken from the gate's unit tests | R | |
| `tool_fuzz.py`, `tool_fuzz_inputs.py`, `tool_fuzz_mutate.py` | 524 | random inputs, compared with Python | R | done: recorded once (`random-*.cases`), and `tests/changed` without Python |

## Scanners (`tests/cases/scan`)

| File | Lines | What it protects | | What becomes of it |
|---|---|---|---|---|
| `replay.py`, `sandbox.py`, `store.py` | 359 | whole runs, with the recorded answers of clang and llvm-nm | N, R | done: `tests/replay` and `tests/cases/stand_in`. `replay.py` is gone, `sandbox.py` and `store.py` stay with the recorders |
| `probe.py` | 120 | single functions, through `probe.c` | N, R | done: `probe.c` writes one canonical line for each request, and `tests/replay` compares them. `record` and `fuzz` stay |
| `probe_requests.py`, `harvest.py`, `written.py`, `trees.py` | 619 | the inputs | R | |
| `actions.py` | 285 | captured actions of the farm, run again with the real tools | R | its chosen cases are among the recordings, as the farm starts them |
| `fuzz.py`, `fuzz_objects.py`, `fuzz_trees.py` | 666 | random inputs, compared with Python | R | done: recorded once, and `tests/changed` |

New recorders, which go with the Python gate: `case_form.py` writes the old recordings as streams, `case_actions.py` takes actions of the generators and the
mutation tool from the farm's store, `case_edges.py` and `case_random.py` choose random inputs and large cases by the edges of the C programs (with
`tests/trace/edges.c`), and `python_bin.py` lets `tests/replay` ask the Python gate.

## Commands (`tests/cases/command`)

| File | Lines | What it protects | | What becomes of it |
|---|---|---|---|---|
| `command_cases.py`, `command_world.py` | 554 | exit code, stdout, stderr, files and their modes, every call of git and ssh-keygen, with a stand-in and with the real ssh-keygen | N, R | done: `run` is `tests/replay` with `tests/cases/command`, whose cases hold the inputs too. `tests/command/steps` runs the programs, `ssh-keygen`, `git-calls` and `git-answers` there are the stand-ins in shell, and `tests/command/real_signer` signs again with the real ssh-keygen. `record` stays |
| `command_approvals.py`, `_baselines`, `_bundles`, `_checks`, `_frozen`, `_gitfacts`, `_judged`, `_mutants`, `_ratchet`, `_verdict`, `_verify` | 2,960 | the worlds and command lines | R | recorded |
| `command/probe.py` | 82 | the Python side of `tests/command/probe.c` | R | recorded |
| `command_fuzz.py`, `command_random*.py` | 759 | random worlds, compared with Python | R | recorded once: `RANDOM` in `command_cases.py` |
| `differences.py` | 67 | the rules that only the C has | N | cases of the replay, with an expectation that no Python wrote |

## Grade driver (`tests/grade*`, `driver/`)

These have no recordings: their world is made up, and what they expect is written down in them. They start now that #48 and #50 are merged.

| File | Lines | What it protects | | What becomes of it |
|---|---|---|---|---|
| `tests/grade/fake_buck2.py` | 312 | the stand-in for Buck2, with its faults | N | done: `tests/grade/buck2`, shell and `jq`. The Python tests passed with it in place of the Python one. It also unpacks every archive of the inputs and requires the keys of the plan that the rules read |
| `tests/grade_faults.py`, `tests/grade_runs.py` | 908 | no fault between the driver and Buck2, and nothing around a grade, ends as a wrong PASS | N | done: `tests/grade_faults`, `tests/grade_runs`, shell and TAP. Limits, signals and closed descriptors come from `prlimit`, `env` and the shell, so no C was needed |
| `judge_looks.py` | 119 | a look of a judge that fails does not count as "nothing there" | N | done: `tests/judge_looks`, with `tests/trace/sweep.c` for the 18,277 runs. Shell alone took twice as long |
| `grade_choices.py`, `grade_looks.py`, `lane_faults.py` | 568 | what the caller may choose, failed looks at files, the lane | N | done: `tests/grade_choices`, `tests/grade_looks` (with `tests/trace/failing.c`), `tests/lane_faults` |
| `driver/faults.py`, `driver/broken_tools.py` | 372 | faults on the real farm, by hand | N | shell. `faults.py` loses its part that needs a grade of the Python gate |
| `driver/stand_in.py`, `driver/commands.py` | 484 | the BXL script alone, and the words of the actions, against the Python gate | R | |

## The style check

`tools/style` takes the functions from `rigor-scan structure_scan`, so our own limits are measured as the gate measures a product's. Looked at first:

- **clang-tidy** has `readability-function-size`, `readability-braces-around-statements` and `readability-identifier-length`. It has no cyclomatic complexity, its
  identifier check leaves out members, functions and types, in C it finds only macros that are numbers (`modernize-macro-to-enum`), and nothing in it finds comments.
  We would need `rigor-scan` and the text rules beside it, and one more package in CI.
- **The gate's own measure** against `style_check.py`, for all 5,302 functions: the same lines, complexity and parameters, apart from two functions of `sha256_blocks.c`
  that exist twice. Statements are the same or more, because an `if` counts too (one function has one less). Levels of nesting are the same or less in all but those two:
  the old check took the braces of an initializer for a level.
- **What the text has to show** is in `tools/style.awk`: comments, directives, short names, braces, long lines and files. New there: a line that goes on in the next one,
  `_Pragma`, digraphs, trigraphs and `#if` are refused, because they could hide something from the other rules. The headers are measured as files of their own,
  and the check fails when `rigor-scan` writes too few results, an empty one, or finds fewer functions than there are bodies that open with `{` alone on a line.
- 840 changes of 14 kinds, planted one at a time into the real files: `style_check.py` finds 592 of them, and `tools/style` finds all of those and 21 more.
  `tools/style_test` plants 35 in a small tree. The old check had no test.
