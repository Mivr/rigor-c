# What canary/pack grades: the line `selection TEXT`, the line `uncached ID`, and `grade ID` for each canary in the order they start: the
# controls, the uncached one, and the others, the ones that run the most gates first. The inputs are the expect.json files of the whole pack. Refuses a pack or
# a selection that would leave something out.
def refuse: "pack: \(.)\n" | halt_error(2);
def keys_known: ["absent", "bypass", "contains", "control", "description", "exit", "fail", "not_run", "pending", "verify"];
(reduce inputs as $expect ({}; .[input_filename | split("/")[-2]] += [$expect])) as $read
| ($read | keys) as $ids | ($read | map_values(.[0])) as $pack
| if $ids == [] then "the pack is empty" | refuse else . end
| ($names | split("\n") | map(select(. != ""))) as $directories
| if $ids != ($directories | sort) or any($read[]; length != 1) then "not every directory of the pack has one expect.json" | refuse else . end
| ($pack[] | (keys - keys_known | select(. != []) | "expect.json: unknown keys \(.)" | refuse)),
  ($pack | to_entries[] | select(.value.fail == null and .value.verify == null and .value.control != true) | "\(.key)/expect.json: a canary needs `fail` or `verify`" | refuse),
  ( [$ids[] | select($pack[.].control == true)] as $controls
  | ($only | split("\n") | map(select(. != ""))) as $only
  | ($selection | split("\n") | map(gsub("^\\s+|\\s+$"; "") | select(. != ""))) as $listed
  | (if $select != "" then $listed else $only end) as $named
  | (if $named == [] and $select == "" then $ids else [$ids[] | select(IN($named[]))] end) as $chosen
  | (if $uncached != "" then $uncached elif $tripwires then ($ids | .[$day % length]) else "weak-test" end) as $uncached
  | if $only != [] and $select != "" then "--only and --select exclude each other" | refuse
    elif $named - $ids != [] then "unknown canaries: \($named - $ids)" | refuse
    elif $select != "" and $controls - $chosen != [] then "\($select) leaves out controls: \($controls - $chosen)" | refuse
    elif $ids | index($uncached) == null then "there is no canary \($uncached) to grade --uncached" | refuse
    else . end
  | (($order | split("\n") | map(select(. != ""))) - ["toolchain"] - [$pack[] | select(.pending == null and .control != true) | .fail // {} | keys[]]) as $blind
  | if ($tripwires or $only != [] | not) and $blind != [] then "no live canary expects these gates to fail: \($blind)\n" | halt_error(1) else . end
  | (if $select != "" then "--select \($select)" elif $only != [] then "--only" else "the whole pack" end) as $source
  | ($chosen | index($uncached) != null) as $cold
  | "selection grading \($chosen | length) of \($ids | length) canaries (\($source)), skipping \(($ids | length) - ($chosen | length)); uncached: \(if $cold then $uncached else "none (\($uncached) is not selected)" end)",
    "uncached \($uncached)",
    ($chosen | sort_by($pack[.].control != true, . != $uncached, ($pack[.] | if .verify then 0 else .not_run // [] | length + 1 end), .)[] | "grade \(.)") )
