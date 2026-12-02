#!/bin/bash
# apk_check.sh APK LIB MANIFEST.apk CERT_SHA256 ENTRIES CLASSES EXPORTS: the signed APK against its declaration. MANIFEST.apk is the declared
# manifest linked by aapt2; ENTRIES, CLASSES and EXPORTS are sorted lists, one per line. AAPT2, ZIPALIGN, APKSIGNER, DEXDUMP, READELF: commands.
set -uo pipefail
export LC_ALL=C
apk=$1 lib=$2 declared=$3 certificate=$4 entries=$5 classes=$6 exports=$7
here=$(dirname "$(realpath "$0")") work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
bad() { sed "s/^/  [$1] /" >> "$work/problems"; }
compare() { # compare CHECK WORD EXPECTED FOUND: one line for each line only in one of the sorted lists
  uniq -d "$4" | sed "s|^|repeated $2 |" | bad "$1"
  comm -13 "$3" <(uniq "$4") | sed "s|^|unexpected $2 |" | bad "$1"
  comm -23 "$3" <(uniq "$4") | sed "s|^|missing $2 |" | bad "$1"
}
zipinfo -1 "$apk" > "$work/names" 2> "$work/log" || { echo "unreadable: $(head -n 1 "$work/log")"; exit 1; }
sort "$work/names" -o "$work/names"
compare entries entry "$entries" "$work/names"
if grep -qx "lib/arm64-v8a/$lib" "$work/names"; then
  unzip -Z "$apk" "lib/arm64-v8a/$lib" | grep -q ' stor ' || echo "$lib is compressed, it must be stored" | bad library
  unzip -p "$apk" "lib/arm64-v8a/$lib" > "$work/$lib"
  mapfile -t symbols < "$exports"
  said=$("$here/elf_check.sh" "$READELF" 16384 "$work/$lib" "$work/accepted" "${symbols[@]}" 2>&1) || echo "refused: $said" | tr '\n' ' ' | sed 's/$/\n/' | bad library
fi
if grep -qx classes.dex "$work/names"; then
  unzip -p "$apk" classes.dex > "$work/classes.dex"
  if [ "$(od -An -tu4 -j32 -N4 "$work/classes.dex" | tr -d ' ')" = "$(stat -c %s "$work/classes.dex")" ] && $DEXDUMP "$work/classes.dex" > "$work/dex" 2> "$work/log"; then
    sed -n "s|^  Class descriptor  : 'L\(.*\);'\$|\1|p" "$work/dex" | tr / . | sort > "$work/classes"
    compare dex class "$classes" "$work/classes"
  else echo "classes.dex: $(tail -n 1 "$work/log")" | bad dex; fi
fi
$ZIPALIGN -c -P 16 -v 4 "$apk" > "$work/log" 2>&1 || echo "zipalign refused it: $(grep -v OK "$work/log" | tail -n 2 | tr '\n' ' ')" | bad zipalign
if $APKSIGNER verify --verbose --print-certs --min-sdk-version 28 "$apk" > "$work/log" 2>&1; then
  grep -qx 'Number of signers: 1' "$work/log" || echo "not exactly one signer" | bad signature
  grep -q '^Verified using v[23] scheme.*: true$' "$work/log" || echo "neither the v2 nor the v3 scheme" | bad signature
  found=$(sed -n 's/^Signer #.*certificate SHA-256 digest: //p' "$work/log")
  [ "$found" = "$(tr -d '\n' < "$certificate")" ] || echo "signer certificate SHA-256 is [$found]" | bad signature
else echo "apksigner verify refused it: $(grep -v '^WARNING' "$work/log" | head -n 2 | tr '\n' ' ')" | bad signature; fi
$AAPT2 dump xmltree --file AndroidManifest.xml "$declared" > "$work/xml.1" && $AAPT2 dump xmltree --file AndroidManifest.xml "$apk" > "$work/xml.2" || echo "aapt2 dump failed" | bad manifest
cmp -s "$work/xml.1" "$work/xml.2" || echo "the manifest differs from the declaration: $(diff "$work/xml.1" "$work/xml.2" | sed -n '2,3p' | tr '\n' ' ')" | bad manifest
[ ! -s "$work/problems" ] || { cat "$work/problems"; exit 1; }
