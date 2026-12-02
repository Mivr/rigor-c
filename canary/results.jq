# The result files and the verdict of one grade, with only what differs between any two runs of the same code made equal, and only where
# it lives. Under `metadata`: the clock, the action counts and Buck2's stderr, of which the type stays, the name of the scratch directory, and
# the gate's own files in the manifest of `assemble`. In a verdict: core_sha256. Everywhere: the commit ids of the generated repository and of the gate, by their
# name. A grade that holds two ids for one name is refused.
def named($names): if type == "string" then reduce $names[] as $name (.; split($name.value) | join("<\($name.key)>"))
  elif type == "array" then map(named($names)) elif type == "object" then map_values(named($names)) else . end;
def settled: if type == "object" then with_entries(if .key | IN("seconds", "executed_actions", "cached_actions", "stderr_tail") then .value |= type else .value |= settled end)
  elif type == "array" then map(settled) elif type == "string" and contains("rigor-canaries.") then gsub("rigor-canaries\\.[A-Za-z0-9_]+"; "rigor-canaries.<scratch>") else . end;
def of_the_product: if type == "array" then map(select((type == "array" and (.[0] | tostring | startswith("gate/"))) | not)) else . end;
[inputs | {file: (input_filename | split("/") | if .[-2] == "results" then "results/\(.[-1])" else "verdict" end), document: .}] as $all
| [$all[] | if .file | IN("results/clone.json", "results/assemble.json") then .document.metadata // {} elif .file == "verdict" then .document.core.inputs else empty end
   | to_entries[] | select((.key | IN("base", "head", "merge_base", "gate_sha")) and (.value | type) == "string" and (.value | test("^[0-9a-f]{40}$"))) | {key, value}] | unique as $names
| if ($names | map(.key) | unique | length) != ($names | length) then error("two commit ids for one name: \($names)") else . end
| if ($all | map(.file) | unique | length) != $files or ($all | length) != $files then error("\($files) files hold \($all | length) documents") else . end
| $all[] | .document |= (
    if .gate == "assemble" and .metadata.manifest then .metadata.manifest |= of_the_product else . end
    | if .metadata.gate_metadata.assemble.manifest then .metadata.gate_metadata.assemble.manifest |= of_the_product else . end
    | if .metadata then .metadata |= settled else . end | named($names))
| if .file == "verdict" then del(.document.core_sha256) else . end
