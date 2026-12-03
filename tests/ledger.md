# The Python of rigor-c, and what becomes of it

Point 3 of "Deleting it" in `docs/parity.md`. `main` at 24dd6c20 had 82 Python files with 19,586 lines. Now 3 are left, with 1,514 lines: the three files of the judges'
recorder that `tests/grade_runs.py` imported (`differential_oracle.py`, `differential_fuzz.py`, `differential_facts.py`), which go next. Everything else is done: `docs/parity.md` says what became of it. `tools/no_python` fails when Python comes back,
apart from the lines of `tools/no_python.txt`, and each of those goes with its file.

- **N, has a new form.** The old program is deleted in the PR that brings the new one.
- **R, a recorder.** It made cases and had the Python gate say what is right. Its recorded cases stay.

## What runs today

| Where | What | Time, with other work on the machine |
|---|---|---|
| CI, both jobs | `tools/test.sh`: 9 test programs in C, the shell and perl programs of `tests/`, no Python, and `oracle/trace_test` in a release build | 169 and 190 s with 3 jobs (#64) |
| | `tests/grade_faults` 118, `tests/grade_runs` 34, `tests/grade_choices` 26, `tests/lane_faults` 45 and `tests/grade_looks` 6 cases with the stand-in `tests/grade/buck2` (were the same `.py`, 205 cases), `grade_looks` in a release build | 82 s with 3 jobs, 31 s of it the two cases that wait for a process that stays (was 100 s with 4 threads) |
| CI, `scripts` | `tools/no_python` and its red tests | 1 s |
| The farm, by hand | `driver/faults` 70 cases, `driver/broken_tools` 9 grades and `driver/commands` with 2,715 actions and 2,004 files of arguments of 12 canaries (`driver/README.md`; were `driver/*.py`) | 177 s, 53 s and 51 s |

## Grade driver (`tests/grade*`, `driver/`)

These have no recordings: their world is made up, and what they expect is written down in them. They start now that #48 and #50 are merged.

| File | Lines | What it protects | | What becomes of it |
|---|---|---|---|---|
| `tests/grade/fake_buck2.py` | 312 | the stand-in for Buck2, with its faults | N | done: `tests/grade/buck2`, shell and `jq`. The Python tests passed with it in place of the Python one. It also unpacks every archive of the inputs and requires the keys of the plan that the rules read |
| `tests/grade_faults.py`, `tests/grade_runs.py` | 908 | no fault between the driver and Buck2, and nothing around a grade, ends as a wrong PASS | N | done: `tests/grade_faults`, `tests/grade_runs`, shell and TAP. Limits, signals and closed descriptors come from `prlimit`, `env` and the shell, so no C was needed |
| `judge_looks.py` | 119 | a look of a judge that fails does not count as "nothing there" | N | done: `tests/judge_looks`, with `tests/trace/sweep.c` for the 18,277 runs. Shell alone took twice as long |
| `grade_choices.py`, `grade_looks.py`, `lane_faults.py` | 568 | what the caller may choose, failed looks at files, the lane | N | done: `tests/grade_choices`, `tests/grade_looks` (with `tests/trace/failing.c`), `tests/lane_faults` |
| `driver/faults.py`, `driver/broken_tools.py` | 372 | faults on the real farm, by hand | N | done: `driver/faults` and `driver/broken_tools`, shell. `faults` starts from a grade that the C driver kept, not from one of the Python gate, and has every case of `faults.py` and the cut input archives |
| `driver/stand_in.py`, `driver/commands.py` | 484 | the BXL script alone, and the words of the actions, against the Python gate | R | `commands.py` is done: `driver/commands` compares with `driver/commands.expected`, the words taken once with the frozen rules (the script that took them is in the pull request that added it, #69, and in its review). `stand_in.py` is gone: it imported the Python gate's `rigor_lib` to plan what the C driver now decides, and `canary/twice` and `tests/replay` compare the two gates |
