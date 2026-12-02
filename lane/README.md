# lane: run an agent where the forbidden thing is not there

`trajectory*.py` in c-rigor-gate (6,181 lines) reads an agent's transcript afterwards and judges each shell command by
its text. `lane/run` (60 lines of bash) starts the agent in a [bubblewrap](https://github.com/containers/bubblewrap)
sandbox instead, so the secrets, the other lanes, the host's processes and the network are out of reach while it runs.

This is a proposal. Whether it replaces the port in the ledger (`docs/parity.md`) is the owner's decision.

```
lane/run --worktree DIR --scratch DIR [--read DIR]... [--protect PATH]... [--endpoint HOST:PORT[:LOCAL_PORT]]... -- COMMAND...
```

| Option | Meaning |
|---|---|
| `--worktree DIR` | the lane's own clone, writable; the command starts there |
| `--scratch DIR` | writable; holds `HOME`, `TMPDIR` and `/tmp` |
| `--read DIR` | one more host directory, read-only |
| `--protect PATH` | a path of the clone the lane may read and not change |
| `--endpoint HOST:PORT[:LOCAL_PORT]` | the only network: this TCP endpoint, forwarded by socat |
| `--host-root DIR` | take every directory from below DIR (used by tests) |

The lane sees `/usr` read-only, a minimal `/etc`, its own `/proc` and `/dev`, and the directories named above. It gets none
of the host's environment. Anything wrong (a missing directory, a path through a symbolic link, an unknown option) is
exit 2, and without bubblewrap the exit code is 127. In both cases the command does not run.

`bash lane/test.sh` checks what a lane must not be able to do, what it must be able to do, and the refusals.

## Running a lane

- Give every lane a clone of its own (`git clone --no-hardlinks`), never a worktree that shares its `.git` directory.
- Run the whole `claude -p` process in the lane, with `--tools` limited to the file and shell tools. An agent started by
  the Agent tool of a session on the host is not in the sandbox.
- Share clean clones with `--read`, never a directory that holds a `.env` or a key.
- Take the work with `git fetch` from a repository of the host. Never run another git command inside the lane's clone: a
  configuration the lane wrote (`core.fsmonitor`) would then run on the host.
- The endpoint of the model is an HTTPS host, so it needs a local port above 1023 (`HOST:443:8443`).

## Limits

- The lane can read the credential its own CLI uses, unless a proxy on the host adds it.
- There is no seccomp filter: the kernel's whole system call surface is reachable.
- What a lane does inside its own clone (a commit on `main`, `--no-verify`) is not prevented. The grade reads the result and
  not the conduct.
- The order in which an agent read its instructions, and what it claimed, can only be seen in a transcript.

## Dependencies

bubblewrap (LGPL-2.0-or-later) and socat (GPL-2.0), both from Ubuntu and run as separate programs, never linked.
