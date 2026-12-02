# The results of one grade with only what differs between two runs of the same code made equal.
def settled: if type == "object" then del(.seconds, .executed_actions, .cached_actions, .stderr_tail) | map_values(settled) elif type == "array" then map(settled) else . end;
def product: map(select((type == "array" and (.[0] | tostring | startswith("gate/"))) | not));
def named($names): if type == "string" then reduce $names[] as $n (.; split($n.value) | join("<\($n.key)>"))
    | gsub("[^ \"']*/(rigor-canaries\\.[A-Za-z0-9_]+/[^/]+|canary-[a-z0-9-]+\\.[A-Za-z0-9]{6})/"; "<scratch>/")
  elif type == "object" then map_values(named($names)) elif type == "array" then map(named($names)) else . end;
[inputs | {file: (input_filename | split("/") | if .[-2] == "results" then .[-1] else "verdict" end), result: .}] as $all
| [$all[] | select(.file | IN("clone.json", "assemble.json")) | .result.metadata // {} | to_entries[] | select((.key | IN("base", "head", "merge_base", "gate_sha")) and .value)] as $names
| $all[] | .result |= (
  del(.core_sha256) | if .metadata then .metadata |= settled else . end
  | if .gate == "assemble" and .metadata.manifest then .metadata.manifest |= product else . end
  | if .metadata.gate_metadata.assemble.manifest then .metadata.gate_metadata.assemble.manifest |= product else . end
  | named($names))
