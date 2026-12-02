#!/bin/bash
# gate/make_tree.sh CHECKOUT OUT: write the gate with the C programs to OUT, which must not exist. CHECKOUT is a repository of
# c-rigor-gate that has the frozen commit. OUT becomes a checkout whose HEAD is one commit on top of it: the patches of
# gate/patches, the files of gate/files and driver/rules, and the C sources below
# native/. The same inputs give the same commit.
set -euo pipefail
shopt -s inherit_errexit
frozen=64b6e93fbeb06d21ca79fe343708eac9008796f7
here=$(dirname "$(realpath "$0")")
source=$(dirname "$here")
[ "$#" = 2 ] || { echo "usage: gate/make_tree.sh CHECKOUT OUT" >&2; exit 2; }
[ ! -e "$2" ] || { echo "make_tree: $2 exists" >&2; exit 2; }
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
export GIT_AUTHOR_NAME=rigor-c GIT_AUTHOR_EMAIL=rigor-c@localhost GIT_AUTHOR_DATE="2026-12-01T00:00:00Z"
export GIT_COMMITTER_NAME=rigor-c GIT_COMMITTER_EMAIL=rigor-c@localhost GIT_COMMITTER_DATE="2026-12-01T00:00:00Z"

git clone --quiet --no-hardlinks --no-checkout -- "$1" "$2"
out=$(realpath "$2")
git -C "$out" checkout --quiet --detach "$frozen"
for patch in "$here"/patches/*.patch; do
  git -C "$out" apply --index "$patch"
done

git -C "$out" rm --quiet --pathspec-from-file="$here/removed"

# put FILE PLACE: only what git tracks here goes in, and nothing of the gate is written over.
put() {
  [ ! -e "$out/$2" ] || { echo "make_tree: $2 is already in the gate" >&2; exit 1; }
  mkdir -p "$(dirname "$out/$2")"
  cp -- "$source/$1" "$out/$2"
}
while IFS= read -r -d '' file; do
  put "$file" "rules/${file#driver/rules/}"
done < <(git -C "$source" ls-files -z driver/rules)
put rules/c.bzl native/c.bzl
for directory in src scan generate mutate command grade; do
  while IFS= read -r -d '' file; do
    case "$file" in
      */TARGETS)
        put "$file" "native/$directory/BUCK"
        sed -i -E -e 's#"//rules:c.bzl"#"//native:c.bzl"#' -e 's#"//(src|scan|generate|mutate|command|grade):#"//native/\1:#g' "$out/native/$directory/BUCK" ;;
      *.c | *.h) put "$file" "native/$file" ;;
    esac
  done < <(git -C "$source" ls-files -z "$directory")
done
while IFS= read -r -d '' file; do
  put "$file" "${file#gate/files/}"
done < <(git -C "$source" ls-files -z gate/files)
git -C "$out" add --force --all native rules gate tools
git -C "$out" commit --quiet --message "The gate with the C programs of rigor-c"
git -C "$out" log -1 --format="%H"
