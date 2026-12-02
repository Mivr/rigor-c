# canary: the canary pack with `prove`, `jq` and shell

A proposal to write this instead of porting `canaries/runner.py` (720 lines), `tools/hist_canary.py verify` (469) and `tools/pack_compare.py` (212)
of c-rigor-gate. `prove` (part of Perl) runs the canaries in parallel, orders them and reports. `jq` compares JSON.

```
export TMPDIR=/some/scratch RIGOR="python3 -I -B /path/to/c-rigor-gate/gate/rigor"
canary/coverage canaries gate/order.txt                                   # every gate is the expected failure of some canary
UNCACHED=weak-test prove -j 4 --timer --exec canary/one canaries/*/expect.json
prove --exec canary/one canaries/nolint/expect.json                       # one of them
canary/compare OLD NEW                                                    # two packs kept with KEEP=1 have the same results (see below)
```

| File | What it does |
|---|---|
| `one` | builds the canary's repository, grades it and prints one TAP result with its reasons |
| `judge.jq` | the reasons a verdict is not what `expect.json` says: failing gates with their rules, NOT_RUN gates, exit code, overall |
| `historical` | the repository of a canary with a `pin.toml`; refuses a patch that is not the reverse of changes of the fix commit |
| `coverage` | refuses a pack in which some gate is never the expected failure |
| `compare`, `results.jq` | `diff -r` of two kept packs, one file per grade, after making equal what differs between any two runs |

`RIGOR` is the gate's command, so the same runner serves the Python gate and the C one. Other variables: `TIER`, `ENGINE`, `UNCACHED` (the canary graded
`--uncached`), `KEEP=1`, `HISTORICAL_REPOS` (a directory of the repositories that `pin.toml` names).

`prove --state=slow,save` starts the slowest canary of the last run first. Run the controls before the rest when the action cache is cold.

`compare` wants one directory per canary. `one` adds six characters to the name of each, so rename them first:
`for d in canary-*; do n=${d#canary-}; mv "$d" "../kept/${n%.*}"; done`.

Not here: `hist_canary.py show` and `make` (authoring a historical canary), `--select` (give `prove` the files), the rotation of the uncached tripwire,
and the meter. `systemd-run --user --wait --pipe CMD` prints CPU time with that of detached daemons and the memory peak. `buck2 log summary`,
`what-ran` and `critical-path` read the event logs.
