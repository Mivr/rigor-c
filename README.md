# rigor-c

**Moved.** The C gate, its tests, its recorded cases and its CI are now in [c-rigor-gate](https://github.com/Mivr/c-rigor-gate): the programs under `native/`, the tests under `native/tests/` and `.github/workflows/native.yml` (Mivr/c-rigor-gate#435, Mivr/c-rigor-gate#447). The open issues were transferred there. This repository is kept read-only as the record of the port; what follows describes it as it was.

A C rewrite of the judges of [c-rigor-gate](https://github.com/Mivr/c-rigor-gate) (`rigor judge GATE --inputs
MANIFEST --out RESULT`), one gate at a time, byte for byte against the Python gate's golden cases (`oracle/`).
The implemented gates are those of `oracle/counts`. A gate that is not implemented yet exits 3 and leaves no result
file (a stale one is removed): judge it with the Python gate.

- Build on the RE farm with the pinned LLVM 19 and sysroot: `buck2 build //src:rigor` (`--target-platforms
  toolchains//:linux_san` for ASan/UBSan). Without the farm: `buck2 build --config-file .buckconfig.local-exec ...`,
  or `tools/cc_build.sh [release|san] OUT_DIR` with any C17 compiler (what CI does).
- Test: `tools/test.sh OUT_DIR`, or `buck2 build //tests/...` on the farm. What is right comes from the Python gate at `64b6e93`, recorded once:
  the programs that recorded it went with the Python (docs/parity.md, "Deleting it"), and the recordings stay.
- The JSON and TOML readers and the canonical JSON writer are checked against vectors recorded from the Python gate's `jsonio` and `tomllib`
  (`tests/json_vectors.txt`, `tests/toml_vectors.txt`), error messages included. The small regular-expression engine (`src/regex.c`: the subset of
  Python's `re` the judges' patterns use, no third-party library) is checked against Python's `re` on generated inputs (`tests/regex_vectors.txt`); it
  refuses to compile anything outside that subset (`\A`, `\Z`, a repeated assertion, a repeated capturing group, lookarounds other than a
  one-character `(?<!...)`, flags, ...).
- The parser of BUCK files (`src/pytoken*.c`, `src/pyparse*.c`) is checked against CPython 3.12's `ast.parse` (`tests/pyparse_vectors.txt`), the
  Unicode tables against `unicodedata` and `str` for every code point (`tests/unicode_vectors.txt`, and `tests/unicode_check` finds the same answers in
  perl's Unicode 15.0.0), the arithmetic on integers of any size (`src/pyint.c`) against Python's `int` (`tests/pyint_vectors.txt`), the floors for the
  entropy of random seeds against the gate's, with the values on both sides of each (`tests/entropy_vectors.txt`). `tests/vectors.sums` holds their sums.
- `tests/changed OUT_DIR CASES...` changes the inputs of recorded cases at random and looks for crashes, reports of the sanitizers, hangs and results of
  the wrong form.
- Edge cases: 3,607 judgements in `tests/cases/judge/`, replayed by `tests/replay` (`buck2 build //tests:cases_judge_build`, and so on): exit code, stdout,
  stderr and every file must match, also those the program should leave alone. `tests/cases/README.md` says how to run one of them, and how to add one.
  They hold malformed manifests, refused roles and outputs, odd statuses, contracts and git facts, malformed facts, policies and third-party lists, test
  results, id lists, resolved approvals and sanitizer plans, mode plans, facts and calls directories, structure facts, profiles and the applicability
  table, BUCK files, product views and layouts, every rule of `structure`, its plans, policies and the lexed headers of header-only modules, perf records,
  plans, policies and bundles, the layouts, scopes, witness bundles and results of `witness-tests`, the plans, policies, applicability tables, results
  directories, crash frames and regressions of `fuzz`, the layouts, build plans, reports, verdicts, perf evidence, approvals and reused head results of
  `mutants` and `mutants-witness`, the plans, policies, specs, salts, stats, seed hashes and soaks of `sim`, the policies, bundles, `vm-trace/1` records,
  normalisation tables, exclusions and replays of `oracle`, the configs, baselines, BUCK values, includes and frozen headers of `decoupling`, and
  internal errors.
- Generators and mutation tools (`generate/`, `mutate/`): programs that the gate's Buck2 rules run as build actions, each
  with the arguments, output bytes, exit code and messages of its Python original. `generate/` holds `bin2c`,
  `enum2c`, `sim_merge` and `po2c`; `mutate/` holds `mutate_gen` (the gate's `mutate/gen.py`) and `mutate_tool`
  (`mutate/tool.py`). `tests/cases/tool/` holds their cases: every call the gate's own unit tests make, odd command lines and inputs, the inputs of real
  build actions of the gate's canaries and selftests (the cases named `real-...`, and `action.cases` with the environment and argument files of the
  farm), and random inputs that reached an edge or a message no other case reaches (`random-*.cases`). `tests/cases/stand_in` answers for the compiler,
  the linker and the linked tests.
- Commands (`command/`): the other commands of `rigor`, each with the output files, stdout, stderr and exit code of the
  Python one: `approve`, `countersign`, `approvals resolve`, `baseline seed`, `baseline digest`, `ratchet`, `verdict`,
  `verify`, `gitfacts`, and the checks that run alone: `facts`, `buckfiles`, `structure`, `suppressions`, `policy-check`,
  `guards`, `fuzz`, `mutants`, `sim`, `oracle`. They start `git` and `ssh-keygen` with the same arguments, environment and input,
  apart from the differences below; nothing here implements cryptography. `tests/cases/command/` holds cases recorded from the
  Python gate in scratch worlds (throwaway keys, small git repositories, inputs), replayed by
  `tests/replay` (`buck2 build //tests:cases_command_approvals`, and so on). Each case runs the programs through
  `tests/command/steps`, with stand-ins in shell for `ssh-keygen` and `git` that write down their calls, and `tests/command/real_signer`
  replays those that sign once more with the real `ssh-keygen` where it can make a key. Functions for the grade driver that have no command line yet (the
  snapshots of the baselines, of the grade's inputs and of its witness, perf and oracle bundles, the baseline step over a gate
  result, the grade's verdict and its signature) are called by `tests/command/probe.c`. The commands that repeat a judge's check
  replay some of the judge's own cases, enough to reach every branch, message and finding that all of them reach, and random worlds in which the two
  programs were compared. `differences.cases` holds what only rigor-c refuses.
- Grade driver (`grade/`, `driver/rules/`, `gate/`): `rigor grade` without Python. The C program runs git and at most three `buck2 bxl` commands and
  writes the verdict (docs/driver.md). `tests/grade_faults` grades a small product with a stand-in for Buck2 that plays one fault at a time
  (a judge that did not run, a cut event log, a lost farm): none may end as PASS. `tests/grade_runs` does the same for what is around a grade:
  signals, a grade that was killed, two in one work directory, files that cannot be read, few descriptors. In
  `tests/grade_looks` each look at an approval or a baseline fails once, and in `tests/judge_looks` each look of a judge.
  `rigor lane-mutants` measures chosen modules with the same actions (`tests/lane_faults`).
- Style: `tools/style OUT_DIR` (no comments, no macros, functions of at most 20 lines, ...). Our own `rigor-scan` measures the functions.
- `tests/ledger.md` says what each Python file here protected, and what became of it. `tools/no_python` fails when Python comes back.
- Oracle: `oracle/judges` are the golden judge cases of c-rigor-gate at `oracle/GATE_COMMIT` (refresh with
  `oracle/refresh.sh GATE_CHECKOUT [COMMIT]`). `oracle/run OUT_DIR` (or `buck2 build //oracle:report`) runs every case in a plain environment
  and in a hostile one: the result, the outputs and the exit code must match, and each gate must have as many judgements as `oracle/counts` says. `oracle/trace` runs them again and writes down every path a judge gives to the C library:
  it may touch only what its manifest names and what the grade driver declares with it.
- Known divergence of every program that reads JSON: a syntax error within a few brackets of the nesting limit (9,997 levels)
  is reported as the `JSONDecodeError`, where Python runs out of frames while raising it and reports `RecursionError`.
- Known divergences of the generators and mutation tools:
  - `--help` prints the usage lines only. The usage is the one of an 80-column terminal, whatever `COLUMNS` says.
  - After an uncaught Python exception, stderr is the last line of the traceback, without the stack.
  - `sim_merge`: a `NaN` among `screens` comes last, and a `TypeError` about `screens` of mixed types names the types in the
    order of their first use. Python sorts a set there, whose order differs from run to run.
  - `sim_merge`: 64 or more failures whose `index` is a `NaN` or of mixed types may be ordered, or refused, by other
    comparisons than those of Python's merges.
  - `mutate_tool collect-perf` is the Python text `_PERF_COLLECT` of the gate's `rules/mutate.bzl`, with options. For a manifest without a
    `label`, Python leaves an empty output behind before it fails, and the C writes none. It takes records nested 990 to
    9,990 deep, where Python's writer gives up.
  - `po2c` and `mutate_gen`: `--cscan` is accepted and not read: the path helper it names is in C (`scan/product_root.c`).
  - `mutate_gen` refuses an AST that clang never prints before it looks at anything else (`TypeError: a value of the AST
    has the wrong type`): a member of another type, a child that is no object, a negative offset. Python may fail later
    with another exception, or not look at that member.
  - `mutate_tool`: a list of pairs where a JSON object belongs (`dict.update` takes both) and a number as a file name (a
    descriptor to `open`) are refused with a `TypeError`.
  - JSON files are UTF-8. Python's `json.loads` also reads UTF-16, UTF-32 and surrogates encoded as three bytes.
  - The scratch directories of `mutate_tool` have names of another length (`mutant-` and 6 characters); only the messages of
    a compiler or linker that failed the action show them.
  - With no locale in its environment, Python sets `LC_CTYPE=C.UTF-8` (PEP 538), and the compilers, linkers and test binaries
    it runs inherit it. The C programs hand on the environment they got, as the `/bin/sh` of the gate's test actions does.
  - A `linkrun` whose scratch directory cannot be removed fails as in Python, but leaves no record.
- Known divergences of the commands:
  - `--help` prints the usage lines only, at 80 columns; `rigor` alone lists the commands that exist here.
  - `approvals resolve`, `ratchet`, `suppressions` and `mutants` have no `--signer-roles` and no `--ledger`: no gate passes
    them (`docs/parity.md`).
  - `facts`, `structure`, `policy-check`, `guards`, `oracle`, `gitfacts --product` and, for the spec, `sim` count Python's
    stack frames as their judges do. Python starts these commands a frame or two higher, so it still reads a file that is
    nested one or two levels deeper than the last one that is read here (`RecursionError`, exit 2). The same holds for a
    trace that `oracle` normalises, and for the number of lists that a `srcs` or `headers` value of the merge base joins
    with `+` (`gitfacts`).
  - `buckfiles` and `gitfacts --product` (the merge base's BUCK files) do not print the `SyntaxWarning`s of CPython's parser
    (`1if`, `"\d"`) on stderr; the result is the same.
  - `guards` refuses a line total beyond 64 bits with `NotImplementedError`.
  - stdout is encoded as in the C locale (UTF-8 with `surrogateescape`), whatever the locale is.
  - When the caller left `SIGCHLD` ignored, Python cannot learn how `ssh-keygen` ended and takes that for success: a signature
    over other bytes counts, also in `verify`. The C programs restore the signal first, and a lost exit code is a failure.
  - `git` and `ssh-keygen` are searched in the absolute directories of `PATH` only, in `/usr/bin:/bin` when it names none, and
    get that `PATH`. Python also runs a program of the current directory or below it when `PATH` is unset, is empty or has an empty
    or a relative entry, and whoever controls that directory then decides which signatures are valid.
  - `gitfacts` passes `--no-relative` to `git diff`. With `core.worktree` and `diff.relative` in its configuration, a repository
    can hide its changes from Python.
  - `git` gets `GIT_NO_LAZY_FETCH=1`, so a missing object is an error. In Python, a repository that says it is a partial clone has
    git run a command of the repository's own configuration to fetch the object.
  - Git does not check an object against its name when it reads it. So the `--repo` of a grade is the grade's own clone, as in
    Python, and never the product's repository.
  - `gitfacts` takes a line number of more than 18 digits in a hunk header, which git cannot print, as an unparseable header.
  - stdout that cannot be written is exit 120, as in Python, without Python's `Exception ignored in` on stderr.
- Known divergences from the Python gate (3.12.14):
  - `rigor judge` with a wrong command line ends with exit 2 and writes nothing, as in Python. The text on stderr is our own and shorter, and `--` is refused.
  - TOML dates and times, and hex, octal or binary integers beyond 64 bits, are refused with `NotImplementedError`.
  - TOML nesting: the reader counts tomllib's Python frames from the depth each file is parsed at (`TASK.toml` and the
    policy at the `contract` judge's, `architecture.toml` one frame deeper, `ram-budget.toml` two, the files of
    `oracle` one, ...). A syntax error within a frame or two of that limit is reported as the `TOMLDecodeError`, where
    Python runs out of frames while raising it and reports `RecursionError`.
  - File names that are not UTF-8 (a facts or results directory entry, `--root`) and lone surrogates or NUL in manifest
    paths: Python's `surrogateescape` names, their sort order and the `backslashreplace` of stderr are not reproduced.
  - `approvals.resolved.json` whose used stems mix types (a string and a number, `null` and a number): Python sorts a
    set, so its `TypeError` names the two types in hash order (random for strings); rigor-c names them in the order
    the stems were first used.
  - A `tests-msan`/`tests-tsan` plan whose `attributes` is a list of 64 or more non-strings: rigor-c follows CPython's
    `list.sort` comparisons (one run, then binary insertion) exactly below 64 items; above, a `TypeError` may name a
    different pair of types than Python's merges would.
  - BUCK files: whether Python knows a `\N{...}` name outside Latin-1, Hangul syllables and CJK ideographs is not decided
    (there is no full name table): the judge stops with an internal error.
  - BUCK files: CPython's parser gives up at 6000 nested rule frames. rigor-c counts the frames of each construct, within
    a dozen for a chain of one operator, but up to 5 frames per level differently for some brackets and clauses (a keyword
    argument, a comprehension's condition, a nested format specification), so a file with thousands of nested operators
    inside them may be a `parse-error` on one side only. Nothing such a file holds is allowed: it fails either way.
  - `decoupling`: a `srcs` or `headers` value that joins more than 979 lists with `+`, a glob among the innermost, is a
    `RecursionError` (978 in the merge base). In Python that limit is a few lists higher when the pattern was compiled for an
    earlier glob, so C refuses a little more.
    A file near the limit of 6000 rule frames above, in an argument this judge does not read, may stop one side only;
    `buckfiles` fails it on both.
  - `buckfiles`: a TOML date as the product name is refused.
  - `buckfiles` reserves the name `<target>_structure` of every target of the same BUCK file, whatever its macro, because the gate's macros make a
    target of that name beside a module. It is a `bad-argument` with the reason `value`, the Python's finding for a value that a macro does not take.
    Python has no such rule, and its gate tree no such target.
  - A look at a file or a directory (`stat`, `open`, `readdir`, ...) that fails for another reason than that nothing is there is an internal error. Python
    takes most of them for an absent file, which can turn a FAIL into a PASS.
  - `gate/rigor grade --uncached` with a gate whose toolchain is not what its manifest says ends with exit 2 and no verdict, and names the manifest. Python
    ended with exit 1 and a FAIL of the gate `toolchain`. The wrapper compares the toolchain before it compiles the programs, so no program is there
    to write a verdict. It is a broken gate and not a failed product, and it never passes.
  - `gate/rigor grade --uncached` takes about twice as long (132 s against 66 s for the control): it compiles the gate's programs without the cache
    before the grade, which the Python had none of. Accepted, with the reason and the numbers in `docs/parity.md`, point 5.
  - `suppressions`: an added line whose number is a float, a boolean or an integer beyond 64 bits stops the judge with an
    internal error; Python judges it. The gate's own git facts hold only small integers.
  - `structure`: whether a call through a value may reach an address-taken function is decided over a Python set of
    types, in hash order, stopping at the first compatible one. When that set also holds a malformed type (no `(` token)
    and no unknown type, Python raises its `ValueError` or not depending on the hash seed; rigor-c always raises it. With
    an unknown type, which Python nearly always meets first, the function is reachable on both sides.
  - `structure`: a header path behind a chain of symbolic links deeper than Python's recursion limit resolves in rigor-c,
    where `os.path.realpath` raises `RecursionError`.
  - `witness-tests`: the labels of the layout are Python sets, checked in hash order. With two or more defects of the same
    kind (labels without `deps`, bad dependency labels) the message names a random one in Python, in rigor-c the first one
    as the layout lists them.
  - `mutants`, `mutants-witness`: the libraries, binaries and tests of the layout and the unresolved labels a module's tests
    reach are Python sets. With two or more tests without `deps` the `KeyError` names a random one in Python, the first one in
    sorted order in rigor-c; with mixed types in one set the `TypeError` names the two types in hash order, in rigor-c in the
    order of the document. A list the judge sorts (a chunk plan, the links of a library, the keys of a tier given as pairs) of
    64 or more mixed items: as for the sanitizer plans above, a `TypeError` may name a different pair of types.
  - `sim`: a stats file that claims a huge `seeds_run` (some hundred million) with fewer seeds in the hashes file: Python builds
    the set of the claimed seeds and runs out of memory, rigor-c reports the mismatch Python would. `invariants` of the stats
    given as a list of mixed types: Python sorts a set, so its `TypeError` names the two types in hash order, rigor-c in the
    order of the document.

License: MIT OR Apache-2.0 (`LICENSE-MIT`, `LICENSE-APACHE`), as for c-rigor-gate. The recorded cases of the scanners hold copies of third-party
headers, and the Unicode tables are data of the Unicode Character Database, under their own licences: `NOTICE` names each.
