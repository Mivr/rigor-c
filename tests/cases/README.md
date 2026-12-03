# The recorded cases

`COLLECTION/NAME.cases` is a stream for `git fast-import` with the commits `before` and `after`. `counts` has the number of cases of each file, and its id as
`git ls-files -s` shows it, so a file that was cut, merged by hand or swapped with another one is red. `tests/replay` runs them. What is right comes from the Python gate at `64b6e93`, not from the C programs.

| Collection | What it runs | Recorded by |
|---|---|---|
| `judge` | `rigor judge` | `tests/differential.py` |
| `command` | the other commands of `rigor`, and `command-probe` | `tests/command_cases.py` |

A command case keeps its world in `case`: the inputs, keys, and repositories as `.git-saved`, which its `run` moves into place first. The `run`
reads `steps` (a copy of `tests/command/steps`), starts each program with `r N`, which writes `work/N.exit`, `N.out` and `N.err`, and ends with
`end`. The stand-ins of `ssh-keygen` and `git` in its `bin/` are copies of those in `tests/command`, and `calls.log` is what they were asked. A changed
stand-in is copied into every case (`open`, copy, `close`); `real_signer` is red for a case with an older copy of `ssh-keygen`.

A case is a directory:

- `run`: the commands, in shell. They start in `case`. `$CASE` and `$WORK` are the full names of `case` and `work`, `$BIN` is the directory of the programs.
  One of them has to be `"$BIN/..."`. All of them together get 2 seconds of the processor.
- `case`, `work`: what it finds. An empty directory is made in `run`.
- `exit`, `stdout`, `stderr`: only in `after`. The last two are there when something was written.
- `unseen`: only in `after`, what is there and git does not keep: empty directories (`d`), what is no file, link or directory (`p` for a pipe, ...), a `.git`,
  and files whose mode is not 644 or 755. The content of a `.git` is not compared.
- `note`: why the case expects something else than the Python gate does, in both commits. A case without it expects what Python does.

Everything below the directory is compared, also the files that the program should leave alone. A file written beside the cases in the scratch directory is red, and so is a process that a case leaves behind in its directories or with one of its files open (it is stopped). What a program writes elsewhere is not seen. `@CASE@` and `@WORK@` stand for the two names, and `.rigor-XXXXXX` for the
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

A new file is a `close` of a `DIR` with `before` and `after` of your own. After a merge of two branches that changed the same file, `open` and `close` it.

`accept` takes whatever the program does. So read the difference, write into the commit message where the right answer comes from, and look at the diff of the
`.cases` file: it is text, with each changed file below its name.
