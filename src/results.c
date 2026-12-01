#include "results.h"

#include "buffer.h"
#include "directory.h"
#include "file_io.h"
#include "json_read.h"
#include "pycheck.h"
#include "utf8.h"

#include <string.h>

static const char *const test_keys[] = {"id", "status", "asserts", "reason"};
static const char *const statuses[] = {"pass", "fail", "skip"};

bool results_compile_test_id(struct arena *arena, struct regex *pattern)
{
    return regex_compile(arena, "[A-Za-z0-9_.+:-]+/[A-Za-z0-9_.+:-]+", pattern);
}

bool results_test_id(const struct regex *pattern, const struct json_value *value)
{
    return value->kind == JSON_STRING && regex_fullmatch(pattern, value->string);
}

static bool is_count(const struct json_value *value)
{
    return value != NULL && json_is_natural(value);
}

static bool is_reason(const struct json_value *reason)
{
    if (reason == NULL) {
        return true;
    }
    return reason->kind == JSON_STRING && utf8_count_code_points(reason->string, reason->string.length) <= 1024;
}

static bool test_line(const struct regex *pattern, const struct json_value *object, struct test_record *record)
{
    struct name_list optional = {test_keys, 4};
    const struct json_value *test_id = json_get_literal(object, "id");
    const struct json_value *status = json_get_literal(object, "status");
    const struct json_value *reason = json_get_literal(object, "reason");
    struct name_list known = {statuses, 3};
    if (test_id == NULL || status == NULL || json_get_literal(object, "asserts") == NULL || !pycheck_only_keys(object, optional)) {
        return false;
    }
    bool valid = results_test_id(pattern, test_id) && status->kind == JSON_STRING && pycheck_name_in(status->string, known) &&
                 is_count(json_get_literal(object, "asserts"));
    if (!valid || !is_reason(reason)) {
        return false;
    }
    struct test_record parsed = {test_id->string, status->string, reason};
    *record = parsed;
    return true;
}

static bool summary_line(const struct json_value *object)
{
    static const char *const summary_keys[] = {"total", "passed"};
    const struct json_value *inner = json_get_literal(object, "summary");
    struct name_list inner_keys = {summary_keys, 2};
    return object->count == 1 && pycheck_exact_keys(inner, inner_keys) && is_count(json_get_literal(inner, "total")) &&
           is_count(json_get_literal(inner, "passed"));
}

struct line_state {
    const struct regex *pattern;
    bool summary_seen;
    struct test_records *records;
};

static void parse_line(struct arena *arena, struct text line, struct line_state *state)
{
    struct failure ignored;
    failure_clear(&ignored);
    struct json_value *object = NULL;
    struct test_record record;
    if (!json_parse(arena, line, &object, &ignored) || object->kind != JSON_OBJECT) {
        return;
    }
    if (json_get_literal(object, "summary") != NULL) {
        state->summary_seen = state->summary_seen || summary_line(object);
        return;
    }
    if (test_line(state->pattern, object, &record) && !state->summary_seen) {
        state->records->items[state->records->count++] = record;
    }
}

static void parse_file(struct arena *arena, struct text data, struct line_state *state)
{
    size_t start = 0;
    for (size_t i = 0; i <= data.length; i++) {
        if (i < data.length && data.bytes[i] != '\n') {
            continue;
        }
        struct text line = {data.bytes + start, i - start};
        if (i < data.length || line.length > 0) {
            parse_line(arena, line, state);
        }
        start = i + 1;
    }
}

static bool is_results_file(const char *directory, struct text name, struct arena *arena)
{
    bool suffix = name.length >= 6 && memcmp(name.bytes + name.length - 6, ".jsonl", 6) == 0;
    return suffix && file_is_regular(directory_join(arena, directory, name));
}

static bool not_a_directory(struct arena *arena, const char *directory, struct failure *failure)
{
    struct buffer message;
    buffer_start(&message, arena);
    buffer_add_string(&message, "results path is not a directory: ");
    buffer_add_string(&message, directory);
    return failure_raise(failure, "InternalError", buffer_text(&message));
}

static size_t line_capacity(struct text data)
{
    size_t count = 1;
    for (size_t i = 0; i < data.length; i++) {
        count += data.bytes[i] == '\n' ? 1 : 0;
    }
    return count;
}

struct results_reader {
    struct arena *arena;
    struct failure *failure;
    struct regex pattern;
    struct test_records *records;
};

static bool parse_path(struct results_reader *reader, const char *path)
{
    struct text data;
    struct test_records *records = reader->records;
    if (!file_read(reader->arena, path, &data, reader->failure)) {
        return false;
    }
    struct test_record *grown = arena_allocate(reader->arena, (records->count + line_capacity(data)) * sizeof *grown);
    if (records->count > 0) {
        memcpy(grown, records->items, records->count * sizeof *grown);
    }
    records->items = grown;
    struct line_state state = {&reader->pattern, false, records};
    parse_file(reader->arena, data, &state);
    return true;
}

bool results_parse_directory(struct arena *arena, const char *directory, struct test_records *records, struct failure *failure)
{
    struct results_reader reader = {arena, failure, {NULL}, records};
    struct directory_listing listing;
    records->items = NULL;
    records->count = 0;
    if (!directory_exists(directory)) {
        return not_a_directory(arena, directory, failure);
    }
    if (!results_compile_test_id(arena, &reader.pattern) || !directory_list(arena, directory, &listing, failure)) {
        return false;
    }
    for (size_t i = 0; i < listing.count; i++) {
        if (is_results_file(directory, listing.names[i], arena) &&
            !parse_path(&reader, directory_join(arena, directory, listing.names[i]))) {
            return false;
        }
    }
    return true;
}
