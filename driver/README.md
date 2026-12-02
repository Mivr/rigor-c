# driver: the graph engine as one `buck2 bxl` command

The Python graph engine (`graph_*.py` in c-rigor-gate) runs a query, plans in Python and runs several builds. It parses build reports and
event logs to learn what failed. [BXL](https://buck2.build/docs/bxl/) is Buck2's own script language. A script can load, configure, analyse
and build with failures as values, and declare the judges' actions in the same command. `grade.bxl` does this for 10 gates: `build`,
`tests-release`, `tests-san`, `tests-msan`, `tests-tsan`, `structure`, `mode-divergence`, `applicability`, `semantic-suppressions` and `symbols`.

This is a prototype that runs over the tree a Python grade left behind. Whether the driver is built this way is the owner's decision.

```
export BUCK2=/path/to/the/pinned/buck2 RIGOR_BINARY=/path/to/a/static/rigor
driver/grade_tree.sh GRADE_DIR > out.json                # the judgements of one tree (GRADE_DIR holds tree/, inputs/ and results/)
python3 -I driver/compare.py GRADE_DIR out.json          # against the Python engine's results
JOBS=3 driver/pack.sh KEPT_PACK                          # both, for every canary of a kept pack
```

| File | What it does |
|---|---|
| `grade.bxl` | the command |
| `rules.patch` | two changes to c-rigor-gate's rules: the structure facts of a module become a target beside it, `<name>_structure`, instead of a package that Python writes |
| `grade_tree.sh` | puts the policy, the approvals and the judge binary into the tree as files Buck2 tracks, and runs the command |
| `compare.py`, `pack.sh` | the comparison. They go when the Python goes |

## What a real driver must add
- The judges of `fuzz`, `sim`, `oracle`, `perf`, `mutants`, `witness-tests` and `mutants-witness`, and the gates that read only the driver's inputs.
- The clone, the assembly of the tree, the toolchain check, the baselines and the verdict. BXL cannot do these.
- `_structure` in the reserved target names of `buckfiles`.
- A way to tell a short failure of the remote execution service from a failure of the product. Both arrive as an error text here. When the service is down for
  good, the judges cannot run either and the command exits 2.
- A judge that has no entry in `judged` counts as NOT_RUN, never as passed.

A judge must get every file it reads as a declared input. `structure` reads `ram-budget.toml` beside the policy. When the file was not
declared, it was not there, and the judge passed a product over its budget (canary `ram-over-budget`). The script now declares it. It would be
safer if the C judge took the budget as a role of its manifest and refused to run without it.
