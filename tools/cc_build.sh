#!/bin/sh
# Build rigor-c with a plain compiler, without Buck2 (CI, or a host without the farm):
#   tools/cc_build.sh [release|san] [OUT_DIR]
# The flags are those of rules/c.bzl; keep the two in step.
set -eu
mode="${1:-release}"
out="${2:-out/$mode}"
cc="${CC:-cc}"
here="$(cd "$(dirname "$0")/.." && pwd)"
sealed="-std=c17 -Wall -Wextra -Wpedantic -Werror -Wconversion -Wsign-conversion -Wshadow -Wcast-qual -Wcast-align
 -Wcast-function-type -Wvla -Wexpansion-to-defined -Wframe-larger-than=512 -Wformat=2 -Wnull-dereference
 -Wimplicit-fallthrough"
case "$mode" in
  release) flags="-O2 -ftrivial-auto-var-init=zero -fstrict-flex-arrays=3"; link="" ;;
  san) flags="-O1 -g -fsanitize=address,undefined,leak -fno-sanitize-recover=all -fno-omit-frame-pointer"
       link="-fsanitize=address,undefined,leak" ;;
  *) echo "cc_build.sh: mode must be release or san" >&2; exit 2 ;;
esac
mkdir -p "$out/obj"
objects=""
for source in "$here"/src/*.c; do
  object="$out/obj/$(basename "$source" .c).o"
  # shellcheck disable=SC2086
  "$cc" $flags $sealed -I"$here/src" -c "$source" -o "$object" &
  objects="$objects $object"
done
wait
# shellcheck disable=SC2086
"$cc" $link -o "$out/rigor" $objects
for test_source in "$here"/tests/*_test.c; do
  [ -e "$test_source" ] || continue
  name="$(basename "$test_source" .c)"
  library_objects="$(echo "$objects" | tr ' ' '\n' | grep -v '/main\.o$' | tr '\n' ' ')"
  # shellcheck disable=SC2086
  "$cc" $flags $sealed $link -I"$here/src" -o "$out/$name" "$test_source" $library_objects
done
echo "$out/rigor"
