# From one workflow (as JSON) to its jobs: [{name, steps: [{name, run}]}]. Anything this does not know is an error, never skipped.
def only($allowed; $what): (keys - $allowed) as $extra | if $extra == [] then . else error("\($what): unknown \($extra | join(", "))") end;
def fill($matrix): reduce ($matrix | to_entries[]) as $entry (.; gsub("\\$\\{\\{ *matrix\\.\($entry.key) *\\}\\}"; $entry.value | tostring))
  | if contains("${{") then error("an expression ci/local does not know: \(.)") else . end;
def checkout: "Check out the commit (plain git, no third-party action)";
only(["name", "on", "true", "permissions", "concurrency", "jobs"]; "workflow")
| if ((.on // .["true"]) | has("pull_request")) then . else error("the workflow does not run for pull requests") end
| .name as $workflow
| [.jobs | to_entries[] | .key as $job | .value
   | if $job | test("^[A-Za-z_][A-Za-z0-9_-]*$") then . else error("job \($job): not a name GitHub takes") end
   | only(["runs-on", "timeout-minutes", "strategy", "steps"]; "job \($job)")
   | if .["runs-on"] == "ubuntu-24.04" then . else error("job \($job): runs on \(.["runs-on"])") end
   | (.strategy // {} | only(["fail-fast", "matrix"]; "strategy") | .matrix // {include: [{}]} | only(["include"]; "matrix") | .include) as $matrix
   | (.steps | map(only(["name", "run"]; "step of \($job)"))) as $steps
   | if $steps[0].name == checkout and ($steps[1:] | length) > 0 then . else error("job \($job): no checkout step first, or nothing after it") end
   | $matrix[] as $values
   | {name: ([$workflow, $job] + [$values[] | tostring] | join("-") | gsub("[^A-Za-z0-9_.-]"; "_")),
      steps: [$steps[1:][] | {name: (.name | fill($values)), run: (.run | fill($values))}]}]
