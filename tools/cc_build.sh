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
  objects="$objects $out/obj/$(basename "$source" .c).o"
done
# At most JOBS compilers at a time (default 6).
export cc flags sealed here out
printf '%s\n' "$here"/src/*.c | xargs -P "${JOBS:-6}" -I '{}' \
  sh -c '"$cc" $flags $sealed -I"$here/src" -c "$1" -o "$out/obj/$(basename "$1" .c).o"' sh '{}' ||
  { echo "cc_build.sh: compilation failed" >&2; exit 1; }
# shellcheck disable=SC2086
"$cc" $link -o "$out/rigor" $objects -lm
library_objects="$(echo "$objects" | tr ' ' '\n' | grep -v '/main\.o$' | tr '\n' ' ')"
helpers=""
for helper in "$here"/tests/*.c; do
  case "$helper" in *_test.c) continue ;; esac
  [ -e "$helper" ] || continue
  # shellcheck disable=SC2086
  "$cc" $flags $sealed -I"$here/src" -I"$here/tests" -c "$helper" -o "$out/obj/test-$(basename "$helper" .c).o"
  helpers="$helpers $out/obj/test-$(basename "$helper" .c).o"
done
for test_source in "$here"/tests/*_test.c; do
  [ -e "$test_source" ] || continue
  name="$(basename "$test_source" .c)"
  # shellcheck disable=SC2086
  "$cc" $flags $sealed $link -I"$here/src" -I"$here/tests" -o "$out/$name" "$test_source" $helpers $library_objects -lm
done
echo "$out/rigor"
