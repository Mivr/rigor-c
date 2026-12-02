#!/bin/bash
# grade_tree.sh GRADE_DIR [buck2 flags...]: run grade.bxl over the tree a Python grade (--engine graph) left in GRADE_DIR
# BUCK2 is the pinned buck2, RIGOR_BINARY the statically linked C rigor. The tree needs rules.patch, which this applies once.
set -euo pipefail
here=$(dirname "$(realpath "$0")") work=$(realpath "$1"); shift
tree=$work/tree inputs=$work/tree/grade/inputs
mkdir -p "$inputs/third_party"
[ -e "$tree/gate/rules/grade.bxl" ] || (cd "$tree/gate" && patch -s -p1 < "$here/rules.patch")
cp --remove-destination "$here/grade.bxl" "$tree/gate/rules/"
cp --remove-destination "${RIGOR_BINARY:?}" "$inputs/rigor"
cp --remove-destination "$work"/approvals.resolved.json "$work"/inputs/TASK.toml "$work"/inputs/product/policy.toml "$inputs/"
for name in expected-tests.json expected-tests.previous.json ram-budget.toml; do
  [ ! -f "$work/inputs/product/$name" ] || cp --remove-destination "$work/inputs/product/$name" "$inputs/"
done
(cd "$tree/gate/third_party" && find . \( -name 'ALLOWED_*' -o -name RESERVED_PREFIXES -o -name REGISTRATION_CALLS -o -name 'LIFETIME*' \) \
  -exec cp --remove-destination --parents {} "$inputs/third_party/" \;)
(cd "$inputs" && rm -f BUCK && find . -type f -printf 'export_file(name = "%P", visibility = ["PUBLIC"], mode = "reference")\n' | sort > ../BUCK.new && mv ../BUCK.new BUCK)
trusted=()
for target in lvgl:lvgl mbedtls:mbedtls tls_peer:tls_peer; do trusted+=(--trusted "gate//third_party/$target"); done
cd "$tree/product"
exec env -i HOME="$work/home" PATH=/usr/bin:/bin LANG=C.UTF-8 TMPDIR="$work/tmp" "${BUCK2:?}" bxl --target-platforms toolchains//:linux_release \
  --event-log "$work/bxl.json-lines.gz" "$@" gate//rules:grade.bxl:grade -- --inputs project//grade/inputs "${trusted[@]}"
