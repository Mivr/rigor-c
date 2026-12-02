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
jobs=""
for source in "$here"/src/*.c; do
  object="$out/obj/$(basename "$source" .c).o"
  # shellcheck disable=SC2086
  "$cc" $flags $sealed -I"$here/src" -I"$here/command" -c "$source" -o "$object" &
  jobs="$jobs $!"
  objects="$objects $object"
done
scan_objects=""
for source in "$here"/scan/*.c; do
  object="$out/obj/scan-$(basename "$source" .c).o"
  # shellcheck disable=SC2086
  "$cc" $flags $sealed -I"$here/src" -I"$here/scan" -c "$source" -o "$object" &
  jobs="$jobs $!"
  scan_objects="$scan_objects $object"
done
failed=0
for job in $jobs; do
  wait "$job" || failed=1
done
[ "$failed" -eq 0 ] || { echo "cc_build.sh: compilation failed" >&2; exit 1; }
library_objects="$(echo "$objects" | tr ' ' '\n' | grep -v '/main\.o$' | tr '\n' ' ')"
scan_library_objects="$(echo "$scan_objects" | tr ' ' '\n' | grep -v '/scan-main\.o$' | tr '\n' ' ')"
tool_objects=""
tool_mains=""
command_objects=""
jobs=""
for source in "$here"/command/*.c "$here"/generate/*.c "$here"/mutate/*.c; do
  [ -e "$source" ] || continue
  object="$out/obj/$(basename "$(dirname "$source")")-$(basename "$source" .c).o"
  # shellcheck disable=SC2086
  "$cc" $flags $sealed -I"$here/src" -I"$here/scan" -I"$here/command" -I"$here/generate" -I"$here/mutate" -c "$source" -o "$object" &
  jobs="$jobs $!"
  case "$source" in
    */command/*) command_objects="$command_objects $object" ;;
    *_main.c) tool_mains="$tool_mains $object" ;;
    *) tool_objects="$tool_objects $object" ;;
  esac
done
for job in $jobs; do
  wait "$job" || failed=1
done
[ "$failed" -eq 0 ] || { echo "cc_build.sh: compilation failed" >&2; exit 1; }
# shellcheck disable=SC2086
"$cc" $link -o "$out/rigor" $objects $command_objects $scan_library_objects -lm
# shellcheck disable=SC2086
"$cc" $flags $sealed $link -I"$here/src" -I"$here/command" -o "$out/command-probe" "$here/tests/command/probe.c" $command_objects $scan_library_objects \
  $library_objects -lm
for main_object in $tool_mains; do
  name="$(basename "$main_object" _main.o)"
  # shellcheck disable=SC2086
  "$cc" $link -o "$out/${name#*-}" "$main_object" $tool_objects $scan_library_objects $library_objects -lm
done
# shellcheck disable=SC2086
"$cc" $link -o "$out/rigor-scan" $scan_objects $library_objects -lm
# shellcheck disable=SC2086
"$cc" $flags $sealed $link -I"$here/src" -I"$here/scan" -o "$out/scan-probe" "$here/tests/scan/probe.c" $scan_library_objects $library_objects -lm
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
