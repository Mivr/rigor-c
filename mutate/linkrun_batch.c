#include "linkrun_batch.h"

#include "group_arguments.h"
#include "json_files.h"
#include "normalise.h"
#include "native_text.h"
#include "pytext.h"
#include "test_run.h"
#include "tool_error.h"

static const char object_slot[] = "@MUTANT_OBJECTS@";
static const char test_slot[] = "@TEST_OBJECTS@";

struct batch {
    struct work work;
    const struct list *command;
    struct group_arguments group;
    double *limits;
};

static bool check_slot(const struct batch *batch, const char *slot)
{
    size_t count = 0;
    for (size_t i = 0; i < batch->command->count; i++) {
        count += text_is(list_text(batch->command, i), slot) ? 1 : 0;
    }
    if (count == 1) {
        return true;
    }
    struct buffer message;
    buffer_start(&message, batch->work.arena);
    buffer_add_string(&message, "tool.py: the link command must contain ");
    buffer_add_string(&message, slot);
    buffer_add_string(&message, " exactly once");
    return tool_exit(batch->work, &message);
}

static void add_objects(struct arena *arena, struct list *words, const struct object_list *objects)
{
    for (size_t i = 0; i < objects->count; i++) {
        list_add_text(arena, words, text_of(objects->objects[i]));
    }
}

static struct list fill_slots(const struct batch *batch, const struct object_list *test_objects, const struct object_list *objects)
{
    struct list words = {NULL, 0, 0};
    for (size_t i = 0; i < batch->command->count; i++) {
        struct text word = list_text(batch->command, i);
        if (text_is(word, test_slot)) {
            add_objects(batch->work.arena, &words, test_objects);
        } else if (text_is(word, object_slot)) {
            add_objects(batch->work.arena, &words, objects);
        } else {
            list_add_text(batch->work.arena, &words, word);
        }
    }
    return words;
}

static bool find_limit(struct batch *batch, const struct group_test *test, double *limit)
{
    if (*limit > 0) {
        return true;
    }
    *limit = test_run_longest;
    if (batch->group.baseline.count == 0) {
        return true;
    }
    struct list words = fill_slots(batch, &test->objects, &batch->group.baseline);
    struct test_run run = {.command = &words, .limit = test_run_longest};
    struct json_value *record = NULL;
    if (!test_run(batch->work, &run, &record)) {
        return false;
    }
    *limit = test_run_adaptive_limit(run.wall, json_is_truthy(json_get_literal(record, "timed_out")));
    return true;
}

static bool is_failed_check(const struct json_value *result)
{
    const struct json_value *reason = json_get_literal(result, "reason");
    bool passed = json_is_string(json_get_literal(result, "status"), "pass");
    return !passed && reason != NULL && reason->kind == JSON_STRING && normalise_is_check_failure(reason->string);
}

static bool has_failed_check(struct work work, struct text results, bool *found)
{
    while (results.length > 0 && !*found) {
        size_t length = text_find(results, text_of("\n"), 0);
        struct json_value *result = NULL;
        if (length > 0 && !json_parse_line(work, text_slice(results, 0, length), &result)) {
            return false;
        }
        *found = result != NULL && is_failed_check(result);
        results = text_from(results, length < results.length ? length + 1 : length);
    }
    return true;
}

static bool is_kill(struct work work, const struct json_value *record, bool *kills)
{
    struct json_value *status = NULL;
    struct json_value *timed_out = NULL;
    struct json_value *results = NULL;
    *kills = false;
    if (!pyaccess_key(json_access(work), record, "rc", &status)) {
        return false;
    }
    if (status->kind != JSON_INTEGER || status->digits.length > 0 || status->integer != 1) {
        return true;
    }
    if (!pyaccess_key(json_access(work), record, "timed_out", &timed_out) || json_is_truthy(timed_out)) {
        return !work.failure->raised;
    }
    if (!pyaccess_key(json_access(work), record, "results", &results) || !json_is_truthy(results)) {
        return !work.failure->raised;
    }
    return json_text_at(work, record, "results", &results->string) && has_failed_check(work, results->string, kills);
}

static bool find_killer(struct work work, const struct json_member *run, struct json_value **killer)
{
    bool kills = false;
    *killer = json_get_literal(run->value, "killed_by");
    if (*killer == NULL && !is_kill(work, run->value, &kills)) {
        return false;
    }
    *killer = kills ? json_string(work.arena, run->key) : *killer;
    return true;
}

static bool read_prior(struct work work, const char *path, struct json_value **killer)
{
    struct json_value *prior = NULL;
    struct json_value *runs = NULL;
    if (!json_file_read(work, path, &prior) || !pyaccess_key(json_access(work), prior, "runs", &runs)) {
        return false;
    }
    if (runs->kind != JSON_OBJECT) {
        return pyaccess_raise_typed(json_access(work), "'", runs, "' object has no attribute 'items'");
    }
    for (size_t i = 0; i < runs->count && *killer == NULL; i++) {
        if (!find_killer(work, &runs->members[i], killer)) {
            return false;
        }
    }
    return true;
}

static struct json_value *skipped_run(struct arena *arena, struct json_value *killer)
{
    struct json_value *record = json_new(arena, JSON_OBJECT);
    json_put_literal(arena, record, "killed_by", killer);
    return record;
}

static bool run_test(struct batch *batch, const struct group_item *item, size_t number, struct json_value **record)
{
    const struct group_test *tests = batch->group.tests.items;
    if (!find_limit(batch, &tests[number], &batch->limits[number])) {
        return false;
    }
    struct list words = fill_slots(batch, &tests[number].objects, &item->objects);
    struct test_run run = {.command = &words, .limit = batch->limits[number]};
    return test_run(batch->work, &run, record);
}

struct item_runs {
    const struct group_item *item;
    struct json_value *killer;
    struct json_value *runs;
};

static bool judge_test(struct batch *batch, size_t number, struct item_runs *item)
{
    struct arena *arena = batch->work.arena;
    const struct group_test *tests = batch->group.tests.items;
    struct text name = native_text_decode(arena, tests[number].name);
    struct json_value *record = NULL;
    bool kills = false;
    if (item->killer != NULL && item->killer->kind != JSON_NULL) {
        json_put(arena, item->runs, name, skipped_run(arena, item->killer));
        return true;
    }
    if (!run_test(batch, item->item, number, &record) || (batch->group.stops && !is_kill(batch->work, record, &kills))) {
        return false;
    }
    item->killer = kills ? json_string(arena, name) : item->killer;
    json_put(arena, item->runs, name, record);
    return true;
}

static bool run_item(struct batch *batch, const struct group_item *item)
{
    struct arena *arena = batch->work.arena;
    struct item_runs runs = {.item = item, .runs = json_new(arena, JSON_OBJECT)};
    if (item->prior != NULL && batch->group.stops && !read_prior(batch->work, item->prior, &runs.killer)) {
        return false;
    }
    for (size_t i = 0; i < batch->group.tests.count; i++) {
        if (!judge_test(batch, i, &runs)) {
            return false;
        }
    }
    struct json_value *group = json_new(arena, JSON_OBJECT);
    json_put_literal(arena, group, "runs", runs.runs);
    return json_file_write(batch->work, item->out, group);
}

bool linkrun_batch(struct work work, struct arguments arguments, const struct list *command)
{
    struct batch batch = {.work = work, .command = command};
    if (!group_arguments_parse(work, arguments, &batch.group) || !check_slot(&batch, object_slot) || !check_slot(&batch, test_slot)) {
        return false;
    }
    batch.limits = arena_allocate(work.arena, (batch.group.tests.count + 1) * sizeof *batch.limits);
    for (size_t i = 0; i < batch.group.tests.count; i++) {
        batch.limits[i] = 0;
    }
    const struct group_item *items = batch.group.items.items;
    for (size_t i = 0; i < batch.group.items.count; i++) {
        if (!run_item(&batch, &items[i])) {
            return false;
        }
    }
    return true;
}
