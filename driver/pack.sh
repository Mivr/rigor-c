#!/bin/bash
# pack.sh PACK: grade.bxl over every tree a kept canary pack left (PACK/<id>/grade), compared with the Python engine's results
set -uo pipefail
here=$(dirname "$(realpath "$0")"); export here
one() {
  work=$1
  "$here/grade_tree.sh" "$work" > "$work/bxl.out" 2> "$work/bxl.err" || echo "EXIT $? $work"
  (cd "$work/tree/product" && env -i HOME="$work/home" PATH=/usr/bin:/bin "$BUCK2" kill) > /dev/null 2>&1
  python3 -I -B "$here/compare.py" "$work" "$work/bxl.out" | sed "s#^#$(basename "$(dirname "$work")") #"
}
export -f one
for tree in "$1"/*/grade/tree/product; do echo "${tree%/tree/product}"; done | xargs -P "${JOBS:-3}" -I{} bash -c 'one {}'
