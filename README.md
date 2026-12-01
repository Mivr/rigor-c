# rigor-c

A C rewrite of the judges of [c-rigor-gate](https://github.com/Mivr/c-rigor-gate) (`rigor judge GATE --inputs
MANIFEST --out RESULT`), one gate at a time, byte for byte against the Python gate's golden cases (`oracle/`).
Implemented: `build`, `contract`, `semantic-suppressions`, `symbols`, `layering`, `tests-stub`, `tests-release`,
`tests-san`, `tests-msan`, `tests-tsan`, `mode-divergence`, `buckfiles`, `suppressions`. A gate that is not implemented yet exits 3 and leaves no
result file (a stale one is removed): judge it with the Python gate.

- Build on the RE farm with the pinned LLVM 19 and sysroot: `buck2 build //src:rigor` (`--target-platforms
  toolchains//:linux_san` for ASan/UBSan). Without the farm: `buck2 build --config-file .buckconfig.local-exec ...`,
  or `tools/cc_build.sh [release|san] OUT_DIR` with any C17 compiler (what CI does).
- Test: `tools/test.sh OUT_DIR`, or `buck2 build //tests:json_test_check //tests:toml_test_check //tests:regex_test_check`
  on the farm. The JSON and TOML readers and the canonical JSON writer are checked against vectors recorded from the
  Python gate's `jsonio` and `tomllib` (`tests/json_vectors.py`, `tests/toml_vectors.py`), error messages included. The
  small regular-expression engine (`src/regex.c`: the subset of Python's `re` the judges' patterns use, no third-party
  library) is checked against Python's `re` on generated inputs (`tests/regex_vectors.py`).
- Edge cases: `tests/differential.py` records malformed manifests, refused roles and outputs, odd statuses, contracts
  and git facts, malformed facts, policies and third-party lists (`tests/differential_facts.py`), test results, id
  lists, resolved approvals and sanitizer plans (`tests/differential_tests.py`), mode plans, facts and calls
  directories (`tests/differential_modes.py`), and internal errors
  from the Python gate (`tests/cases/`), and replays them against rigor-c: exit code, stdout, the internal-error line
  and the result file must match (`buck2 build //tests:differential`).
- Style: `python3 -I tools/style_check.py` (no comments, no macros, functions of at most 20 lines, ...).
- Oracle: `oracle/judges` are the golden judge cases of c-rigor-gate at `oracle/GATE_COMMIT` (refresh with
  `oracle/refresh.sh GATE_CHECKOUT [COMMIT]`). `python3 -I oracle/run.py --rigor BIN --report FILE` (or `buck2 build
  //oracle:report`) runs every case: implemented gates must match byte for byte and by exit code, the rest must
  refuse, and every gate listed in `oracle/IMPLEMENTED` must be judged. The report lists implemented and pending gates.
