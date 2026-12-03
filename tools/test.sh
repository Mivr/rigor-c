#!/bin/sh
# Run every test of a build directory made by tools/cc_build.sh:  tools/test.sh OUT_DIR
set -eu
out="$1"
here="$(cd "$(dirname "$0")/.." && pwd)"
(cd "$here/tests" && sha256sum -c --quiet vectors.sums)
# shellcheck disable=SC2016 # the script of sh has its own variables
printf '%s\n' "$out"/*_test | xargs -P "${JOBS:-6}" -I '{}' sh -c 'code=0; said="$("$1" "$2" 2>&1)" || code=$?; echo "== $(basename "$1")
$said"; exit "$code"' sh '{}' "$here/tests"
prove "$here/tests/judge_archives"
prove -j 2 "$here/tests/replay_test" "$here/oracle/run" :: "$out" &
beside=$! code=0
prove -j 2 -e "$here/tests/command/real_signer $out" "$here"/tests/cases/command/*.cases &
signer=$!
prove -j "${JOBS:-6}" -e "$here/tests/replay $out" "$here"/tests/cases/*/*.cases || code=1
wait "$beside" || code=1
wait "$signer" || code=1
[ "$code" = 0 ]
python3 -I "$here/tests/tool_cases.py" run --bin "$out"
python3 -I "$here/tests/grade_faults.py" run --rigor "$out/rigor"
python3 -I "$here/tests/lane_faults.py" run --rigor "$out/rigor"
python3 -I "$here/tests/grade_choices.py" run --rigor "$out/rigor"
python3 -I "$here/tests/grade_runs.py" run --rigor "$out/rigor"
python3 -I "$here/tests/differences.py" run --rigor "$out/rigor"
python3 -I "$here/tests/scan/probe.py" run --probe "$out/scan-probe"
python3 -I "$here/tests/scan/replay.py" run --scanner "$out/rigor-scan"
if [ -e "$out/opens.so" ]; then # a release build: the sanitizers do not go with it
  "$here/oracle/trace_test" "$out"
  python3 -I "$here/tests/grade_looks.py" run --rigor "$out/rigor" --failing "$out/failing.so"
  prove "$here/tests/judge_looks" :: "$out"
fi
