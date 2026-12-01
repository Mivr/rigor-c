#include "modes_calls.h"

#include "buffer.h"
#include "file_io.h"
#include "pycheck.h"
#include "pyrepr.h"

static const char *const calls_keys[] = {"schema", "label", "units"};
static const char *const unit_keys[] = {"name", "calls"};
static const char *const call_keys[] = {"name", "file", "line"};

static bool label_mismatch(const struct facts_reader *reader, const struct json_value *found, struct text label)
{
    struct buffer why;
    buffer_start(&why, reader->arena);
    buffer_add_string(&why, "calls file is for ");
    pyrepr_value(&why, found);
    buffer_add_string(&why, ", its facts are for ");
    pyrepr_text(&why, label);
    return facts_fail_text(reader, buffer_text(&why));
}

static bool header(const struct facts_reader *reader, const struct json_value *document, struct text label)
{
    struct name_list keys = {calls_keys, 3};
    if (!pycheck_exact_keys(document, keys)) {
        return facts_fail(reader, "calls file must be an object with exactly schema, label, units");
    }
    const struct json_value *schema = json_get_literal(document, "schema");
    if (schema->kind != JSON_INTEGER || !json_number_equals(schema, 1)) {
        return facts_fail(reader, "unsupported schema");
    }
    const struct json_value *found = json_get_literal(document, "label");
    if (found->kind != JSON_STRING || !text_equal(found->string, label)) {
        return label_mismatch(reader, found, label);
    }
    if (json_get_literal(document, "units")->kind != JSON_ARRAY) {
        return facts_fail(reader, "units must be a list");
    }
    return true;
}

static bool is_call(const struct json_value *call)
{
    struct name_list keys = {call_keys, 3};
    if (!pycheck_exact_keys(call, keys)) {
        return false;
    }
    return json_get_literal(call, "name")->kind == JSON_STRING && json_get_literal(call, "file")->kind == JSON_STRING &&
           json_is_natural(json_get_literal(call, "line"));
}

static bool is_unit(const struct json_value *unit, const struct modes_calls *calls)
{
    struct name_list keys = {unit_keys, 2};
    if (!pycheck_exact_keys(unit, keys)) {
        return false;
    }
    const struct json_value *name = json_get_literal(unit, "name");
    return name->kind == JSON_STRING && json_get_literal(unit, "calls")->kind == JSON_ARRAY &&
           modes_calls_find(calls, name->string) == NULL;
}

static bool read_unit(const struct facts_reader *reader, const struct json_value *unit, struct modes_calls *calls)
{
    if (!is_unit(unit, calls)) {
        return facts_fail(reader, "malformed unit");
    }
    const struct json_value *list = json_get_literal(unit, "calls");
    struct mode_unit *parsed = &calls->units[calls->count++];
    parsed->name = json_get_literal(unit, "name")->string;
    parsed->items.items = arena_allocate(reader->arena, (list->count + 1) * sizeof *parsed->items.items);
    parsed->items.count = 0;
    for (size_t i = 0; i < list->count; i++) {
        const struct json_value *call = list->items[i];
        if (!is_call(call)) {
            return facts_fail(reader, "malformed call");
        }
        struct mode_item item = {"call", json_get_literal(call, "name")->string, json_get_literal(call, "file")->string,
                                 json_get_literal(call, "line")};
        parsed->items.items[parsed->items.count++] = item;
    }
    return true;
}

bool modes_calls_load(const struct facts_reader *reader, struct text label, struct modes_calls *calls)
{
    struct text bytes;
    struct json_value *document = NULL;
    if (!file_read(reader->arena, reader->path, &bytes, reader->failure) || !facts_parse_json(reader, bytes, &document) ||
        !header(reader, document, label)) {
        return false;
    }
    const struct json_value *units = json_get_literal(document, "units");
    calls->units = arena_allocate(reader->arena, (units->count + 1) * sizeof *calls->units);
    calls->used = arena_allocate(reader->arena, (units->count + 1) * sizeof *calls->used);
    calls->count = 0;
    for (size_t i = 0; i < units->count; i++) {
        calls->used[i] = false;
        if (!read_unit(reader, units->items[i], calls)) {
            return false;
        }
    }
    return true;
}

struct mode_unit *modes_calls_find(const struct modes_calls *calls, struct text name)
{
    for (size_t i = 0; i < calls->count; i++) {
        if (text_equal(calls->units[i].name, name)) {
            return &calls->units[i];
        }
    }
    return NULL;
}
