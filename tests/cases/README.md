# The recorded cases

`COLLECTION/NAME.cases` is a stream for `git fast-import` with the commits `before` and `after`. `counts` has the number of cases of each file.
`tests/replay` runs them. What is right comes from the Python gate at `64b6e93`, not from the C programs.

| Collection | What it runs | Recorded by |
|---|---|---|
| `judge` | `rigor judge` | `tests/differential.py` |

A case is a directory:

- `run`: the commands, in shell. They start in `case`. `$CASE` and `$WORK` are the full names of `case` and `work`, `$BIN` is the directory of the programs.
- `case`, `work`: what it finds. An empty directory is made in `run`.
- `exit`, `stdout`, `stderr`: only in `after`. The last two are there when something was written.
- `note`: why the case expects something else than the Python gate does. A case without it expects what Python does.

Everything below the directory is compared, also the files that the program should leave alone. `@CASE@` and `@WORK@` stand for the two names, and `.rigor-XXXXXX` for the
name of a temporary file.

## One case

```
tests/replay OUT_DIR tests/cases/judge/build.cases build-nan                          # the command and the difference, when there is one
tests/replay try OUT_DIR tests/cases/judge/build.cases build-nan gdb --args           # or valgrind, strace, ...
```

## A new case, or a changed one

There is no recorder after the Python gate. A person says what is right.

```
tests/replay open tests/cases/judge/build.cases DIR                                   # DIR must not exist
cp -r DIR/before/build-nan DIR/before/build-mine; cp -r DIR/after/build-nan DIR/after/build-mine
$EDITOR DIR/before/build-mine/...                                                     # what it finds
$EDITOR DIR/after/build-mine/...                                                      # what is right: the same inputs, and the answer
tests/replay OUT_DIR DIR build-mine                                                   # the difference between that and the program
tests/replay accept OUT_DIR DIR build-mine                                            # or: take the program's answer, after reading the difference
tests/replay close DIR tests/cases/judge/build.cases                                  # writes `counts` too
```

`accept` takes whatever the program does. So read the difference, write into the commit message where the right answer comes from, and look at the diff of the
`.cases` file: it is text, with each changed file below its name.
