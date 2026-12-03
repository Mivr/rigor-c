# The Python of rigor-c, and what becomes of it

Point 3 of "Deleting it" in `docs/parity.md`. `main` at 8038ebe1 has 81 Python files with 19,208 lines, and #50 adds about 130. Every program that runs in CI or
by hand today is in one of the tables below.

- **R, a recorder.** It makes cases and has the Python gate say what is right. It stays while that gate exists and is deleted with it. Its recorded cases stay.
- **N, has a new form.** The old program is deleted in the PR that brings the new one.
- **D, deleted** without a new form, with the reason.

## What runs today

| Where | What | Time, with other work on the machine |
|---|---|---|
| CI, both jobs | `tools/test.sh`: 7 test programs in C, 12 Python programs, and `oracle/trace_test` in a release build | 102 s of `test.sh`, measured before #48 |
| | the test programs in C | 1.7 s |
| | `differential.py` 3,582 judge cases; `oracle/run.py` 65 golden cases, twice | 7.5 s; 0.4 s |
| | `tool_cases.py` 1,959 runs of the generators and the mutation tool | 11.8 s |
| | `command_cases.py` 2,468 runs of the commands; `differences.py` 10 cases | 22 s |
| | `grade_faults.py` 82 and `grade_runs.py` 30 grades with a stand-in for Buck2 | 38.5 s |
| | `scan/replay.py` 625 runs, `scan/probe.py` 3,142 answers of the scanners | 20.7 s |
| CI, both jobs | `tools/style` (was `tools/style_check.py`) | 16 s with 3 jobs (was 1 s) |
| The farm, by hand | `//tests/...` and `//oracle:report`: the same programs as Buck2 actions | |
| The farm, by hand | `driver/*.py` (`driver/README.md`) | |
| By hand, with the gate at `64b6e93` | the recorders and the random comparisons | |

## How the replays will work

One shell script runs the recorded cases of every group, and git stores and compares them:

- The cases of a group are one `git fast-export` stream with two commits: what is there before, and what is there afterwards (exit code, stdout, stderr, every file).
- The script imports the stream into a scratch repository, checks out the first commit, runs each case's `run` (a line of shell) in its directory, replaces the names
  that differ from run to run, and is green when `git diff` finds nothing against the second commit.
- A new expectation is accepted by writing the stream again. It is text, so a review sees the changed lines.
- The recorders use the same script with the Python gate in place of the C program. So there is one replay, and it is the one that was used to record.

Tried on the judges' cases: 50,273 files (14.6 MB, 204 MB on the disk) are one file of 8.3 MB. Writing them out takes 1.5 s, running all 3,582 takes 1.4 s with 3 jobs,
comparing takes 0.7 s. Whether fewer cases reach the same edges and messages is measured in the PR of each group.

Random comparisons have no recordings. Each group's PR runs them once more and records the inputs that reach an edge or a message which the recorded cases do not.

## Tools (`tools/`)

| File | Lines | What it protects | | What becomes of it |
|---|---|---|---|---|
| `style_check.py` | 149 | the style bar of our C | N | `tools/style`, `tools/style.awk`, this PR. See below |
| `unicode_tables.py`, `unicode_classes.py`, `unicode_printable.py`, `py_names.py` | 408 | write the tables of Unicode 15.0.0 in `src/` and `scan/` from CPython | D | With the judges. The tables are data that stays. `tests/unicode_vectors.txt` holds the answer for every code point for most of them, and gets the rest. How to check them against perl's Unicode 15.0.0 goes here |
| `entropy_floors.py` | 43 | writes `src/entropy_floors.c` from the gate | D | With the judges, after the values near each floor are among the recorded cases |

## Judges (`tests/cases`, `oracle/judges`)

| File | Lines | What it protects | | What becomes of it |
|---|---|---|---|---|
| `oracle/run.py` | 200 | the golden cases of the gate, also in a hostile environment, and that no gate of `IMPLEMENTED` refuses | N | shell. `oracle/trace_test` runs the same cases and stays |
| `oracle/pack_compare.py` | 212 | a copy of the gate's comparison of two packs | D | With the judges: `canary/compare` does it since #39. `oracle/refresh.sh` no longer copies it |
| `differential.py` | 427 | exit code, stdout, internal error and result of every case | N, R | `run` becomes the replay. The cases and `record` stay until the deletion |
| `differential_*.py` (15 files) | 5,837 | the inputs of those cases | R | |

## The readers (`tests/*_vectors.txt`)

The tests that read these files are C already (`tests/*_test.c`). `json_vectors.py`, `toml_vectors.py`, `regex_vectors.py`, `pyparse_vectors.py`, `pyparse_dump.py`,
`pyint_vectors.py` and `unicode_vectors.py` (1,448 lines) wrote them from CPython: **R**. The files take 15 MB, 6 of them for `regex`.
With the judges it is measured how much of that is needed.

## Generators and the mutation tool (`tests/tool_cases`)

| File | Lines | What it protects | | What becomes of it |
|---|---|---|---|---|
| `tool_cases.py` | 212 | arguments, exit code, stdout, stderr, written files, what is left behind, and what a child inherits | N, R | `run` becomes the replay |
| `tool_written.py`, `tool_written_mutate.py`, `tool_harvest.py`, `tool_harvest_mutate.py` | 892 | the inputs, written here or taken from the gate's unit tests | R | |
| `tool_fuzz.py`, `tool_fuzz_inputs.py`, `tool_fuzz_mutate.py` | 524 | random inputs, compared with Python | R | recorded once, as said above |

## Scanners (`tests/scan`)

| File | Lines | What it protects | | What becomes of it |
|---|---|---|---|---|
| `replay.py`, `sandbox.py`, `store.py` | 359 | whole runs, with the recorded answers of clang and llvm-nm | N, R | the replay, and a stand-in for the two programs in shell |
| `probe.py` | 120 | single functions, through `probe.c` | N, R | a test program in C that reads recorded lines, like `tests/*_test.c` |
| `probe_requests.py`, `harvest.py`, `written.py`, `trees.py` | 619 | the inputs | R | |
| `actions.py` | 285 | captured actions of the farm, run again with the real tools | R | its chosen cases are among the recordings |
| `fuzz.py`, `fuzz_objects.py`, `fuzz_trees.py` | 666 | random inputs, compared with Python | R | recorded once |

## Commands (`tests/command_cases`)

| File | Lines | What it protects | | What becomes of it |
|---|---|---|---|---|
| `command_cases.py`, `command_world.py` | 562 | exit code, stdout, stderr, files and their modes, every call of git and ssh-keygen, with a stand-in and with the real ssh-keygen | N, R | the replay, a stand-in for `ssh-keygen` in shell, and a step that signs again with the real one. The recordings hold only what is expected today, so the inputs are recorded too |
| `command_approvals.py`, `_baselines`, `_bundles`, `_checks`, `_frozen`, `_gitfacts`, `_judged`, `_mutants`, `_ratchet`, `_verdict`, `_verify` | 2,960 | the worlds and command lines | R | |
| `command/probe.py` | 82 | the Python side of `tests/command/probe.c` | R | |
| `command_fuzz.py`, `command_random*.py` | 759 | random worlds, compared with Python | R | recorded once |
| `differences.py` | 67 | the rules that only the C has | N | cases of the replay, with an expectation that no Python wrote |

## Grade driver (`tests/grade*`, `driver/`)

These have no recordings: their world is made up, and what they expect is written down in them. They start after #50 is merged.

| File | Lines | What it protects | | What becomes of it |
|---|---|---|---|---|
| `tests/grade/fake_buck2.py` | 281 | the stand-in for Buck2, with its faults | N | shell and `jq`, like `canary/test_rigor` |
| `tests/grade_faults.py`, `tests/grade_runs.py` | 883 | no fault between the driver and Buck2, and nothing around a grade, ends as a wrong PASS | N | shell and TAP. C only for what shell cannot do (limits, signals at a time, a descriptor that is closed) |
| `grade_choices.py`, `grade_looks.py`, `judge_looks.py`, `lane_faults.py` (#50) | 365, and #50's | what the caller may choose, failed looks at files, the lane | N | the same |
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
