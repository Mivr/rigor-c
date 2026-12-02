#include "policy_tables.h"

#include "buffer.h"
#include "file_io.h"
#include "pyrepr.h"
#include "regex.h"
#include "toml_read.h"

#include <stdlib.h>

static bool refuse_missing(struct judge_context *context, const char *path)
{
    struct buffer message;
    buffer_start(&message, context->arena);
    buffer_add_string(&message, "missing ");
    buffer_add_string(&message, path);
    return judge_internal_error(context, buffer_text(&message));
}

static bool refuse_toml(struct judge_context *context, const char *path, const struct failure *inner)
{
    if (!failure_is_value_error(inner)) {
        return failure_raise(context->failure, inner->kind, inner->message);
    }
    struct buffer message;
    buffer_start(&message, context->arena);
    buffer_add_string(&message, path);
    buffer_add_string(&message, " is not valid TOML: ");
    buffer_add_text(&message, inner->message);
    return judge_internal_error(context, buffer_text(&message));
}

bool policy_document_read(struct judge_context *context, struct policy_source source, struct json_value **document)
{
    struct failure inner;
    failure_clear(&inner);
    struct toml_input input = {{"", 0}, source.extra_frames};
    if (!file_is_regular(source.path)) {
        return refuse_missing(context, source.path);
    }
    if (!file_read(context->arena, source.path, &input.bytes, context->failure)) {
        return false;
    }
    return toml_parse_deeper(context->arena, input, document, &inner) || refuse_toml(context, source.path, &inner);
}

static int compare_members(const void *left, const void *right)
{
    return text_compare(((const struct json_member *)left)->key, ((const struct json_member *)right)->key);
}

bool policy_tables_read(struct judge_context *context, const struct json_value *document, struct policy_tables *tables)
{
    const struct json_value *object = json_get_literal(document, "module");
    bool tabular = object == NULL || object->kind == JSON_OBJECT;
    for (size_t i = 0; tabular && object != NULL && i < object->count; i++) {
        tabular = object->members[i].value->kind == JSON_OBJECT;
    }
    if (!tabular) {
        return judge_internal_error(context, text_of("policy: [module] must be a table of tables"));
    }
    tables->object = object;
    tables->count = object == NULL ? 0 : object->count;
    tables->sorted = arena_allocate(context->arena, (tables->count + 1) * sizeof *tables->sorted);
    for (size_t i = 0; i < tables->count; i++) {
        tables->sorted[i] = object->members[i];
    }
    qsort(tables->sorted, tables->count, sizeof *tables->sorted, compare_members);
    return true;
}

bool policy_tables_check_labels(struct judge_context *context, const struct policy_tables *tables)
{
    struct regex label;
    regex_compile(context->arena, "[A-Za-z0-9_.-]*//[A-Za-z0-9_./+-]*:[A-Za-z0-9_.+-]+", &label);
    for (size_t i = 0; i < tables->count; i++) {
        struct text key = tables->object->members[i].key;
        if (!regex_fullmatch(&label, key)) {
            struct buffer message;
            buffer_start(&message, context->arena);
            buffer_add_string(&message, "policy: bad module label ");
            pyrepr_text(&message, key);
            return judge_internal_error(context, buffer_text(&message));
        }
    }
    return true;
}

const struct json_value *policy_tables_find(const struct policy_tables *tables, struct text label)
{
    struct json_member key = {label, NULL};
    const struct json_member *found = tables->count == 0 ? NULL : bsearch(&key, tables->sorted, tables->count, sizeof key, compare_members);
    return found == NULL ? NULL : found->value;
}

void policy_tables_obsolete(struct judge_context *context, const struct policy_tables *tables)
{
    for (size_t i = 0; i < tables->count; i++) {
        const struct json_value *level = json_get_literal(tables->sorted[i].value, "level");
        if (level == NULL) {
            continue;
        }
        struct json_value *finding = judge_finding(context, "level-key-obsolete", SEVERITY_ERROR);
        struct buffer value;
        buffer_start(&value, context->arena);
        pyrepr_value(&value, level);
        json_put_literal(context->arena, finding, "module", json_string(context->arena, tables->sorted[i].key));
        json_put_literal(context->arena, finding, "value", json_string(context->arena, buffer_text(&value)));
    }
}
