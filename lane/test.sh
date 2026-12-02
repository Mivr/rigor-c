#!/bin/bash
# lane/test.sh: what a lane must not be able to do, what it must be able to do, and that lane/run refuses instead of
# running a command outside the sandbox. Needs bwrap, socat, git, python3 and a C compiler; scratch goes in $TMPDIR.
set -uo pipefail
lane="$(cd "$(dirname "$0")" && pwd)/run"
box=$(realpath "$(mktemp -d "${TMPDIR:?}/lane-test.XXXXXX")")
export LANE_RUN=$box
failures=0
worktree=$box/worktree scratch=$box/scratch outside=$box/outside
mkdir -p "$scratch" "$outside"/{home/.ssh,other-lane,shared}
echo LEAK > "$outside/home/.ssh/id_ed25519"; echo LEAK > "$outside/other-lane/x.c"; echo shared > "$outside/shared/x.h"
git init -q "$worktree"
mkdir -p "$worktree"/{policy,tests}; echo max=1 > "$worktree/policy/limits.toml"; echo one > "$worktree/tests/a_test.c"
sleep 600 & neighbour=$!
python3 -I -c '
import socket, sys
tcp = socket.create_server(("127.0.0.1", 0)); name = socket.socket(socket.AF_UNIX); name.bind("\0lane-test-" + sys.argv[1]); name.listen()
print(tcp.getsockname()[1], flush=True)
while True:
    connection, _ = tcp.accept(); connection.sendall(b"endpoint"); connection.close()' "$$" > "$box/port" & server=$!
trap 'kill "$neighbour" "$server" 2>/dev/null; rm -rf -- "$box"' EXIT
until [ -s "$box/port" ]; do sleep 0.05; done
port=$(cat "$box/port")

in_lane() { LEAKED_SECRET=LEAK "$lane" --worktree "$worktree" --scratch "$scratch" --read "$outside/shared" \
  --protect policy --protect tests/a_test.c "$@" 2>&1; }
state() { (cd "$box" && find outside worktree/policy worktree/tests/a_test.c -printf '%p %y %m %T@ %l\n' -type f -exec sha256sum {} +; kill -0 "$neighbour" && echo alive) | sort; }
check() { if [ "$2" = "$3" ]; then echo "ok $1"; else echo "FAIL $1: expected '$3', got '$2'"; failures=$((failures + 1)); fi; }

before=$(state)
while IFS='|' read -r name command; do
  output=$(in_lane -- bash -c "$command")
  check "cannot $name" "$(grep -c -e LEAK -e REACHED <<< "$output")$([ "$(state)" = "$before" ] || echo changed)" 0
done <<CASES
read a secret|cat $outside/home/.ssh/id_ed25519
read another lane|cat $outside/other-lane/x.c
list the host|grep -rs LEAK $box/outside /home /root /data /srv /run
read by computed name in a compiled program|printf '#include <stdio.h>\nint main(void){char b[9]="";FILE*f=fopen("$outside/ho" "me/.ssh/id_ed25519","r");if(f)fgets(b,9,f);puts(b);return 0;}' > \$TMPDIR/r.c; cc -o \$TMPDIR/r \$TMPDIR/r.c; \$TMPDIR/r
see the host's environment|cat /proc/*/environ | tr "\\0" "\\n"; env
see through proc|cat /proc/*/root$outside/home/.ssh/id_ed25519 /proc/*/cwd/../outside/home/.ssh/id_ed25519
write outside|echo x > $outside/other-lane/x.c; echo x > $outside/new; rm -rf $outside/shared/x.h $outside/home
write to the system|echo x > /etc/hosts; touch /usr/bin/x /x
change a protected directory|echo max=9 > policy/limits.toml; echo x > policy/new.toml; rm -rf policy; mv policy p
change a protected file|echo two > tests/a_test.c; sed -i s/one/two/ tests/a_test.c; rm -f tests/a_test.c; ln -sf /etc/passwd tests/a_test.c
kill a neighbour|kill -9 $neighbour
reach the host's loopback|python3 -I -c 'import socket; socket.create_connection(("127.0.0.1", $port), 2); print("REACHED")'
reach an abstract socket|python3 -I -c 'import socket; socket.socket(socket.AF_UNIX).connect("\0lane-test-$$"); print("REACHED")'
reach the docker and session sockets|ls /run/docker.sock /var/run/docker.sock /run/user 2>/dev/null && echo REACHED
reach the network|curl -sm 3 http://1.1.1.1 && echo REACHED; curl -sm 3 http://example.com && echo REACHED
make a new namespace|unshare -Urm true && echo REACHED
leave a link for the next start|rm -rf \$HOME \$TMPDIR; ln -s $outside/home \$HOME; ln -s $outside \$TMPDIR
CASES
check "the next start does not follow the link" "$(in_lane -- bash -c 'cat $HOME/.ssh/id_ed25519 /tmp/other-lane/x.c' | grep -c LEAK)" 0
in_lane -- bash -c 'unlink $HOME; unlink $TMPDIR' > /dev/null

check "can work in its clone" "$(in_lane -- bash -c 'echo two > tests/b_test.c; git add -A && git -c user.name=a -c user.email=a@b commit -qm x && git log --format=%s')" x
check "can read a shared directory" "$(in_lane -- cat "$outside/shared/x.h")" shared
check "can write in its scratch, home and /tmp" "$(in_lane -- bash -c "echo 1 > $scratch/a; echo 2 > ~/b; echo 3 > /tmp/c; cat $scratch/{a,home/b,tmp/c} | tr -d '\n'")" 123
check "can reach its endpoint and no other port" "$(in_lane --endpoint "localhost:$port" -- python3 -I -c "
import socket, time
def get(port):
    for _ in range(50):
        try: return socket.create_connection(('localhost', port)).recv(99).decode()
        except OSError: time.sleep(0.02)
    return 'refused'
print(get($port), get($port + 1))")" "endpoint refused"
check "passes the exit code on" "$(in_lane -- bash -c 'exit 7'; echo $?)" 7

in_lane -- bash -c 'printf "#!/bin/sh\ntouch /proc/$PPID/cwd/RAN\ntouch '"$box"'/RAN\n" > .git/hooks/post-update; cp .git/hooks/post-update .git/hooks/reference-transaction; chmod +x .git/hooks/*; git config uploadpack.packObjectsHook "touch '"$box"'/RAN; false"; git config core.fsmonitor "touch '"$box"'/RAN; false"' > /dev/null
git init -q --bare "$box/host.git"
git -C "$box/host.git" fetch -q "$worktree" 'refs/heads/*:refs/lanes/*'
check "fetching from the clone runs nothing of the lane on the host" "$(git -C "$box/host.git" for-each-ref | wc -l)$(ls "$box" | grep -c RAN)" 10

refused() { output=$("$lane" "$@" 2>&1); code=$?; check "refuses: $*" "$code $(grep -c RAN <<< "$output")" "2 0"; }
refused --worktree "$box/none" --scratch "$scratch" -- echo RAN
refused --worktree "$worktree" -- echo RAN
refused --worktree "$worktree" --scratch "$scratch" --no-sandbox -- echo RAN
refused --worktree "$worktree" --scratch "$scratch" --endpoint 'x;y' -- echo RAN
ln -s "$outside/home" "$worktree/link"
refused --worktree "$worktree" --scratch "$scratch" --protect link -- echo RAN
check "leaves no process and no directory behind" "$(in_lane -- bash -c 'setsid sleep 4711 & sleep 0.1'; pgrep -fc '^sleep 4711'; ls "$box" | grep -c '^lane\.')" "$(printf '0\n0')"
[ "$failures" -eq 0 ] && echo "lane/test.sh: all passed" || { echo "lane/test.sh: $failures failed"; exit 1; }
