#include "oracle_judge.h"

#include "buffer.h"
#include "json_write.h"
#include "judge_optional.h"
#include "oracle.h"
#include "role_judge.h"

#include <string.h>

enum oracle_frames { TASK_FRAMES = 1, FILE_FRAMES = 2 };
enum { SHOWN_NAMES = 3 };

static bool compile_patterns(struct arena *arena, struct oracle_patterns *patterns)
{
    return regex_compile(arena, "[A-Za-z0-9_.-]*//[A-Za-z0-9_./+-]*:[A-Za-z0-9_.+-]+", &patterns->label) &&
           regex_compile(arena, "[A-Za-z0-9_][A-Za-z0-9_.-]*", &patterns->name) &&
           regex_compile(arena, "[A-Za-z0-9_][A-Za-z0-9_.-]{0,95}", &patterns->trace);
}

static void put_count(struct oracle_run *run, const char *key, size_t count)
{
    json_put_literal(run->context->arena, run->context->result->metadata, key, json_integer(run->context->arena, (long long)count));
}

static struct json_value *pair(struct arena *arena, struct text name, struct text sha)
{
    struct json_value *entry = json_new(arena, JSON_ARRAY);
    json_append(arena, entry, json_string(arena, name));
    json_append(arena, entry, json_string(arena, sha));
    return entry;
}

static bool bundle_digest(struct oracle_run *run, struct text *digest)
{
    struct arena *arena = run->context->arena;
    struct json_value *entries = json_new(arena, JSON_ARRAY);
    struct text bytes;
    json_append(arena, entries, pair(arena, text_of("oracle.toml"), run->bundle_sha));
    for (size_t i = 0; i < run->bundle.count; i++) {
        const struct oracle_trace *trace = &run->bundle.items[i];
        json_append(arena, entries, pair(arena, oracle_join(arena, "files/", trace->ident, ".trace"), trace->sha));
    }
    if (!json_canonical_bytes(arena, entries, &bytes, run->context->failure)) {
        return false;
    }
    *digest = oracle_sha(arena, bytes);
    return true;
}

static bool put_bundle(struct oracle_run *run)
{
    struct arena *arena = run->context->arena;
    struct json_value *metadata = run->context->result->metadata;
    struct text digest;
    if (!bundle_digest(run, &digest)) {
        return false;
    }
    json_put_literal(arena, metadata, "oracle_sha256", json_string(arena, digest));
    json_put_literal(arena, metadata, "normalise_rows", run->table.idents);
    json_put_literal(arena, metadata, "normalise_sha256", run->table.sha);
    json_put_literal(arena, metadata, "excluded_sha256", run->excluded.sha);
    return true;
}

static bool put_metadata(struct oracle_run *run)
{
    size_t steps = 0;
    for (size_t i = 0; i < run->bundle.count; i++) {
        steps += run->bundle.items[i].step_count;
    }
    put_count(run, "traces", run->bundle.count);
    put_count(run, "replayed", run->results.count);
    put_count(run, "excluded", run->excluded.traces.count);
    put_count(run, "steps", steps);
    return !run->has_bundle || put_bundle(run);
}

static struct text_set bundle_idents(struct oracle_run *run)
{
    struct text *idents = arena_allocate(run->context->arena, (run->bundle.count + 1) * sizeof *idents);
    struct text_set set;
    for (size_t i = 0; i < run->bundle.count; i++) {
        idents[i] = run->bundle.items[i].ident;
    }
    text_set_build(run->context->arena, idents, run->bundle.count, &set);
    return set;
}

static bool check_exclusions(struct oracle_run *run)
{
    struct arena *arena = run->context->arena;
    struct text_set held = bundle_idents(run);
    struct text_set unknown = text_set_minus(arena, &run->excluded.traces, &held);
    if (unknown.count == 0) {
        return true;
    }
    struct buffer why;
    buffer_start(&why, arena);
    buffer_add_string(&why, "entries for traces the bundle does not hold: ");
    pycheck_texts(&why, unknown.items, unknown.count < SHOWN_NAMES ? unknown.count : SHOWN_NAMES);
    return oracle_fail(run->context, text_of("excluded"), buffer_text(&why));
}

static void missing_bundle(struct oracle_run *run)
{
    if (run->policy.required) {
        struct json_value *finding = judge_finding(run->context, "oracle-bundle-missing", SEVERITY_ERROR);
        json_put_literal(run->context->arena, finding, "reason", json_literal(run->context->arena, "no bundle"));
    }
}

static void missing_traces(struct oracle_run *run)
{
    for (size_t i = 0; i < run->policy.traces->count; i++) {
        struct json_value *ident = run->policy.traces->items[i];
        if (oracle_find(&run->bundle, ident->string) == NULL) {
            json_put_literal(run->context->arena, judge_finding(run->context, "oracle-bundle-missing", SEVERITY_ERROR), "trace", ident);
        }
    }
}

static bool policy_findings(struct oracle_run *run)
{
    struct arena *arena = run->context->arena;
    if (!run->has_bundle) {
        missing_bundle(run);
        return true;
    }
    missing_traces(run);
    if (!check_exclusions(run)) {
        return false;
    }
    long long count = (long long)run->excluded.traces.count;
    if (count > run->policy.excluded_max) {
        struct json_value *finding = judge_finding(run->context, "oracle-excluded-grew", SEVERITY_ERROR);
        json_put_literal(arena, finding, "excluded", json_integer(arena, count));
        json_put_literal(arena, finding, "max", json_integer(arena, run->policy.excluded_max));
    }
    return true;
}

static bool compare_traces(struct oracle_run *run)
{
    for (size_t i = 0; i < run->bundle.count; i++) {
        const struct oracle_trace *rust = &run->bundle.items[i];
        const struct oracle_trace *replay = oracle_find(&run->results, rust->ident);
        if (replay != NULL && !oracle_compare(run, rust, replay)) {
            return false;
        }
    }
    return true;
}

static bool judge_results(struct oracle_run *run)
{
    struct arena *arena = run->context->arena;
    if (!policy_findings(run)) {
        return false;
    }
    size_t due = run->bundle.count - run->excluded.traces.count * (run->has_bundle ? 1 : 0);
    if (run->has_bundle && run->results.count < due) {
        struct json_value *finding = judge_finding(run->context, "oracle-count-short", SEVERITY_ERROR);
        json_put_literal(arena, finding, "expected", json_integer(arena, (long long)due));
        json_put_literal(arena, finding, "replayed", json_integer(arena, (long long)run->results.count));
    }
    return compare_traces(run);
}

static bool judge_replay(struct oracle_run *run)
{
    struct judge_context *context = run->context;
    const char *path = NULL;
    struct json_value *plan = NULL;
    const struct json_value *replay = NULL;
    if (!judge_path(context, "plan", &path) || !judge_read_json(context, path, &plan) || !judge_plan_key(context, plan, "replay", &replay)) {
        return false;
    }
    if (json_is_string(replay, "failed")) {
        struct json_value *finding = judge_finding(context, "oracle-replay-failed", SEVERITY_ERROR);
        json_put_literal(context->arena, finding, "replayer", json_string(context->arena, run->policy.replayer));
        return policy_findings(run) && put_metadata(run);
    }
    if (run->has_bundle && (!judge_path(context, "results", &path) || !oracle_load_results(run, path))) {
        return false;
    }
    return judge_results(run) && put_metadata(run);
}

static bool load_inputs(struct oracle_run *run)
{
    struct judge_context *context = run->context;
    return compile_patterns(context->arena, &run->patterns) &&
           oracle_load_policy(run, judge_optional_path(context, "policy"), FILE_FRAMES) &&
           oracle_load_bundle(run, judge_optional_path(context, "bundle"), FILE_FRAMES) &&
           oracle_load_table(run, judge_optional_path(context, "normalise"), FILE_FRAMES) &&
           oracle_load_excluded(run, judge_optional_path(context, "excluded"), FILE_FRAMES);
}

bool oracle_judge(struct judge_context *context)
{
    bool not_applicable = false;
    struct oracle_run *run = arena_allocate(context->arena, sizeof *run);
    memset(run, 0, sizeof *run);
    run->context = context;
    if (!role_judge_not_applicable(context, TASK_FRAMES, &not_applicable)) {
        return false;
    }
    if (not_applicable) {
        put_count(run, "traces", 0);
        return true;
    }
    if (!load_inputs(run)) {
        return false;
    }
    if (!run->has_bundle && !run->policy.required) {
        judge_finding(context, "no-oracle", SEVERITY_INFO);
        put_count(run, "traces", 0);
        return true;
    }
    return judge_replay(run);
}
