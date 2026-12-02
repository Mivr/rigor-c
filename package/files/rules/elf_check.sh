#!/bin/bash
# elf_check.sh READELF PAGE LIB OUT EXPORT...: copy LIB to OUT when it is an AArch64 shared object whose LOAD segments are aligned to a
# multiple of PAGE and whose dynamic symbol table defines exactly the EXPORTs. READELF is llvm-readelf, whose every warning is a refusal.
set -euo pipefail
export LC_ALL=C
readelf=$1 page=$2 lib=$3 out=$4
shift 4
refuse() { echo "${lib##*/}: $1" >&2; exit 1; }

text=$("$readelf" --wide --file-header --program-headers --dyn-syms "$lib" 2>&1 && echo end) || refuse "llvm-readelf cannot read it: $text"
text=${text%end} # with the line breaks that the table ends in
[[ "$text" != *warning:* ]] || refuse "malformed: $(grep -o 'warning: .*' <<< "$text")"
headers=${text%%$'\n Section to Segment mapping:'*} symbols=${text#*$'\nSymbol table '}
kind=$(sed -n 's/^  \(Class\|Data\|Type\|Machine\):  *//p' <<< "$headers" | paste -s -d ,)
[ "$kind" = "ELF64,2's complement, little endian,DYN (Shared object file),AArch64" ] || refuse "not an AArch64 shared object: $kind"

segments=$(sed -n 's/^  LOAD  *\(0x[0-9a-f]*\) \(0x[0-9a-f]*\) .* \(0x[0-9a-f]*\)$/\1 \2 \3/p' <<< "$headers")
[ -n "$segments" ] || refuse "no LOAD segment"
while read -r offset address align; do
  ((align >= page && (align & (align - 1)) == 0 && align % page == 0)) || refuse "LOAD at $offset is aligned to $((align)), not $page"
  ((((offset ^ address) & (align - 1)) == 0)) || refuse "LOAD at $offset disagrees with its address $address modulo $((align))"
done <<< "$segments"

# The table as llvm-readelf prints it: its title with the number of entries, the column titles, then a line for each entry. A name with
# a space has too many words, and one with a line break makes one line too many.
defined=$(printf '%s' "$symbols" | awk '
  NR == 1 { entries = $(NF - 1); next }
  NR == 2 { next }
  $7 != "UND" && NF > 8 { exit 1 }
  { entries -= 1 }
  $7 != "UND" && NF == 8 { print $8 }
  END { if (entries != 0) exit 1 }' | sort) || refuse "the dynamic symbols cannot be read: $symbols"
wanted=$(printf '%s\n' "$@" | sort)
[ "$defined" = "$wanted" ] || refuse "exports [$(paste -s -d ' ' <<< "$defined")], expected [$(paste -s -d ' ' <<< "$wanted")]"
cat "$lib" > "$out"
