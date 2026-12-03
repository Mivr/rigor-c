# driver: the graph engine as `buck2 bxl` commands

The design is `docs/driver.md`. This directory holds the BXL script: all 23 judges in three commands
(`first`, `later`, `witness`). The C driver that runs them is `grade/`.

```
export GATE=/path/to/c-rigor-gate/at/64b6e93 GATE_TREE=/new/directory    # and the pinned Buck2 at /usr/local/bin/buck2
gate/make_tree.sh "$GATE" "$GATE_TREE"
GATE=$GATE_TREE canary/pack --only control --keep             # leaves RUN/control/grade, a grade that passed
driver/commands check GRADE...                                # every action has the words it had with the Python tools
FARM=host:port driver/faults CONTROL_GRADE [CASE...]          # break one thing at a time: no answer may be accepted
driver/broken_tools "$GATE_TREE" [CASE...]                    # `rigor grade` with a tool that fails for one file or target: no grade may pass
```

Each prints TAP or a line of counts, and exits 0 when nothing is wrong. `commands` and `faults` write into the kept trees, so a tree must not be
used by two runs at once. `driver/commands.expected` holds the words of the Python side: `driver/commands record` wrote it once, with the
frozen gate's rules (`gate/patches/2-c-tools.patch` taken back), from the grades that its first line names.

The plan (`project//grade/inputs:plan.bzl`) names every file of `grade/inputs` in `inputs`, `plan.bzl` too. Most of them are optional for their
judge, which passes without them, so the script fails when the directory holds other files.

| File | What it does |
|---|---|
| `rules/grade.bxl` | the three commands |
| `rules/grade_open.bzl` | the plan and the inputs, and a judge as an action |
| `rules/grade_product.bzl` | loads the product's packages; the layout that `mutants` is planned from |
| `rules/grade_evidence.bzl` | builds with failures as values |
| `rules/grade_first.bzl`, `rules/grade_later.bzl` | which evidence each judge gets |
| `rules/grade_judge.sh` | runs one judge; fails when the judge did not judge, or an input archive is not the one the driver wrote |
| `../gate` | the gate these rules belong to: `make_tree.sh`, the patches against c-rigor-gate, and the files it adds |
| `commands`, `commands.expected`, `faults`, `broken_tools` | the tests above, against the farm |

Where the script differs from the Python:
- A package with a module `x` and a target named `x_structure` does not load, so the product fails. The Python takes it. `buckfiles` has to
  reserve the name.
- A `select` where a macro takes a plain value: the product counts as not loading. `buckfiles` refuses it too.
- A product package `gate-perf`, which the Python leaves out of every query, is graded like any other.
- A name so long that Buck2 cannot write a file (`File name too long`) ends like a farm failure: the event log has no command for either. The Python
  fails the product.
- A source file or a `names` key of a catalog that begins with `-`: the Python of the workers (3.12.3) takes it for an option, and the facts or the catalog
  fail. The C tools take it as 3.12.14 does, so such a product is judged like any other and can pass.
- A `deps` that names a program of the gate (`gate//native:...`, `project//grade/tools:...`): `buckfiles` and `symbols` refuse it, as any other label of the gate.
  The Python has no such targets, so there `build` fails too.

`stand_in.py` ran every kept grade of a pack again with the script alone and compared each judgement with the Python's. It needed the Python
gate, so it went with it; `canary/twice` and `tests/replay` compare the two gates now (tests/ledger.md). What it did not compare, so it proved
nothing about it:
- A gate without a result in the recorded grade (NOT_RUN). The C driver decides that.
- An internal error the Python raised before its judge: here the gate must have no judgement or end with exit 2.
- Which gates `later` and `witness` judge, the scope of the witness, and the text of `gate-perf`, `gate-mutants` and `gate-oracle`: they come
  from the record. The layout that `gate-mutants` is written from is compared.
- `seconds`, `executed_actions`, `cached_actions` and `stderr_tail`.
- The metadata `baseline`, `package_sha256` and `table`, which the C driver adds after the judge.
- The driver's metadata of a result that says there was nothing to do (`no-fuzz-targets`, `no-sim-targets`, `not-applicable`).
- The gates `clone`, `assemble` and `toolchain`, and the verdict.
