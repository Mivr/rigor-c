# jq -n -f judge.jq --slurpfile expect expect.json --slurpfile verdict verdict.json --slurpfile results all-results.json
#       --argjson code N: the reasons this canary is not what expect.json says, one per line; nothing when it is.
$expect[0] as $want | ($verdict[0].core // {gates: [], overall: "none"}) as $core
| ($want.control == true or $want.verify != null) as $green
| ["absent", "bypass", "contains", "control", "description", "exit", "fail", "not_run", "pending", "verify"] as $keys
| ($results | map({key: .gate, value: ([.findings[] | select(.severity == "error") | .rule] | unique)}) | from_entries) as $rules
| ($core.gates | map(select(.status == "FAIL") | {key: .id, value: ($rules[.id] // [])}) | from_entries) as $failed
| [$core.gates[] | select(.status == "NOT_RUN") | .id] as $not_run
| (($want | keys) - $keys | select(length > 0) | "expect.json: unknown keys \(.)"),
  (if $green then
     (select($core.overall != "PASS" or $code != 0) | "must PASS: overall \($core.overall), exit \($code), failed \($failed), not run \($not_run)")
   elif $want.fail == null then "expect.json: a canary needs `fail` or `verify`"
   else
     (select($failed != ($want.fail | map_values(unique))) | "failed \($failed), expected \($want.fail)"),
     (select(($not_run | sort) != ($want.not_run // [] | sort)) | "not run \($not_run), expected \($want.not_run // [])"),
     (select($code != ($want.exit // 1)) | "exit \($code), expected \($want.exit // 1)"),
     (select($core.overall != "FAIL") | "overall \($core.overall)")
   end)
