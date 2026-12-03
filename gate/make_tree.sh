#!/bin/bash -p
# shellcheck disable=SC1091,SC2034,SC2154 # tree.sh reads `operands` and sets the others
# gate/make_tree.sh CHECKOUT OUT: write the gate with the C programs to OUT, which must not exist. CHECKOUT is a repository of
# c-rigor-gate that has the frozen commit. OUT becomes a repository whose HEAD is one commit on top of it: package/install, the patches
# of gate/patches, the files of gate/files and driver/rules, the C sources below native/, and the pack of canary/ in selftest/canary/.
operands='CHECKOUT OUT'
. "$(dirname "$(realpath "$0")")/tree.sh"
frozen=64b6e93fbeb06d21ca79fe343708eac9008796f7
directories=(command generate grade mutate scan src)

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

take "$checkout" "$frozen" "$tree"
take_ours gate package canary driver/rules rules/c.bzl "${directories[@]}"
clean "$here/package/install" "$tree"
run_git -C "$tree" add --force --all .
each gate/patches apply
run_git -C "$tree" rm --quiet --pathspec-from-file="$here/gate/removed"
each driver/rules put_rule
put rules/c.bzl native/c.bzl
for directory in "${directories[@]}"; do each "$directory" put_source; done
each gate/files put_file
for file in canary/{compare,gate_hashes,historical,judge.jq,one,pack,plan.jq,results.jq}; do put "$file" "selftest/$file"; done
finish "The gate with the C programs of rigor-c"
