#!/bin/sh
# elf_check.sh READELF PAGE LIB OUT EXPORT...: copy LIB to OUT when it is an AArch64 shared object whose LOAD segments are aligned
# to a multiple of PAGE and whose dynamic symbol table defines exactly the EXPORTs
set -eu
readelf=$1 page=$2 lib=$3 out=$4; shift 4
refuse() { echo "$lib: $1" >&2; exit 1; }
text=$("$readelf" --wide --file-header --program-headers --dyn-syms "$lib" 2>&1) || refuse "unreadable: $text"
case $text in *warning:*) refuse "malformed: $(echo "$text" | grep warning:)" ;; esac
echo "$text" | grep -q '^ *Type: *DYN ' || refuse "not a shared object"
echo "$text" | grep -q '^ *Machine: *AArch64$' || refuse "not AArch64"
echo "$text" | sed -n 's/^ *LOAD  *\(0x[0-9a-f]*\)  *\(0x[0-9a-f]*\) .* \(0x[0-9a-f]*\)$/\1 \2 \3/p' | {
  segments=0
  while read -r offset address align; do
    segments=$((segments + 1))
    [ $((align >= page && (align & (align - 1)) == 0 && align % page == 0)) = 1 ] || refuse "LOAD at $offset is aligned to $align"
    [ $((offset % align == address % align)) = 1 ] || refuse "LOAD at $offset disagrees with its address $address"
  done
  [ "$segments" -gt 0 ] || refuse "no LOAD segment"
}
defined=$(echo "$text" | sed -n '/^Symbol table/,$p' | awk '$1 ~ /^[0-9]+:$/ && $7 != "UND" { print $8 }' | LC_ALL=C sort)
wanted=$(printf '%s\n' "$@" | LC_ALL=C sort)
[ "$defined" = "$wanted" ] || refuse "defines '$defined', expected '$wanted'"
cp "$lib" "$out"
