# The reasons a verdict is not what the canary's expect.json says, one a line, and then `judged`. The inputs are the result files.
# Beyond the expectation, the verdict must be whole: the gates of gate/order.txt in their order (a part of them when `gates` names the
# ones that were asked for), each with a known status, and for each that ran a result file with the same status.
def only($name): if length == 1 then .[0] else error("\($name) holds \(length) documents") end;
($expect | only("expect.json")) as $want | ($verdict | only("the verdict")) .core as $core | [inputs] as $results
| ($order | split("\n") | map(select(. != ""))) as $known | [$core.gates[].id] as $ids
| (if $gates == "" then $known else [$known[] | select(IN($ids[]))] end) as $listed
| ($core.gates | map(select(.status != "NOT_RUN") | {(.id): .status}) | add // {}) as $ran
| ($results | map({(.gate): .status}) | add // {}) as $told
| ($results | map({(.gate): ([.findings[] | select(.severity == "error") | .rule] | unique)}) | add // {}) as $rules
| ($core.gates | map(select(.status == "FAIL") | {(.id): ($rules[.id] // [])}) | add // {}) as $failed
| [$core.gates[] | select(.status == "NOT_RUN") | .id] as $not_run
| [ (select($ids != $listed or ($gates | split(",")) - $ids != [] and $gates != "" or $ids == []) | "the verdict lists the gates \($ids), expected \($listed)"),
    ($core.gates[] | select(.status | IN("PASS", "FAIL", "NOT_RUN") | not) | "\(.id) has the status \(.status)"),
    (select($ran != $told or ($results | length) != ($told | length)) | "the verdict and the result files differ: \($ran | to_entries - ($told | to_entries)) against \($told | to_entries - ($ran | to_entries))"),
    (if $want.control == true or $want.verify != null then
       select($core.overall != "PASS" or $code != 0 or $failed != {} or $not_run != [])
       | "must PASS: overall \($core.overall), exit \($code), failed \($failed), not run \($not_run)"
     else
       (select($core.overall == "PASS" and $tripwire != "") | "tripwire \($tripwire) is green: \($want.fail | keys | join(", ")) is blind"),
       (select($failed != ($want.fail | map_values(sort))) | "failed \($failed), expected \($want.fail)"),
       (select(($not_run | sort) != ($want.not_run // [] | sort)) | "not run \($not_run), expected \($want.not_run // [])"),
       (select($code != ($want.exit // 1)) | "exit \($code), expected \($want.exit // 1)"),
       (select($core.overall != "FAIL") | "overall \($core.overall)")
     end) ] as $reasons
| $reasons[],
  (select($reasons != []) | $results[] | select(any(.findings[]; .rule == "internal-error")) | "internal error of \(.gate): \(.metadata.error | tostring | gsub("\\s+"; " ") | .[:500])"),
  "judged"
