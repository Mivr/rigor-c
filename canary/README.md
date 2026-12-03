# canary: the canary pack with `prove`, `jq` and shell

These scripts replace 2,612 lines of Python at c-rigor-gate 64b6e93. `ledger.md` says for each feature of the Python what became of it, and lists
the places in the gate that call Python today. `prove` is part of Perl. It runs the canaries in parallel and reports them. `jq` reads and compares JSON.

```
GATE=/path/to/c-rigor-gate canary/pack                         # every canary; --jobs N, --keep, --only ID, --select FILE, ... as in runner.py
GATE=/path/to/c-rigor-gate canary/pack --root tripwires        # the tripwires, one of them --uncached, another one each day
canary/twice OLD_GATE NEW_GATE                                 # two gates: both packs are right, and every result file and verdict is equal
GATE=/path/to/c-rigor-gate canary/twice inprocess graph        # two engines of one gate
canary/twice --accepted canary/accepted OLD_GATE NEW_GATE      # the same, when the gates' own files differ in the listed fields
canary/compare OLD_PACK NEW_PACK                               # two packs that `pack --keep` left, made with the same TMPDIR
canary/record RUN/ID/grade oracle/judges/CASE GATE...          # a golden case of these judges from a kept grade
canary/test                                                    # what must turn a pack red does. Needs no farm
```

`GATE` is a checkout of the gate, and `canary/pack` runs its `gate/rigor`. That file is a Python program in the Python gate and a C program in the new
one, and nothing else here knows the difference. `RIGOR` names another command for one `pack`. `twice` ignores it when it grades two gates.

| File | What it does |
|---|---|
| `pack` | reads the options, runs `one` for each canary under `prove`, and counts what each canary said |
| `plan.jq` | which canaries, in which order, and which one is graded `--uncached`. Refuses a pack or a selection that leaves something out |
| `one` | builds the repository of one canary, grades it, and says whether the verdict is what `expect.json` says |
| `judge.jq` | the reasons a verdict is not what it should be |
| `historical` | the repository of a canary with a `pin.toml`. Refuses a patch that is not the reverse of changes of the fix commit |
| `compare`, `results.jq` | `diff -r` of two packs after making equal what differs between any two runs |
| `twice` | two packs and `compare` |
| `accepted`, `gate_hashes` | the fields that may differ between two gates, and the value each must have on each side |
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
  It must name the commits, the gate and the tier that were asked for, and be canonical JSON byte for byte, so no key is there twice, with the right `core_sha256`.
- The canary that is graded `--uncached` must have run actions, and none may have come from the cache. The gate only says so itself: the verdict's `uncached`
  is the option it got, so the action counts of its builds are read.
- An `expect.json` must expect something. `plan.jq` refuses one that is empty in any part, names a key twice, or has a key that would be ignored.

`runner.py` checked none of the last three.

`canary/test` injects each of these faults and checks that the pack turns red for that reason.

A signal to `pack` or `twice` goes on to every grade. They end with 2 when the grades have stopped their daemons and are gone, so the next run starts alone. After SIGKILL the
grades go on.

## What `compare` does not see
The time, the action counts and Buck2's stderr in `metadata` (only that they are there), the name of the scratch directory, the gate's own files in the manifest of
`assemble`, `core_sha256`, and the commit ids, which become their names. `one` has checked the commits and the digest. Everything else in the result
files and verdicts counts, byte for byte. What the grade prints and its other files (`judges/`, `facts/`, ...) are not compared.

## Fields that may differ between two gates
A verdict holds a hash of the `.buckconfig` that the gate generates. The gate with the C driver writes two more lines there, so the hash is another one. `--accepted FILE` names such fields by their
full path, one in a line with the reason. Without it every difference is red. `compare` does not skip a listed field: each side must have the value that `gate_hashes` computes from
that side's gate commit, in every grade, and the two values must differ. `gate_hashes` writes the `.buckconfig` itself. It does not read the one of a grade.

The same holds for `toolchains/BUCK` and the six manifests of the toolchain, which `package/` changes. An uncached grade lists the hashes of the manifests, and the verdict has
the digest of that finding. `gate_hashes` computes the digest from that side's list, and a list in another order or with one more entry is red.

A grade that ends before a tree is assembled has null in these fields. That is right only when `assemble` is NOT_RUN in both verdicts and there is no manifest. The line `unassembled N` in the
file says how many such grades the pack has, and any other number is red.

## What the host needs
bash 4.4 or newer, coreutils, diffutils, findutils, git, `ssh-keygen`, `jq` 1.7 and Perl with `prove` (package `perl` in Debian). The Python runner
needed the first six and Python. The farm validator's image needs `jq` and `perl`.
