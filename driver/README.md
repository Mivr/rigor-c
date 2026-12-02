# driver: the graph engine as `buck2 bxl` commands

The design is `docs/driver.md`. This directory holds its first part: all 23 judges through one BXL script, in three commands
(`first`, `later`, `witness`), on trees that a Python grade left behind. The C driver does not exist yet. `stand_in.py` plays its part and takes
the driver's decisions from the recorded grade.

```
export BUCK2=/path/to/the/pinned/buck2 RIGOR_BINARY=/path/to/a/static/rigor GATE=/path/to/c-rigor-gate/at/64b6e93
JOBS=5 python3 -I -B driver/stand_in.py KEPT_PACK [CANARY...]     # run every kept grade again, compare every judgement with Python's
FARM=host:port python3 -B driver/faults.py CONTROL_GRADE          # break one thing at a time: no answer may be accepted
```

Both write into the kept trees, so a tree must not be used by two runs at once.

| File | What it does |
|---|---|
| `rules/grade.bxl` | the three commands |
| `rules/grade_open.bzl` | the plan and the inputs, and a judge as an action |
| `rules/grade_product.bzl` | loads the product's packages; the layout that `mutants` is planned from |
| `rules/grade_evidence.bzl` | builds with failures as values |
| `rules/grade_first.bzl`, `rules/grade_later.bzl` | which evidence each judge gets |
| `rules/grade_judge.sh` | runs one judge; fails when the judge did not judge |
| `rules.patch` | the changes to c-rigor-gate's own rules: the structure facts of a module are a target beside it, `<name>_structure` |
| `stand_in.py`, `faults.py` | Python, and go with the Python |

What `stand_in.py` does not compare, so it proves nothing about it:
- A gate without a result in the recorded grade (NOT_RUN). The C driver decides that.
- `seconds`, `executed_actions`, `cached_actions` and `stderr_tail`.
- The metadata `baseline`, `package_sha256` and `table`, which the C driver adds after the judge.
- The driver's metadata of a result that says there was nothing to do (`no-fuzz-targets`, `no-sim-targets`, `not-applicable`).
- The gates `clone`, `assemble` and `toolchain`, and the verdict.
