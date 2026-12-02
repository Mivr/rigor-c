#!/bin/bash
# package/test.sh [CLANG READELF]: tree_manifest.sh, and with the two tools (clang with lld, llvm-readelf) also elf_check.sh.
# Scratch goes in $TMPDIR. apk_check.sh needs the Android build-tools and is tested by rules/apk_lab.py of c-rigor-gate.
set -uo pipefail
here=$(dirname "$(realpath "$0")") work=$(mktemp -d "${TMPDIR:?}/package-test.XXXXXX") failures=0
trap 'rm -rf -- "$work"' EXIT
expect() { # expect NAME EXIT COMMAND...
  local name=$1 want=$2 code; shift 2; "$@" > "$work/out" 2>&1; code=$?
  if [ "$((code != 0))" = "$want" ]; then echo "ok $name"; else echo "FAIL $name: exit $code"; cat "$work/out"; failures=$((failures + 1)); fi
}

make_tree() {
  rm -rf "${work:?}/tree"; mkdir -p "$work/tree/bin" "$work/tree/lib/empty"; echo tool > "$work/tree/bin/tool"; chmod 755 "$work/tree/bin/tool"
  echo '#define X 1' > "$work/tree/lib/data.h"; chmod 644 "$work/tree/lib/data.h"; ln -s tool "$work/tree/bin/alias"
}
make_tree; "$here/tree_manifest.sh" "$work/tree" > "$work/manifest"
expect "the same tree" 0 "$here/tree_manifest.sh" "$work/tree" "$work/manifest"
while IFS='|' read -r name change; do
  make_tree; (cd "$work/tree" && eval "$change"); expect "$name" 1 "$here/tree_manifest.sh" "$work/tree" "$work/manifest"
done <<'CASES'
one changed byte|echo tooL > bin/tool
an appended byte|echo >> lib/data.h
the executable bit gained|chmod 755 lib/data.h
the executable bit lost|chmod 644 bin/tool
an extra file|touch bin/planted
an extra directory|mkdir lib/more
a missing file|rm lib/data.h
a missing directory|rmdir lib/empty
a link to another target|ln -sfn ../lib/data.h bin/alias
a file replaced by a link to its content|mv lib/data.h ../kept; ln -s ../../kept lib/data.h
a special file|mkfifo lib/fifo
a name with a newline|touch $'x\ndirectory lib'
CASES
make_tree
for bad in : 'head -n -1' 'sed 1d' 'sed p' 'tr x y'; do $bad < "$work/manifest" > "$work/bad"; expect "a manifest after '$bad'" 1 "$here/tree_manifest.sh" "$work/tree" "$work/bad"; done
expect "no tree against an empty manifest" 1 "$here/tree_manifest.sh" "$work/none" /dev/null

if [ "$#" = 2 ]; then
  echo 'int entry(void); int other(void); int entry(void) { return 1; } int other(void) { return 2; }' > "$work/a.c"
  link() { # link EXPORTS FLAGS...: a.so from a.c; a failed link is a failed test
    local names=$1; shift; rm -f "$work/a.so"
    "$clang" -nostdlib -fPIC -fuse-ld=lld -Wl,--version-script=<(echo "{ global: $names local: *; };") "$@" "$work/a.c" -o "$work/a.so" || { echo "FAIL link $*"; failures=$((failures + 1)); }
  }
  accepts() { # accepts NAME EXIT EXPORT...: the exit code, and the output is the object or nothing
    local name=$1 want=$2; shift 2; rm -f "$work/accepted.so"
    expect "$name" "$want" "$here/elf_check.sh" "$readelf" 16384 "$work/a.so" "$work/accepted.so" "$@"
    if [ "$want" = 0 ]; then expect "$name: the output" 0 cmp "$work/a.so" "$work/accepted.so"; else expect "$name: no output" 1 test -e "$work/accepted.so"; fi
  }
  clang=$1 readelf=$2 arm=--target=aarch64-linux-gnu
  link 'entry;' $arm -Wl,-z,max-page-size=16384 -shared; accepts "an aligned object with its export" 0 entry
  accepts "a missing export" 1 entry gone; accepts "another export" 1 other
  link 'entry;' $arm -Wl,-z,max-page-size=65536 -shared; accepts "a larger alignment" 0 entry
  link 'entry;' $arm -Wl,-z,max-page-size=4096 -shared; accepts "4 KB alignment" 1 entry
  link 'entry; other;' $arm -Wl,-z,max-page-size=16384 -shared; accepts "an extra export" 1 entry; accepts "two exports in any order" 0 other entry
  link 'entry;' $arm -Wl,-z,max-page-size=16384 -static -Wl,-e,entry; accepts "an executable" 1 entry
  link 'entry;' --target=x86_64-linux-gnu -Wl,-z,max-page-size=16384 -shared; accepts "another machine" 1 entry
  head -c 400 "$work/a.so" > "$work/b" && mv "$work/b" "$work/a.so"; accepts "a cut file" 1 entry
  : > "$work/a.so"; accepts "an empty file" 1 entry
fi
[ "$failures" = 0 ] && echo "package/test.sh: all passed" || { echo "package/test.sh: $failures failed"; exit 1; }
