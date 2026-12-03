#!/bin/sh
# Run every test of a build directory made by tools/cc_build.sh:  tools/test.sh OUT_DIR
set -eu
out="$1"
here="$(cd "$(dirname "$0")/.." && pwd)"
for test_binary in "$out"/*_test; do
  [ -e "$test_binary" ] || continue
  echo "== $(basename "$test_binary")"
  "$test_binary" "$here/tests"
done
python3 -I "$here/tests/differential.py" run --rigor "$out/rigor"
python3 -I "$here/tests/tool_cases.py" run --bin "$out"
python3 -I "$here/tests/command_cases.py" run --rigor "$out/rigor"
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
  python3 -I "$here/tests/judge_looks.py" run --rigor "$out/rigor" --failing "$out/failing.so"
fi
if [ -e "$here/oracle/run.py" ]; then
  python3 -I "$here/oracle/run.py" --rigor "$out/rigor" --report "$out/oracle-report.txt"
fi
