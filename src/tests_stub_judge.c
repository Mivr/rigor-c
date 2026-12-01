#include "tests_stub_judge.h"

#include "buffer.h"
#include "contract_task.h"
#include "file_io.h"
#include "json_read.h"
#include "pyrepr.h"
#include "results.h"
#include "text_set.h"

#include <string.h>

static const char *const modes[] = {"release", "san"};
static const char *const fail_kinds[] = {"check", "crash", "timeout", "no-checks", "other"};
static const char crash_pattern[] = "(killed by signal [0-9]+|exited with status [0-9]+ (before|after) reporting|"
                                    "exited without reporting|invalid report from the test process|"
                                    "sanitizer report in a test that looked passing)";
static const char *const kind_patterns[] = {"[0-9]+ of [0-9]+ checks failed(;|$)", "timeout after [0-9]+ s(;|$)",
                                            "no checks executed(;|$)", crash_pattern};
static const size_t pattern_kinds[] = {0, 2, 3, 1};

struct stub_inputs {
    const char *paths[5];
    struct test_records results[2];
    struct text_set expected;
    struct text_set previous;
    struct regex patterns[4];
    struct regex test_id;
};

static bool fail_path(struct judge_context *context, const char *before, const char *path, const char *after)
{
    struct buffer message;
    buffer_start(&message, context->arena);
    buffer_add_string(&message, before);
    buffer_add_string(&message, path);
    buffer_add_string(&message, after);
    return judge_internal_error(context, buffer_text(&message));
}

static bool read_ids(struct judge_context *context, const char *path, struct json_value **document)
{
    struct text bytes;
    struct failure inner;
    failure_clear(&inner);
    if (!file_read(context->arena, path, &bytes, context->failure)) {
        return false;
    }
    if (json_parse(context->arena, bytes, document, &inner)) {
        return true;
    }
    if (strcmp(inner.kind, "RecursionError") == 0) {
        return failure_raise(context->failure, inner.kind, inner.message);
    }
    struct buffer message;
    buffer_start(&message, context->arena);
    buffer_add_string(&message, path);
    buffer_add_string(&message, " is not valid JSON: ");
    buffer_add_text(&message, inner.message);
    return judge_internal_error(context, buffer_text(&message));
}

static bool bad_id(struct judge_context *context, const char *path, const struct json_value *value)
{
    struct buffer message;
    buffer_start(&message, context->arena);
    buffer_add_string(&message, path);
    buffer_add_string(&message, ": bad test id ");
    pyrepr_value(&message, value);
    return judge_internal_error(context, buffer_text(&message));
}

static bool id_list(struct judge_context *context, const struct stub_inputs *inputs, const char *path, struct text_set *ids)
{
    struct json_value *document = NULL;
    if (!read_ids(context, path, &document)) {
        return false;
    }
    const struct json_value *list = json_get_literal(document, "ids");
    if (document->kind != JSON_OBJECT || document->count != 1 || list == NULL) {
        return fail_path(context, "", path, " must be an object with exactly the key 'ids'");
    }
    if (list->kind != JSON_ARRAY) {
        return fail_path(context, "", path, ": 'ids' must be a list");
    }
    struct text *items = arena_allocate(context->arena, (list->count + 1) * sizeof *items);
    for (size_t i = 0; i < list->count; i++) {
        if (!results_test_id(&inputs->test_id, list->items[i])) {
            return bad_id(context, path, list->items[i]);
        }
        items[i] = list->items[i]->string;
    }
    return text_set_build(context->arena, items, list->count, ids) || fail_path(context, "", path, ": duplicate test ids");
}

static size_t fail_kind(const struct stub_inputs *inputs, const struct json_value *reason)
{
    if (reason == NULL || reason->kind != JSON_STRING) {
        return 4;
    }
    for (size_t i = 0; i < 4; i++) {
        if (regex_match(&inputs->patterns[i], reason->string)) {
            return pattern_kinds[i];
        }
    }
    return 4;
}

struct stub_id {
    struct text test_id;
    size_t mode;
};

static struct json_value *id_finding(struct judge_context *context, const char *rule, enum severity severity,
                                     const struct stub_id *where)
{
    struct json_value *finding = judge_finding(context, rule, severity);
    json_put_literal(context->arena, finding, "id", json_string(context->arena, where->test_id));
    json_put_literal(context->arena, finding, "mode", json_literal(context->arena, modes[where->mode]));
    return finding;
}

static void judge_failures(struct judge_context *context, const struct stub_inputs *inputs, const struct stub_id *where,
                           long long *counts)
{
    const struct test_records *records = &inputs->results[where->mode];
    bool timed_out = false;
    for (size_t i = 0; i < records->count; i++) {
        if (!text_equal(records->items[i].test_id, where->test_id)) {
            continue;
        }
        size_t kind = fail_kind(inputs, records->items[i].reason);
        counts[kind]++;
        timed_out = timed_out || kind == 2;
    }
    if (timed_out) {
        id_finding(context, "stub-timeout", SEVERITY_INFO, where);
    }
}

static void judge_id(struct judge_context *context, const struct stub_inputs *inputs, const struct stub_id *where, long long *counts)
{
    const struct test_records *records = &inputs->results[where->mode];
    bool present = false;
    for (size_t i = 0; i < records->count; i++) {
        const struct test_record *record = &records->items[i];
        if (!text_equal(record->test_id, where->test_id)) {
            continue;
        }
        present = true;
        if (!text_is(record->status, "fail")) {
            struct json_value *finding = id_finding(context, "test-passes-on-stub", SEVERITY_ERROR, where);
            json_put_literal(context->arena, finding, "status", json_string(context->arena, record->status));
            return;
        }
    }
    if (!present) {
        id_finding(context, "missing-test", SEVERITY_ERROR, where);
        return;
    }
    judge_failures(context, inputs, where, counts);
}

static struct json_value *mode_counts(struct arena *arena, const long long *counts)
{
    struct json_value *object = json_new(arena, JSON_OBJECT);
    for (size_t i = 0; i < 5; i++) {
        json_put_literal(arena, object, fail_kinds[i], json_integer(arena, counts[i]));
    }
    return object;
}

static void add_texts(struct arena *arena, struct json_value *list, const struct text_set *texts)
{
    for (size_t i = 0; i < texts->count; i++) {
        json_append(arena, list, json_string(arena, texts->items[i]));
    }
}

static struct json_value *judge_mode(struct judge_context *context, const struct stub_inputs *inputs,
                                     const struct text_set *new_ids, size_t mode)
{
    long long *counts = arena_allocate(context->arena, 5 * sizeof *counts);
    memset(counts, 0, 5 * sizeof *counts);
    for (size_t i = 0; i < new_ids->count; i++) {
        struct stub_id where = {new_ids->items[i], mode};
        judge_id(context, inputs, &where, counts);
    }
    return mode_counts(context->arena, counts);
}

static void judge_stubs(struct judge_context *context, const struct stub_inputs *inputs, struct text role)
{
    struct arena *arena = context->arena;
    struct text_set new_ids = text_set_minus(arena, &inputs->expected, &inputs->previous);
    struct json_value *kinds = json_new(arena, JSON_OBJECT);
    struct json_value *ids = json_new(arena, JSON_ARRAY);
    if (new_ids.count == 0) {
        judge_finding(context, "no-new-tests", SEVERITY_ERROR);
    }
    for (size_t mode = 0; mode < 2; mode++) {
        json_put_literal(arena, kinds, modes[mode], judge_mode(context, inputs, &new_ids, mode));
    }
    add_texts(arena, ids, &new_ids);
    struct json_value *metadata = context->result->metadata;
    json_put_literal(arena, metadata, "new_ids", ids);
    json_put_literal(arena, metadata, "new_count", json_integer(arena, (long long)new_ids.count));
    json_put_literal(arena, metadata, "fail_kinds", kinds);
    json_put_literal(arena, metadata, "role", json_string(arena, role));
}

static bool compile_patterns(struct arena *arena, struct stub_inputs *inputs)
{
    for (size_t i = 0; i < 4; i++) {
        if (!regex_compile(arena, kind_patterns[i], &inputs->patterns[i])) {
            return false;
        }
    }
    return results_compile_test_id(arena, &inputs->test_id);
}

static bool load_results(struct judge_context *context, struct stub_inputs *inputs)
{
    if (!judge_path(context, "previous", &inputs->paths[1])) {
        return false;
    }
    if (!file_is_regular(inputs->paths[1])) {
        return judge_internal_error(context, text_of("role test-author needs expected-tests.previous.json next to product.toml"));
    }
    for (size_t mode = 0; mode < 2; mode++) {
        if (!judge_path(context, modes[mode], &inputs->paths[2 + mode]) ||
            !results_parse_directory(context->arena, inputs->paths[2 + mode], &inputs->results[mode], context->failure)) {
            return false;
        }
    }
    if (!judge_path(context, "expected", &inputs->paths[4])) {
        return false;
    }
    if (!file_is_regular(inputs->paths[4])) {
        return fail_path(context, "missing ", inputs->paths[4], "");
    }
    return id_list(context, inputs, inputs->paths[4], &inputs->expected) &&
           id_list(context, inputs, inputs->paths[1], &inputs->previous);
}

static bool both_modes(const struct judge_context *context)
{
    for (size_t mode = 0; mode < 2; mode++) {
        const struct json_value *value = json_get_literal(context->manifest->inputs, modes[mode]);
        if (value == NULL || value->kind != JSON_STRING) {
            return false;
        }
    }
    return true;
}

static bool not_applicable(struct judge_context *context, struct text role)
{
    struct json_value *finding = judge_finding(context, "not-applicable", SEVERITY_INFO);
    json_put_literal(context->arena, finding, "role", json_string(context->arena, role));
    json_put_literal(context->arena, context->result->metadata, "role", json_string(context->arena, role));
    return true;
}

bool tests_stub_judge(struct judge_context *context)
{
    struct stub_inputs *inputs = arena_allocate(context->arena, sizeof *inputs);
    struct json_value *table = NULL;
    struct contract_task task;
    if (!judge_path(context, "task", &inputs->paths[0]) || !judge_read_toml(context, inputs->paths[0], &table) ||
        !contract_task_load(context->arena, table, &task, context->failure)) {
        return false;
    }
    if (!text_is(task.role, "test-author")) {
        return not_applicable(context, task.role);
    }
    context->not_run = !both_modes(context);
    if (context->not_run) {
        return true;
    }
    if (!compile_patterns(context->arena, inputs) || !load_results(context, inputs)) {
        return false;
    }
    judge_stubs(context, inputs, task.role);
    return true;
}
