#!/bin/sh
# grade_judge.sh OUT RIGOR GATE MANIFEST TABLE [NAME=ARCHIVE...]: one judge as a Buck2 action.
# OUT is the output directory: `exit` (the judge's exit code), `log`, `result.json` unless the judge says NOT_RUN, and `table`
# when TABLE is "table". Each ARCHIVE is unpacked as NAME, for directories whose file names Buck2 cannot hold; @UNPACKED@ in
# the manifest is where. Anything but a judgement fails the action, which Buck2 does not cache.
set -u
out=$1 rigor=$2 gate=$3 manifest=$4 table=$5
shift 5
refuse() {
  echo "grade_judge.sh: $gate: $*" >&2
  exit 1
}
unpacked=${BUCK_SCRATCH_PATH:?}/unpacked
mkdir -p "$out" "$unpacked" || refuse "cannot make its directories"
for item in "$@"; do
  mkdir "$unpacked/${item%%=*}" && tar -xf "${item#*=}" -C "$unpacked/${item%%=*}" || refuse "cannot unpack $item"
done
sed "s|@UNPACKED@|$unpacked|g" "$manifest" > "$unpacked/manifest.json" || refuse "cannot write its manifest"
set -- judge "$gate" --root "" --inputs "$unpacked/manifest.json" --out "$out/result.json"
[ -z "$table" ] || set -- "$@" --output "$table=$out/$table"
"$rigor" "$@" > "$out/log" 2>&1
code=$?
case $code in
  0 | 2) [ -f "$out/result.json" ] || refuse "exit $code without a result: $(cat "$out/log")" ;;
  1) [ -f "$out/result.json" ] || grep -qxF "$gate NOT_RUN" "$out/log" || refuse "exit 1 without a word: $(cat "$out/log")" ;;
  *) refuse "exit $code: $(cat "$out/log")" ;;
esac
echo "$code" > "$out/exit"
