# Parity with the Python gate, and deleting it

Owner decision, 2026-12-02: work on the Python gate has stopped. All effort goes to this port, and the Python is deleted
as soon as the C version reaches parity.

The Python is frozen at c-rigor-gate commit `64b6e93`, about 37,000 lines plus 43,000 lines of unit tests. Nothing
merges to it any more, so every recording and comparison uses that commit. `oracle/GATE_COMMIT` names it since
2026-12-02, when all 23 judges were merged.

## What parity means
All of these hold, on one commit, with the output of each run kept:
1. **Nothing is left over.** Every Python file at the frozen commit is in the ledger below as ported, or as dropped with
   a reason the owner can read.
2. **Same bytes.** Every judge, fact scanner, generator and command gives the same output and exit code as Python on the
   golden cases and the recorded edge cases.
3. **Same verdicts.** The whole canary pack, the tripwires and every selftest that `tools/validate.sh` runs pass with the
   C gate. `pack_compare` finds the pack's results equal to the Python gate's.
4. **No Python needed.** Point 3 is run with no `python3` on the farm workers or the host. A missed call then fails
   loudly. The farm runs each action in a pinned worker image, so this needs a worker image without Python.
5. **At least as fast.** No grade is slower than under the Python graph engine: 4.5 to 4.9 s for a warm grade, 405 s for
   the pack.

A difference from Python that is accepted on purpose is written down in the README, and no canary may depend on it.

## Deleting it
1. The C sources move into c-rigor-gate, and its Buck2 rules call the C binaries, built from source by the pinned
   toolchain.
2. One PR deletes every Python file of the gate, its unit tests included. The commit before it is tagged.
3. The test harness here (`oracle/run.py`, `tests/*.py`, `tools/*.py`, `driver/*.py`) is Python too. The recorders go with the
   gate they record from. What replays the cases becomes C or shell (`tests/ledger.md`).
4. Products pin a gate commit, so they keep working and move when they bump the pin.
5. Only after the deletion do the behaviours copied from Python on purpose get fixed: c-rigor-gate #421, #422, #424 and #426.

## Ledger
Lines are code lines at the frozen commit, unit tests excluded. "Own directory" is where the C goes.

| Area | Python | Lines | Own directory | State |
|---|---|---|---|---|
| Judges and the readers they use | `*_judge.py`, `fuzz_gate`, `jsonio`, `facts_*`, `approvals`, `buckfiles`, ... | about 10,500 | `src/` | merged, 23 of 23 gates (#3 to #13, #15 to #17, #21, #31, #32, #38) |
| Fact scanners, run as build actions | `cscan`, `structure_scan`, `facts_modes`, `facts_inert`, `third_party/tp_facts` | about 4,100 | `scan/` | merged (#24 to #28) |
| Generators and mutation, run as build actions | `bin2c`, `enum2c`, `po2c`, `sim_merge`, `mutate/gen`, `mutate/tool` | about 2,400 | `generate/`, `mutate/` | merged (#18 to #20, #23) |
| Verdict and signing commands | `verdict`, `verdict_inputs`, `baselines`, `approve`, `ratchet`, `ledger`, `verify`, `gitfacts`, ... | about 3,500 | `command/` | merged (#29, #30, #33, #34, #36, #40, #42): `approve`, `countersign`, `approvals resolve`, `baseline`, `ratchet`, `verdict`, `verify`, `gitfacts`, the standalone checks `facts`, `buckfiles`, `structure`, `suppressions`, `policy-check`, `guards`, `fuzz`, `mutants`, `sim`, `oracle`, and the snapshots of the grade's inputs and bundles. What is dropped is listed below |
| Grade driver, graph engine only | `grade*`, `graph_*`, `cells`, `product_layout`, `profiles`, `toolchain_verify`, ... | about 6,000 | `driver/`, `grade/`, `gate/` | the judges run through one BXL script (#45), on a gate tree whose rules call the C tools (#46). In review: `rigor grade` (#47, #48) and `rigor lane-mutants` (#50) |
| Agent trajectory check | `trajectory*`, with their fixtures and `trajectory_real.sh` | 6,181 | none | dropped (owner, 2026-12-02): it audits how an agent behaved, by hand, and no grade, canary or farm job runs it |
| Android, toolchain and third-party helpers | `rules/*.py`, `toolchains/*.py`, `third_party/extract.py`, `third_party/tls_peer/*.py`, `wasm_exports` | about 1,700 | `package/` | merged (#37): shell, Starlark and the pinned tools. `package/install` puts them into an unchanged tree of `64b6e93`, before the patches of `gate/` |
| Canary runner, witness and perf tools | `canaries/*.py`, `gate/tools/*.py`, `tools/sim`, `tools/lanes` | about 2,500 | `canary/` | merged (#39): `prove`, `jq` and shell. `canary/ledger.md` has each feature and what is left |
| The edit scripts of the canaries | here-documents in 29 `canaries/*/edit.sh` | about 300 | `gate/patches/3-canaries.patch`, `gate/files/canaries/` | merged (#54): `git apply` behind a check that the text is there once, and coreutils |
| The selftests | `selftest/*.sh`, `tools/validate.sh` | about 1,800 | `gate/patches/4-selftests.patch`, `5-selftests-driver.patch`, `gate/files/selftest/` | merged (#55, the driver group in #56): `jq` and shell. Left for the Python's end: `gate.sh`, `rigor_py.sh`, `grade_engine.sh` |
| Development helpers | `tools/pydeps.py`, `tools/agents`, `tools/backlog_fold.py`, `tools/affected*.py`, ... | about 1,500 | none | decide per file: most exist only to manage the Python |

Commands of the frozen gate that are not ported, because neither the graph engine, the canaries, the selftests nor a
documented step for people uses them:

| Command | Evidence at `64b6e93` |
|---|---|
| `contract` | Only unit tests run it. The grade judges with `judge contract`, the same check, ported. |
| `tests` | Only unit tests run it. The grade judges with `judge tests-*` and `judge witness-tests`. |
| `ledger append`, `ledger verify`, `ledger claims`; `--ledger` and `--signer-roles` of the commands that read approvals | `docs/trust.md`: "No existing gate calls them: nothing changes in any grade". `docs/gate.md`: "no gate passes it yet". The repository has no ledger, and the shipped `gate/signer_roles.toml` gives its one signer every kind, which is the rule without the file. Only unit tests run them. |

The graph engine is the only engine ported. The in-process engine exists to check the graph engine against, and goes
with the Python.

Order: the judges, the scanners and the generators do not depend on each other and run in parallel. The verdict and
signing commands come next, then the driver, which calls all of them, then the canary runner. The trajectory check is
not ported.
