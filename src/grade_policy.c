#include "grade_policy.h"

#include "buffer.h"
#include "file_io.h"

#include <string.h>

static bool caught(const struct toml_wrap *wrap, const struct failure *inner)
{
    if (!wrap->decode_errors_only) {
        return failure_is_value_error(inner);
    }
    return strcmp(inner->kind, "TOMLDecodeError") == 0 || strcmp(inner->kind, "UnicodeDecodeError") == 0;
}

struct text grade_policy_prefix(struct arena *arena, const char *where)
{
    struct buffer message;
    buffer_start(&message, arena);
    buffer_add_string(&message, where);
    buffer_add_string(&message, " is not valid TOML: ");
    return buffer_text(&message);
}

bool grade_policy_toml(struct judge_context *context, const struct toml_wrap *wrap, struct toml_input input,
                       struct json_value **document)
{
    struct failure inner;
    failure_clear(&inner);
    if (toml_parse_deeper(context->arena, input, document, &inner)) {
        return true;
    }
    if (!caught(wrap, &inner)) {
        return failure_raise(context->failure, inner.kind, inner.message);
    }
    struct buffer message;
    buffer_start(&message, context->arena);
    buffer_add_text(&message, wrap->prefix);
    buffer_add_text(&message, inner.message);
    return judge_internal_error(context, buffer_text(&message));
}

bool grade_policy_load(struct judge_context *context, const char *path, size_t extra_frames, struct json_value **document)
{
    struct toml_input input = {{"", 0}, extra_frames};
    struct toml_wrap wrap = {grade_policy_prefix(context->arena, path), false};
    if (!file_is_regular(path)) {
        struct buffer message;
        buffer_start(&message, context->arena);
        buffer_add_string(&message, "missing ");
        buffer_add_string(&message, path);
        return judge_internal_error(context, buffer_text(&message));
    }
    return file_read(context->arena, path, &input.bytes, context->failure) && grade_policy_toml(context, &wrap, input, document);
}
