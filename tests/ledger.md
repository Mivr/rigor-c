# The Python of rigor-c, and what becomes of it

Point 3 of "Deleting it" in `docs/parity.md`. `main` at 24dd6c20 had 82 Python files with 19,586 lines. Now 13 are left, with 4,245 lines: the tests of the
grade driver below, and the three files of the judges' recorder that `tests/grade_runs.py` imports (`differential_oracle.py`, `differential_fuzz.py`,
`differential_facts.py`), which go with it. Everything else is done: `docs/parity.md` says what became of it. `tools/no_python` fails when Python comes back,
apart from the lines of `tools/no_python.txt`, and each of those goes with its file.

- **N, has a new form.** The old program is deleted in the PR that brings the new one.
- **R, a recorder.** It made cases and had the Python gate say what is right. Its recorded cases stay.

## What runs today

| Where | What | Time, with other work on the machine |
|---|---|---|
| CI, both jobs | `tools/test.sh`: 9 test programs in C, the shell and perl programs of `tests/`, the 5 Python programs below, and `oracle/trace_test` in a release build | 169 and 190 s with 3 jobs (#64) |
| | `grade_faults.py` 82 and `grade_runs.py` 30 grades with a stand-in for Buck2, `grade_choices.py`, `lane_faults.py`, and `grade_looks.py` in a release build | 38.5 s for the first two |
| CI, `scripts` | `tools/no_python` and its red tests | 1 s |
| The farm, by hand | `driver/faults` 70 cases, `driver/broken_tools` 9 grades and `driver/commands` with 2,715 actions of 12 canaries (`driver/README.md`; were `driver/*.py`) | 151 s, 45 s and 34 s |

## Grade driver (`tests/grade*`, `driver/`)

These have no recordings: their world is made up, and what they expect is written down in them. They start now that #48 and #50 are merged.

| File | Lines | What it protects | | What becomes of it |
|---|---|---|---|---|
| `tests/grade/fake_buck2.py` | 312 | the stand-in for Buck2, with its faults | N | shell and `jq`, like `canary/test_rigor` |
| `tests/grade_faults.py`, `tests/grade_runs.py` | 908 | no fault between the driver and Buck2, and nothing around a grade, ends as a wrong PASS | N | shell and TAP. C only for what shell cannot do (limits, signals at a time, a descriptor that is closed) |
| `judge_looks.py` | 119 | a look of a judge that fails does not count as "nothing there" | N | done: `tests/judge_looks`, with `tests/trace/sweep.c` for the 18,277 runs. Shell alone took twice as long |
| `grade_choices.py`, `grade_looks.py`, `lane_faults.py` | 568 | what the caller may choose, failed looks at files, the lane | N | the same |
| `driver/faults.py`, `driver/broken_tools.py` | 372 | faults on the real farm, by hand | N | done: `driver/faults` and `driver/broken_tools`, shell. `faults` starts from a grade that the C driver kept, not from one of the Python gate, and has every case of `faults.py` and the cut input archives |
| `driver/stand_in.py`, `driver/commands.py` | 484 | the BXL script alone, and the words of the actions, against the Python gate | R | `commands.py` is done: `driver/commands` compares with `driver/commands.expected`, the words taken once with the frozen rules (the script that took them is in the pull request that added it). `stand_in.py` is gone: it imported the Python gate's `rigor_lib` to plan what the C driver now decides, and `canary/twice` and `tests/replay` compare the two gates |
