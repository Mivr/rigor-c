#include "sim_judge.h"

#include "applicability_table.h"
#include "json_write.h"
#include "judge_optional.h"
#include "plan_failed.h"
#include "role_judge.h"
#include "sim.h"

#include <string.h>

enum sim_frames { TASK_FRAMES = 1, POLICY_FRAMES = 2, SPEC_FRAMES = 1 };

struct sim_paths {
    const char *policy;
    const char *facts;
    const char *results;
};

static bool compile_patterns(struct arena *arena, struct sim_patterns *patterns)
{
    return regex_compile(arena, "[A-Za-z0-9_.-]*//[A-Za-z0-9_./+-]*:[A-Za-z0-9_.+-]+", &patterns->label) &&
           regex_compile(arena, "[A-Za-z0-9_][A-Za-z0-9_.-]*", &patterns->name) &&
           regex_compile(arena, "pass|fail sim-[a-z-]+", &patterns->verdict);
}

static struct json_value *target_row(struct arena *arena, const struct sim_result *result)
{
    static const char *const copied[] = {"count", "seeds_run", "distinct_hashes"};
    struct json_value *row = json_new(arena, JSON_OBJECT);
    for (size_t i = 0; i < sizeof copied / sizeof copied[0]; i++) {
        json_put_literal(arena, row, copied[i], json_get_literal(result->stats, copied[i]));
    }
    json_put_literal(arena, row, "failures", json_integer(arena, (long long)result->failures->count));
    if (result->soak != NULL) {
        json_put_literal(arena, row, "soak_days", json_get_literal(result->soak, "days"));
    }
    return row;
}

static bool seed_digest(struct sim_run *run, struct json_value **digest)
{
    struct arena *arena = run->context->arena;
    struct json_value *rows = json_new(arena, JSON_ARRAY);
    struct text bytes;
    for (size_t i = 0; i < run->results.count; i++) {
        const struct sim_result *result = &run->results.items[i];
        struct json_value *row = json_new(arena, JSON_ARRAY);
        json_append(arena, row, json_string(arena, result->label));
        json_append(arena, row, json_string(arena, result->rows.sha));
        json_append(arena, row, json_string(arena, result->release.sha));
        if (result->soak != NULL) {
            json_append(arena, row, json_string(arena, result->soak_sha));
        }
        json_append(arena, rows, row);
    }
    if (!json_canonical_bytes(arena, rows, &bytes, run->context->failure)) {
        return false;
    }
    *digest = rows->count == 0 ? json_new(arena, JSON_NULL) : json_string(arena, sim_sha(arena, bytes));
    return true;
}

static bool put_metadata(struct sim_run *run)
{
    struct arena *arena = run->context->arena;
    struct json_value *metadata = run->context->result->metadata;
    struct json_value *digest = NULL;
    struct json_value *targets = json_new(arena, JSON_OBJECT);
    if (!seed_digest(run, &digest)) {
        return false;
    }
    for (size_t i = 0; i < run->results.count; i++) {
        json_put(arena, targets, run->results.items[i].label, target_row(arena, &run->results.items[i]));
    }
    json_put_literal(arena, metadata, "tier", json_string(arena, run->tier_value->string));
    json_put_literal(arena, metadata, "required_seeds", json_integer(arena, run->policy.seeds[run->tier]));
    json_put_literal(arena, metadata, "salt_id", json_string(arena, run->salt.ident));
    json_put_literal(arena, metadata, "spec_sha256", run->spec.sha);
    json_put_literal(arena, metadata, "seed_digest", digest);
    json_put_literal(arena, metadata, "targets", targets);
    return true;
}

static bool load_policy(struct sim_run *run, const char *path)
{
    const struct json_value *table = NULL;
    const char *table_path = judge_optional_path(run->context, "applicability");
    return sim_load_policy(run, path, POLICY_FRAMES + 1) &&
           (table_path == NULL || applicability_table_load(run->context, table_path, &table)) && sim_profile_modules(run, table);
}

static bool load_regressions(struct sim_run *run)
{
    static const struct regression_rules rules = {"sim", "[0-9a-f]{16}", "must be an object of target label -> list of seeds",
                                                  " (a label and a list of distinct 16-digit lowercase hex seeds)"};
    return regressions_load(run->context, judge_optional_path(run->context, "regressions"), &rules, &run->regressions);
}

static bool run_gate(struct sim_run *run, const struct sim_paths *paths)
{
    struct judge_context *context = run->context;
    return load_policy(run, paths->policy) && sim_load_spec(run, judge_optional_path(context, "spec"), SPEC_FRAMES) &&
           sim_load_salt(run, judge_optional_path(context, "salt")) &&
           facts_load_directory(context->arena, paths->facts, &run->facts, context->failure) &&
           sim_load_results(run, paths->results) && load_regressions(run) && sim_judge_results(run) && put_metadata(run);
}

static bool without_targets(struct sim_run *run, bool *done)
{
    const char *path = NULL;
    if (!judge_path(run->context, "policy", &path) || !sim_load_policy(run, path, POLICY_FRAMES)) {
        return false;
    }
    *done = !run->policy.required;
    if (*done) {
        judge_finding(run->context, "no-sim-targets", SEVERITY_INFO);
        json_put_literal(run->context->arena, run->context->result->metadata, "targets", json_new(run->context->arena, JSON_OBJECT));
    }
    return true;
}

static bool judge_targets(struct sim_run *run, const struct json_value *plan)
{
    struct judge_context *context = run->context;
    struct sim_paths paths = {NULL, NULL, NULL};
    struct plan_rules rules = {"sim-not-run", "sim-build-failed"};
    return judge_path(context, "policy", &paths.policy) && judge_path(context, "facts", &paths.facts) &&
           judge_path(context, "results", &paths.results) && judge_plan_key(context, plan, "tier", &run->tier_value) &&
           run_gate(run, &paths) && plan_failed_findings(context, plan, &rules);
}

static bool judge_plan(struct sim_run *run, const struct json_value *plan)
{
    const struct json_value *targets = NULL;
    bool done = false;
    if (!judge_plan_key(run->context, plan, "targets", &targets) ||
        (!json_is_truthy(targets) && !without_targets(run, &done))) {
        return false;
    }
    return done || judge_targets(run, plan);
}

bool sim_judge(struct judge_context *context)
{
    bool not_applicable = false;
    const char *path = NULL;
    struct json_value *plan = NULL;
    const struct json_value *query = NULL;
    if (!role_judge_not_applicable(context, TASK_FRAMES, &not_applicable) || not_applicable) {
        json_put_literal(context->arena, context->result->metadata, "targets", json_new(context->arena, JSON_OBJECT));
        return not_applicable;
    }
    if (!judge_path(context, "plan", &path) || !judge_read_json(context, path, &plan) ||
        !judge_plan_key(context, plan, "query", &query)) {
        return false;
    }
    if (!json_is_string(query, "ok")) {
        judge_finding(context, "query-failed", SEVERITY_ERROR);
        return true;
    }
    struct sim_run *run = arena_allocate(context->arena, sizeof *run);
    memset(run, 0, sizeof *run);
    run->context = context;
    return compile_patterns(context->arena, &run->patterns) && judge_plan(run, plan);
}
