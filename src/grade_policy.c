#include "grade_policy.h"

#include "buffer.h"
#include "file_io.h"
#include "toml_read.h"

static bool path_problem(struct judge_context *context, const char *before, const char *path, struct text after)
{
    struct buffer message;
    buffer_start(&message, context->arena);
    buffer_add_string(&message, before);
    buffer_add_string(&message, path);
    buffer_add_text(&message, after);
    return judge_internal_error(context, buffer_text(&message));
}

bool grade_policy_load(struct judge_context *context, struct grade_policy_source source, struct json_value **document)
{
    struct toml_input input = {{"", 0}, source.extra_frames};
    struct failure inner;
    failure_clear(&inner);
    if (!file_is_regular(source.path)) {
        return path_problem(context, "missing ", source.path, text_of(""));
    }
    if (!file_read(context->arena, source.path, &input.bytes, context->failure)) {
        return false;
    }
    if (toml_parse_deeper(context->arena, input, document, &inner)) {
        return true;
    }
    if (!failure_is_value_error(&inner)) {
        return failure_raise(context->failure, inner.kind, inner.message);
    }
    struct buffer why;
    buffer_start(&why, context->arena);
    buffer_add_string(&why, " is not valid TOML: ");
    buffer_add_text(&why, inner.message);
    return path_problem(context, "", source.path, buffer_text(&why));
}

bool grade_policy_module_tables(struct judge_context *context, const struct json_value *document, const struct json_value **tables)
{
    const struct json_value *modules = json_get_literal(document, "module");
    bool tabular = modules == NULL || modules->kind == JSON_OBJECT;
    for (size_t i = 0; tabular && modules != NULL && i < modules->count; i++) {
        tabular = modules->members[i].value->kind == JSON_OBJECT;
    }
    if (!tabular) {
        return judge_internal_error(context, text_of("policy: [module] must be a table of tables"));
    }
    *tables = modules != NULL ? modules : json_new(context->arena, JSON_OBJECT);
    return true;
}

bool grade_policy_labels(struct judge_context *context, const struct json_value *document, struct text_set *labels)
{
    const struct json_value *tables = NULL;
    if (!grade_policy_module_tables(context, document, &tables)) {
        return false;
    }
    struct text *names = arena_allocate(context->arena, (tables->count + 1) * sizeof *names);
    for (size_t i = 0; i < tables->count; i++) {
        names[i] = tables->members[i].key;
    }
    text_set_build(context->arena, names, tables->count, labels);
    return true;
}
