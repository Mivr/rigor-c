#include "fuzz_judge.h"

#include "applicability_table.h"
#include "buffer.h"
#include "fuzz.h"
#include "judge_optional.h"
#include "plan_failed.h"
#include "product_cell.h"
#include "pyrepr.h"
#include "role_judge.h"

#include <string.h>

enum fuzz_frames { TASK_FRAMES = 1, POLICY_FRAMES = 2 };

struct fuzz_paths {
    const char *policy;
    const char *facts;
    const char *results;
    const char *regressions;
};

static bool compile_patterns(struct arena *arena, struct fuzz_patterns *patterns)
{
    return regex_compile(arena, "[A-Za-z0-9_.-]*//[A-Za-z0-9_./+-]*:[A-Za-z0-9_.+-]+", &patterns->label) &&
           regex_compile(arena, "[0-9a-f]{64}", &patterns->sha) && regex_compile(arena, "pass|fail rc=[0-9]+", &patterns->verdict);
}

static struct json_value *object(struct arena *arena)
{
    return json_new(arena, JSON_OBJECT);
}

static void put_metadata(struct fuzz_run *run)
{
    struct arena *arena = run->context->arena;
    struct json_value *modules = json_new(arena, JSON_ARRAY);
    struct json_value *targets = object(arena);
    for (size_t i = 0; i < run->required.count; i++) {
        json_append(arena, modules, json_string(arena, run->required.items[i].label));
    }
    for (size_t i = 0; i < run->results.count; i++) {
        const struct fuzz_result *result = &run->results.items[i];
        struct json_value *row = object(arena);
        json_put_literal(arena, row, "corpus_files", result->corpus_files);
        json_put_literal(arena, row, "phase", json_string(arena, result->phase));
        json_put_literal(arena, row, "replayed", json_integer(arena, (long long)result->replayed.count));
        json_put_literal(arena, row, "runs_done", result->runs_done);
        json_put(arena, targets, result->label, row);
    }
    json_put_literal(arena, run->context->result->metadata, "required_modules", modules);
    json_put_literal(arena, run->context->result->metadata, "targets", targets);
}

static bool run_gate(struct fuzz_run *run, const struct fuzz_paths *paths)
{
    run->required.count = 0;
    if (!fuzz_load_policy(run, paths->policy, POLICY_FRAMES + 1) ||
        !facts_load_directory(run->context->arena, paths->facts, &run->facts, run->context->failure) ||
        !fuzz_load_results(run, paths->results) || !fuzz_load_regressions(run, paths->regressions) ||
        !fuzz_judge_results(run)) {
        return false;
    }
    put_metadata(run);
    return true;
}

static bool gate_paths(struct judge_context *context, struct fuzz_paths *paths)
{
    paths->regressions = judge_optional_path(context, "regressions");
    return judge_path(context, "policy", &paths->policy) && judge_path(context, "facts", &paths->facts) &&
           judge_path(context, "results", &paths->results);
}

static bool first_policy(struct fuzz_run *run)
{
    const char *table = judge_optional_path(run->context, "applicability");
    const char *policy = NULL;
    if (!judge_path(run->context, "policy", &policy) || !compile_patterns(run->context->arena, &run->patterns)) {
        return false;
    }
    if (table != NULL && !applicability_table_load(run->context, table, &run->table)) {
        return false;
    }
    return fuzz_load_policy(run, policy, POLICY_FRAMES);
}

static bool judge_plan(struct fuzz_run *run, const struct json_value *plan)
{
    struct judge_context *context = run->context;
    const struct json_value *targets = NULL;
    const struct json_value *cell = NULL;
    struct fuzz_paths paths;
    if (!first_policy(run) || !judge_plan_key(context, plan, "targets", &targets)) {
        return false;
    }
    if (!json_is_truthy(targets) && run->required.count == 0) {
        judge_finding(context, "no-fuzz-targets", SEVERITY_INFO);
        json_put_literal(context->arena, context->result->metadata, "targets", object(context->arena));
        return true;
    }
    if (!judge_plan_key(context, plan, "product_cell", &cell) || !gate_paths(context, &paths) ||
        !product_cell_checked(context, cell, &run->cell) || !run_gate(run, &paths)) {
        return false;
    }
    struct plan_rules rules = {"fuzz-not-run", "fuzz-build-failed"};
    return plan_failed_findings(context, plan, &rules);
}

bool fuzz_judge(struct judge_context *context)
{
    bool not_applicable = false;
    const char *path = NULL;
    struct json_value *plan = NULL;
    const struct json_value *query = NULL;
    if (!role_judge_not_applicable(context, TASK_FRAMES, &not_applicable) || not_applicable) {
        json_put_literal(context->arena, context->result->metadata, "targets", object(context->arena));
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
    struct fuzz_run run;
    memset(&run, 0, sizeof run);
    run.context = context;
    return judge_plan(&run, plan);
}
