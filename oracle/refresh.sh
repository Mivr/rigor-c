#!/bin/sh
# Copy the golden judge cases and tools/pack_compare.py of one c-rigor-gate commit into oracle/:
#   oracle/refresh.sh GATE_CHECKOUT [COMMIT]
# GATE_CHECKOUT is any clone of Mivr/c-rigor-gate (it is only read: git archive, no checkout, no worktree);
# COMMIT defaults to its origin/main. The commit's full sha is written to oracle/GATE_COMMIT.
set -eu
gate="$1"
commit="$(git -C "$gate" rev-parse --verify "${2:-origin/main}^{commit}")"
here="$(cd "$(dirname "$0")" && pwd)"
rm -rf "$here/judges"
mkdir -p "$here/judges"
git -C "$gate" archive "$commit" gate/tests/fixtures/judges | tar -x -C "$here/judges" --strip-components=4
git -C "$gate" show "$commit:tools/pack_compare.py" > "$here/pack_compare.py"
echo "$commit" > "$here/GATE_COMMIT"
echo "oracle: $(find "$here/judges" -path '*/manifests/*.json' | wc -l) golden judgements from c-rigor-gate $commit"
