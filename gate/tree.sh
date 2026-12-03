# What make_tree.sh and delete_python.sh have in common: one commit on top of another one, in a new repository that appears when it is complete, or
# not at all. All files are read from commits: the same commits give the same one, whatever the files, the configuration and the environment of the machine are.
# shellcheck shell=bash disable=SC2034,SC2154 # `checkout` and `source` are for the script that reads this file
set -euo pipefail
shopt -s inherit_errexit
umask 022
export LC_ALL=C
refuse() { echo "$(basename "$0" .sh): $1" >&2; exit 2; }
absent() { [ ! -e "$1" ] && [ ! -L "$1" ]; }
[ "$#" = 2 ] || { echo "usage: gate/$(basename "$0") $operands" >&2; exit 2; }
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
take_ours() { # take_ours PATH...: this repository's commit, when these files are as they are in it
  local changes commit
  changes=$(run_git -C "$source" status --porcelain -- "$@")
  [ -z "$changes" ] || { echo "$changes" >&2; refuse "these files are not committed"; }
  commit=$(run_git -C "$source" rev-parse --verify HEAD)
  take "$source" "$commit" "$here" --depth 1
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
finish() { # finish MESSAGE: commit the tree, put it in its place and print the commit
  local left made
  run_git -C "$tree" add --force --all .
  run_git -C "$tree" commit --quiet --message "$1"
  left=$(run_git -C "$tree" status --porcelain --ignored --untracked-files=all)
  [ -z "$left" ] || { echo "$left" >&2; refuse "these files are not in the commit of the tree"; }
  made=$(run_git -C "$tree" rev-parse --verify HEAD)
  mv -T -- "$tree" "$out"
  echo "$made"
}
