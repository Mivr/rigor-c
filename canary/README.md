# canary: the canary pack with `prove`, `jq` and shell

These scripts replace 2,612 lines of Python at c-rigor-gate 64b6e93. `ledger.md` says for each feature of the Python what became of it, and lists
the places in the gate that call Python today. `prove` is part of Perl. It runs the canaries in parallel and reports them. `jq` reads and compares JSON.

```
GATE=/path/to/c-rigor-gate canary/pack                         # every canary; --jobs N, --keep, --only ID, --select FILE, ... as in runner.py
GATE=/path/to/c-rigor-gate canary/pack --root tripwires        # the tripwires, one of them --uncached, another one each day
canary/twice OLD_GATE NEW_GATE                                 # two gates: both packs are right, and every result file and verdict is equal
GATE=/path/to/c-rigor-gate canary/twice inprocess graph        # two engines of one gate
canary/compare OLD_PACK NEW_PACK                               # two packs that `pack --keep` left, made with the same TMPDIR
canary/record RUN/ID/grade oracle/judges/CASE GATE...          # a golden case of these judges from a kept grade
canary/test                                                    # what must turn a pack red does. Needs no farm
```

`GATE` is a checkout of the gate, and `canary/pack` runs its `gate/rigor`. That file is a Python program in the Python gate and a C program in the new
one, and nothing else here knows the difference. `RIGOR` names another command.

| File | What it does |
|---|---|
| `pack` | reads the options, runs `one` for each canary under `prove`, and counts what each canary said |
| `plan.jq` | which canaries, in which order, and which one is graded `--uncached`. Refuses a pack or a selection that leaves something out |
| `one` | builds the repository of one canary, grades it, and says whether the verdict is what `expect.json` says |
| `judge.jq` | the reasons a verdict is not what it should be |
| `historical` | the repository of a canary with a `pin.toml`. Refuses a patch that is not the reverse of changes of the fix commit |
| `compare`, `results.jq` | `diff -r` of two packs after making equal what differs between any two runs |
| `twice` | two packs and `compare` |
| `record` | the golden cases of the judges |
| `decoupling_baseline.jq` | the baseline of the gate `decoupling` from a grade's result |
| `test`, `test_rigor` | the red tests, with a stand-in for `rigor` |

## Why a broken script cannot say ok
- `one` writes `ok` into `outcomes/ID` in its last lines, and only when nothing gave a reason against it. A crash, a kill, or an exit before the end leaves a
  miss or no file.
- `pack` counts these files itself. It is green only when `prove` exits 0 **and** every canary it chose said `ok` (or is declared pending). A `prove` that fails,
  is missing, runs nothing or drops a canary is red.
- `judge.jq` ends with the line `judged`. A `jq` that fails or says nothing is red, not free of reasons.
- The search for daemons left in the grading tree must find its own process. If it does not, the search is broken and the canary is red.
- A verdict must be whole: the gates of `gate/order.txt` in their order, each with a known status, and for each gate that ran a result file with the same status.
  `runner.py` did not check this.

`canary/test` injects each of these faults and checks that the pack turns red for that reason.

## What the host needs
bash 4.4 or newer, coreutils, diffutils, findutils, git, `ssh-keygen`, `jq` 1.7 and Perl with `prove` (package `perl` in Debian). The Python runner
needed the first six and Python. The farm validator's image needs `jq` and `perl`.
