#!/bin/bash -p
# gate/make_tree.sh CHECKOUT OUT: write the gate with the C programs to OUT, which must not exist. CHECKOUT is a repository of
# c-rigor-gate that has the frozen commit. OUT becomes a repository whose HEAD is one commit on top of it: package/install, the patches
# of gate/patches, the files of gate/files and driver/rules, the C sources below native/, and the pack of canary/ in selftest/canary/. All of them are read from commits: the same
# commit of this repository gives the same tree, whatever the files, the configuration and the environment of the machine are.
# OUT appears when it is complete, or not at all.
set -euo pipefail
shopt -s inherit_errexit
umask 022
frozen=64b6e93fbeb06d21ca79fe343708eac9008796f7
directories=(command generate grade mutate scan src)
refuse() { echo "make_tree: $1" >&2; exit 2; }
absent() { [ ! -e "$1" ] && [ ! -L "$1" ]; }
[ "$#" = 2 ] || { echo "usage: gate/make_tree.sh CHECKOUT OUT" >&2; exit 2; }
source=$(dirname "$(dirname "$(realpath "$0")")")
checkout=$(realpath -- "$1")
out=$(realpath -m -- "$2")
absent "$2" || refuse "$2 exists"
making=$(mktemp -d "$(dirname "$out")/.make_tree.XXXXXXXX")
trap 'rm -rf -- "${making:?}"' EXIT
tree=$making/tree here=$making/here

clean() { # a command without the environment, where git has no configuration and no attributes of the user and the host
  env -i PATH="$PATH" LC_ALL=C HOME="$making/home" TMPDIR="$making" GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GIT_ATTR_NOSYSTEM=1 \
    GIT_NO_REPLACE_OBJECTS=1 GIT_AUTHOR_NAME=rigor-c GIT_AUTHOR_EMAIL=rigor-c@localhost GIT_AUTHOR_DATE="2026-12-01T00:00:00Z" \
    GIT_COMMITTER_NAME=rigor-c GIT_COMMITTER_EMAIL=rigor-c@localhost GIT_COMMITTER_DATE="2026-12-01T00:00:00Z" "$@"
}
run_git() { clean git -c core.fsmonitor=false -c core.hooksPath=/dev/null "$@"; }
take() { # take REPOSITORY COMMIT DIRECTORY [OPTION...]: a new repository with that commit and its history, each object compared with its name
  run_git init --quiet --template= "$3"
  run_git -C "$3" fetch --quiet --no-tags "${@:4}" --upload-pack "git -c uploadpack.allowAnySHA1InWant=true upload-pack" "file://$1" "$2"
  run_git -C "$3" checkout --quiet --detach "$2"
}
each() { # each DIRECTORY COMMAND: the command with every file of this repository's commit below the directory
  local file
  run_git -C "$here" ls-files -z -- "$1" > "$making/list"
  [ -s "$making/list" ] || refuse "there is no file in $1"
  while IFS= read -r -d '' file; do "$2" "$file"; done < "$making/list"
}
put() { # put FILE PLACE: nothing of the gate is written over
  absent "$tree/$2" || refuse "$2 is already in the gate"
  mkdir -p "$(dirname "$tree/$2")"
  cp -P -- "$here/$1" "$tree/$2"
}
apply() { # a patch of exactly these lines: git would take a hunk at another place too, and says so
  run_git -C "$tree" apply --index --verbose "$here/$1" 2> "$making/log" || { cat "$making/log" >&2; refuse "$1 does not apply"; }
  ! grep '^Hunk' "$making/log" >&2 || refuse "$1 applies at other lines"
}
put_rule() { put "$1" "rules/${1#driver/rules/}"; }
put_file() { put "$1" "${1#gate/files/}"; }
put_source() {
  local names
  case "$1" in
    */TARGETS)
      names=$(IFS='|'; echo "${directories[*]}")
      put "$1" "native/${1%TARGETS}BUCK"
      sed -i -E -e 's#"//rules:c.bzl"#"//native:c.bzl"#' -e "s#\"//($names):#\"//native/\\1:#g" "$tree/native/${1%TARGETS}BUCK"
      ! grep -o '"//[^"]*' "$tree/native/${1%TARGETS}BUCK" | grep -v '"//native[:/]' >&2 || refuse "$1 needs a directory that is not in the gate" ;;
    *.c | *.h) put "$1" "native/$1" ;;
  esac
}

changes=$(run_git -C "$source" status --porcelain -- gate package canary driver/rules rules/c.bzl "${directories[@]}")
[ -z "$changes" ] || { echo "$changes" >&2; refuse "these files are not committed"; }
commit=$(run_git -C "$source" rev-parse --verify HEAD)
take "$checkout" "$frozen" "$tree"
take "$source" "$commit" "$here" --depth 1
clean "$here/package/install" "$tree"
run_git -C "$tree" add --force --all .
each gate/patches apply
run_git -C "$tree" rm --quiet --pathspec-from-file="$here/gate/removed"
each driver/rules put_rule
put rules/c.bzl native/c.bzl
for directory in "${directories[@]}"; do each "$directory" put_source; done
each gate/files put_file
for file in canary/{compare,historical,judge.jq,one,pack,plan.jq,results.jq}; do put "$file" "selftest/$file"; done
run_git -C "$tree" add --force --all .
run_git -C "$tree" commit --quiet --message "The gate with the C programs of rigor-c"
left=$(run_git -C "$tree" status --porcelain --ignored --untracked-files=all)
[ -z "$left" ] || { echo "$left" >&2; refuse "these files are not in the commit of the tree"; }
made=$(run_git -C "$tree" rev-parse --verify HEAD)
mv -T -- "$tree" "$out"
echo "$made"
