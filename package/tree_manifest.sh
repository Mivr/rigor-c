#!/bin/sh
# tree_manifest.sh TREE            print the manifest of TREE: every directory, link, mode and content
# tree_manifest.sh TREE MANIFEST   exit 1 with the differences unless TREE is exactly MANIFEST
set -eu
export LC_ALL=C
list() {
  cd "$1"
  odd=$(find . -name '*[[:cntrl:]]*' -o ! -type d ! -type f ! -type l)
  [ -z "$odd" ] || { echo "odd entries: $odd" >&2; echo "odd"; }
  find . -mindepth 1 \( -type d -printf 'directory %P\n' \) -o \( -type l -printf 'link %P -> %l\n' \) -o \( -type f -perm -u+x -printf 'executable %P\n' \) | sort
  find . -type f -print0 | sort -z | xargs -0 -r sha256sum
}
found=$(list "$1")
if [ "$#" = 1 ]; then printf "%s\n" "$found"; else printf "%s\n" "$found" | diff "$2" - >&2; fi
