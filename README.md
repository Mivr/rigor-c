# rigor-c

A C rewrite of the judges of [c-rigor-gate](https://github.com/Mivr/c-rigor-gate) (`rigor judge GATE --inputs
MANIFEST --out RESULT`), one gate at a time, byte for byte against the Python gate's golden cases (`oracle/`).
Implemented: `build`, `contract`, `semantic-suppressions`, `symbols`, `layering`, `tests-stub`, `tests-release`,
`tests-san`, `tests-msan`, `tests-tsan`, `mode-divergence`, `applicability`, `buckfiles`,
`suppressions`, `structure`. A gate that is not implemented yet exits 3 and leaves no result file (a stale one is
removed): judge it with the Python gate.

- Build on the RE farm with the pinned LLVM 19 and sysroot: `buck2 build //src:rigor` (`--target-platforms
  toolchains//:linux_san` for ASan/UBSan). Without the farm: `buck2 build --config-file .buckconfig.local-exec ...`,
  or `tools/cc_build.sh [release|san] OUT_DIR` with any C17 compiler (what CI does).
- Test: `tools/test.sh OUT_DIR`, or `buck2 build //tests:json_test_check //tests:toml_test_check //tests:regex_test_check`
  on the farm. The JSON and TOML readers and the canonical JSON writer are checked against vectors recorded from the
  Python gate's `jsonio` and `tomllib` (`tests/json_vectors.py`, `tests/toml_vectors.py`), error messages included. The
  small regular-expression engine (`src/regex.c`: the subset of Python's `re` the judges' patterns use, no third-party
  library) is checked against Python's `re` on generated inputs (`tests/regex_vectors.py`); it refuses to compile
  anything outside that subset (`\A`, `\Z`, a repeated assertion, a repeated capturing group, lookarounds other than a
  one-character `(?<!...)`, flags, ...).
- The parser of BUCK files (`src/pytoken*.c`, `src/pyparse*.c`) is checked against CPython 3.12's `ast.parse`
  (`tests/pyparse_vectors.py`), the Unicode tables against `unicodedata` and `str` (`tests/unicode_vectors.py`).
- Edge cases: `tests/differential.py` records malformed manifests, refused roles and outputs, odd statuses, contracts
  and git facts, malformed facts, policies and third-party lists (`tests/differential_facts.py`), test results, id
  lists, resolved approvals and sanitizer plans (`tests/differential_tests.py`), mode plans, facts and calls
  directories (`tests/differential_modes.py`), structure facts, profiles and the applicability table
  (`tests/differential_applicability.py`, `tests/differential_structure_data.py`), BUCK files, product views and layouts
  (`tests/differential_buckfiles.py`), every rule of `structure`, its plans, policies and the lexed headers of
  header-only modules (`tests/differential_structure.py`), and internal errors
  from the Python gate (`tests/cases/`), and replays them against rigor-c: exit code, stdout, the internal-error line
  and the result file must match (`buck2 build //tests:differential`).
- Style: `python3 -I tools/style_check.py` (no comments, no macros, functions of at most 20 lines, ...).
- Oracle: `oracle/judges` are the golden judge cases of c-rigor-gate at `oracle/GATE_COMMIT` (refresh with
  `oracle/refresh.sh GATE_CHECKOUT [COMMIT]`). `python3 -I oracle/run.py --rigor BIN --report FILE` (or `buck2 build
  //oracle:report`) runs every case: implemented gates must match byte for byte and by exit code, the rest must
  refuse, and every gate listed in `oracle/IMPLEMENTED` must be judged. The report lists implemented and pending gates.
- Known divergences from the Python gate (3.12.14):
  - TOML dates and times, and hex, octal or binary integers beyond 64 bits, are refused with `NotImplementedError`.
  - TOML nesting: the reader counts tomllib's Python frames from the depth each file is parsed at (`TASK.toml` and the
    policy at the `contract` judge's, `architecture.toml` one frame deeper, `ram-budget.toml` two). A syntax error
    within a frame or two of that limit is reported as the `TOMLDecodeError`, where Python runs out of frames while
    raising it and reports `RecursionError`.
  - File names that are not UTF-8 (a facts or results directory entry, `--root`) and lone surrogates or NUL in manifest
    paths: Python's `surrogateescape` names, their sort order and the `backslashreplace` of stderr are not reproduced.
  - `approvals.resolved.json` whose used stems mix types (a string and a number, `null` and a number): Python sorts a
    set, so its `TypeError` names the two types in hash order (random for strings); rigor-c names them in the order
    the stems were first used.
  - A `tests-msan`/`tests-tsan` plan whose `attributes` is a list of 64 or more non-strings: rigor-c follows CPython's
    `list.sort` comparisons (one run, then binary insertion) exactly below 64 items; above, a `TypeError` may name a
    different pair of types than Python's merges would.
  - An integer beyond 64 bits against a float (a stem, a label in a plan list) is compared in `long double`; Python
    compares the two exactly, so values within that precision of each other may compare differently.
  - BUCK files: whether Python knows a `\N{...}` name outside Latin-1, Hangul syllables and CJK ideographs is not decided
    (there is no full name table): the judge stops with an internal error.
  - BUCK files: CPython's parser gives up at 6000 nested rule frames. rigor-c counts the frames of each construct, within
    a dozen for a chain of one operator, but up to 5 frames per level differently for some brackets and clauses (a keyword
    argument, a comprehension's condition, a nested format specification), so a file with thousands of nested operators
    inside them may be a `parse-error` on one side only. Nothing such a file holds is allowed: it fails either way.
  - `buckfiles`: a TOML date as the product name is refused; a read error in the middle of a directory is not emulated.
  - `suppressions`: an added line whose number is a float, a boolean or an integer beyond 64 bits stops the judge with an
    internal error; Python judges it. The gate's own git facts hold only small integers.
  - `structure`: whether a call through a value may reach an address-taken function is decided over a Python set of
    types, in hash order, stopping at the first compatible one. When that set also holds a malformed type (no `(` token)
    and no unknown type, Python raises its `ValueError` or not depending on the hash seed; rigor-c always raises it. With
    an unknown type, which Python nearly always meets first, the function is reachable on both sides.
  - `structure`: a header path behind a chain of symbolic links deeper than Python's recursion limit resolves in rigor-c,
    where `os.path.realpath` raises `RecursionError`.

## Fact scanners (`scan/`)

`rigor-scan TOOL ARGUMENT...` is the gate's fact scanners in C (TOOL is `cscan`, `facts_modes`, `facts_inert`, `tp_facts`, `structure_scan`),
with the arguments, output files, exit codes and error lines of the Python scripts of c-rigor-gate at 64b6e93 (`--cscan PATH`
is taken and not read).
Build it with `buck2 build //scan:rigor-scan` or `tools/cc_build.sh`.

- `tests/scan/probe.py`: single functions (lexing, refusals, header names, macro shapes, labels, paths) against answers
  recorded from the Python gate; `fuzz --gate CHECKOUT` compares any number of fresh ones.
- `tests/scan/replay.py`: whole runs against results recorded from Python: exit code, error line, every written file.
  `data/unit-*` are the runs and texts of the gate's own unit tests (`harvest.py`), `data/action-*` real build actions of its
  canaries (`actions.py harvest`). The toolchain's answers are recorded too, so nothing of it is needed.
- `tests/scan/actions.py compare`: the captured actions themselves, with the real llvm-nm and clang, against the files the
  farm wrote.
- `tests/scan/fuzz.py`: mutated texts, symbol listings, syntax trees, C sources and object files against Python in one process.
- Known differences from the Python scanners (3.12.14):
  - Of a traceback or of argparse's usage text only the last line is printed (`Kind: message`, `PROG: error: ...`), and there is
    no `-h`.
  - A line marker whose number has more than 18 digits is refused; Python reads up to 4300. No compiler writes one.
  - Arguments that are not UTF-8: Python's `surrogateescape` is not reproduced.
  - A symbol size of more than 4300 decimal digits in an `llvm-nm` listing is refused when it is read; Python refuses it when
    it writes the facts, after any other error.
  - `structure_scan` refuses (exit 1, no output) a syntax tree that is not shaped as clang writes it, where Python may ignore the
    odd value or fail with another exception: a field with another JSON type, `NaN` as an offset, a place that expands in text
    without lines (`<scratch space>`), UTF-16 or UTF-32 JSON, encoded surrogates; in `combine`, a unit with a repeated key or
    a non-finite number.
