# Fact scanners

`rigor-scan TOOL ARGUMENT...` is the gate's fact scanners in C (TOOL is `cscan`, `facts_modes`, `facts_inert`, `tp_facts`, `structure_scan`),
with the arguments, output files, exit codes and error lines of the Python scripts of c-rigor-gate at 64b6e93 (`--cscan PATH`
is taken and not read).
Build it with `buck2 build //scan:rigor-scan` or `tools/cc_build.sh`.

- `tests/cases/scan/*.cases`, replayed by `tests/replay` (`tests/cases/README.md`): whole runs with exit code, error line and every written file,
  and `probe*.cases` single functions (lexing, refusals, header names, macro shapes, labels, paths) through `tests/scan/probe.c`. The expected side was
  recorded from the Python gate: `unit-*` are the runs and texts of the gate's own unit tests (`harvest.py`), `action-*` real build actions of its canaries
  (`actions.py harvest`), with the environment and argument files of the farm, `written-*` cases written by hand (`written.py`), `random-*` random inputs
  that reach an edge or a message no other case reaches (`tests/case_edges.py`, from the generators of `fuzz.py` and `probe_requests.py`). The answers of
  clang and llvm-nm are recorded too, so nothing of the toolchain is needed.
- `tests/scan/actions.py compare`: the captured actions themselves, with the real llvm-nm and clang, against the files the
  farm wrote.
- `tests/scan/fuzz.py` and `probe.py fuzz`: any number of fresh random inputs against Python in one process.
- Known differences from the Python scanners (3.12.14):
  - Of a traceback or of argparse's usage text only the last line is printed (`Kind: message`, `PROG: error: ...`), and there is
    no `-h`.
  - A line marker whose number has more than 18 digits is refused; Python reads up to 4300. No compiler writes one.
  - Arguments that are not UTF-8 are refused (exit 2); Python reads them with `surrogateescape`.
  - A symbol size of more than 4300 decimal digits in an `llvm-nm` listing is refused when it is read (`cscan: Exceeds the limit ...`);
    Python refuses it when it writes the facts, after any other error (`ValueError: Exceeds the limit ...`).
  - `structure_scan` refuses shortened options (`--lab`), which argparse's subparsers take.
  - `structure_scan` refuses (exit 1, no output) a syntax tree that is not shaped as clang writes it, where Python may ignore the
    odd value or fail with another exception: a field with another JSON type, `NaN` as an offset, a place that expands in text
    without lines (`<scratch space>`), UTF-16 or UTF-32 JSON, encoded surrogates; in `combine`, a unit with a repeated key, a
    non-finite number or a byte order mark.
