#!/bin/bash -p
# shellcheck disable=SC1091,SC2034,SC2154 # tree.sh reads `operands` and sets the others
# gate/delete_python.sh TREE OUT: write the gate without Python to OUT, which must not exist. TREE is what gate/make_tree.sh wrote. OUT becomes
# a repository whose HEAD is one commit on top of it. In gate/delete:
#   moved     the fixtures that the C needs too, and their new places
#   patches/  the files that change
#   files/    the files that are new or written anew; `replaced` has the blob that each of the latter replaces
#   more      what only the Python used and no rule finds, with the reason
# Everything else that goes follows from the rules below. In the end the gate's own check of its files has to pass, and no text names what went.
operands='TREE OUT'
. "$(dirname "$(realpath "$0")")/tree.sh"
records=(':!plan' ':!docs/design' ':!docs/problem-classes')

files() { run_git -C "$tree" -c core.quotePath=false ls-files -- "$@"; } # the names, one a line
found() { run_git -C "$tree" -c core.quotePath=false grep --cached -I "$@" || [ "$?" = 1 ]; }
go() { sort -u - "$making/gone" > "$making/longer"; mv "$making/longer" "$making/gone"; } # these files, too
of_python() { while IFS= read -r file; do ! head -n 1 "$tree/$file" | grep -q '^#!.*python' || echo "$file"; done; }
served() { # the directories of the Python that have nothing else but a BUCK file and data, and the NAME.toml of a NAME.py
  local directory
  grep '\.py$' "$making/gone" | xargs -n 1 dirname | sort -u > "$making/directories"
  while IFS= read -r directory; do
    files "$directory" > "$making/inside"
    comm -23 "$making/inside" "$making/gone" | grep -vE "^$directory/(BUCK\$|data/|fixtures/)" > "$making/other" || true
    [ ! -s "$making/other" ] || continue
    echo "$directory" >> "$making/empty"
    cat "$making/inside"
  done < "$making/directories"
  files '*.toml' | while IFS= read -r file; do ! grep -qxF "${file%.toml}.py" "$making/gone" || echo "$file"; done
}
put_file() {
  local place=${1#gate/delete/files/} blob
  blob=$(awk -v place="$place" '$2 == place { print $1 }' "$here/gate/delete/replaced")
  if [ -n "$blob" ]; then
    [ "$(run_git -C "$tree" rev-parse --verify --quiet ":$place")" = "$blob" ] || refuse "$place is not the one that gate/delete/files replaces"
    run_git -C "$tree" rm --quiet -- "$place"
  fi
  put "$1" "$place"
}
none() { [ ! -s "$making/found" ] || { head -n 40 "$making/found" >&2; refuse "$1"; }; }

[ "$(run_git -C "$checkout" log -1 --format='%an %s')" = "rigor-c The gate with the C programs of rigor-c" ] || refuse "$1 is not a tree of make_tree.sh"
[ -z "$(run_git -C "$checkout" status --porcelain)" ] || refuse "$1 has changes"
commit=$(run_git -C "$checkout" rev-parse --verify HEAD)
take "$checkout" "$commit" "$tree"
take_ours gate

while read -r from to; do
  mkdir -p "$(dirname "$tree/$to")"
  run_git -C "$tree" mv -- "$from" "$to"
done < "$here/gate/delete/moved"
each gate/delete/patches apply
: > "$making/gone"
: > "$making/empty"
files '*.py' '*.pyc' | go
found -lE '^#!.*python' | of_python | go
found -lwF python3 -- '*.sh' '*.bzl' '*.bxl' '*BUCK' .github | go
served | go
while IFS=$'\t' read -r file reason; do
  [ -n "$reason" ] || refuse "gate/delete/more: $file has no reason"
  [ -f "$tree/$file" ] || refuse "gate/delete/more: $file is not there"
  ! grep -qxF "$file" "$making/gone" || refuse "gate/delete/more: $file goes by a rule"
  echo "$file"
done < "$here/gate/delete/more" > "$making/listed"
go < "$making/listed"
run_git -C "$tree" diff --cached --name-only --no-renames | sort | comm -12 - "$making/gone" > "$making/found"
none "a file that goes is changed by a patch"
run_git -C "$tree" rm --quiet --pathspec-from-file="$making/gone"
each gate/delete/files put_file
run_git -C "$tree" add --force --all .

grep -vE '(^|/)BUCK$' "$making/gone" > "$making/names"
found -nFf "$making/names" -- . "${records[@]}" ':!native' ':!selftest/files.txt' ':!products/business-apps/decoupling-baseline.toml' > "$making/found"
none "a text names a file that went"
# gate/tools stays a name: in a grading tree it is the tools/ of the gate
grep / "$making/empty" | grep -vxF gate/tools | sed 's#.*#(^|[^A-Za-z0-9_./-])&([^A-Za-z0-9_]|$)#' > "$making/names"
found -nEf "$making/names" -- . "${records[@]}" > "$making/found"
none "a text names a directory that went"
sed -nE 's#^gate/rigor_lib/([a-z0-9]+_[a-z0-9_]+)\.py$#\1#p' "$making/gone" | while IFS= read -r module; do
  [ -n "$(files "*/$module.*" "$module.*")" ] || echo "(^|[^A-Za-z0-9_/.-])$module\\.[a-zA-Z_]|\`$module\`"
done > "$making/names"
found -nEf "$making/names" -- . "${records[@]}" ':!native' > "$making/found"
none "a text names a module that went"
run_git -C "$tree" grep -E '^(def|class) [A-Za-z_]|^[A-Za-z_][A-Za-z_0-9]*(: [^=]+)? = ' HEAD -- '*.py' \
  | sed -nE 's#^HEAD:([^:]*/)?([^/:]+)\.py:((def|class) )?([A-Za-z_0-9]+).*#\2.\5#p' | sort -u > "$making/names"
[ -s "$making/names" ] || refuse "no module of $1 has a function"
found -nwFf "$making/names" -- . "${records[@]}" > "$making/found"
none "a text names a function or a constant that went"
(cd "$tree" && clean selftest/files.sh) > "$making/log" 2>&1 || { grep -v '^\[' "$making/log" >&2; refuse "the files do not fit together"; }
finish "The gate without Python"
