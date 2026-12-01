#include "approvals.h"

#include "buffer.h"
#include "pycheck.h"
#include "pyrepr.h"

#include <stdlib.h>
#include <string.h>

static const char *const resolved_keys[] = {"error", "problems", "valid"};
static const char *const approval_keys[] = {"kind", "scope", "reason", "repo_sha", "stem"};
static const char malformed_prefix[] = "approvals.resolved.json: malformed approval: ";

static bool raise_message(struct judge_context *context, const char *before, const struct json_value *value)
{
    struct buffer message;
    buffer_start(&message, context->arena);
    buffer_add_string(&message, before);
    pystr_value(&message, value);
    return judge_internal_error(context, buffer_text(&message));
}

static bool malformed(struct judge_context *context)
{
    struct buffer message;
    buffer_start(&message, context->arena);
    buffer_add_string(&message, malformed_prefix);
    buffer_add_text(&message, context->failure->message);
    failure_clear(context->failure);
    return judge_internal_error(context, buffer_text(&message));
}

static bool read_approval(struct judge_context *context, const struct json_value *item, struct approval *approval)
{
    for (size_t i = 0; i < 5; i++) {
        struct json_value *value = NULL;
        if (!pyaccess_key(judge_access(context), item, approval_keys[i], &value)) {
            return malformed(context);
        }
        approval->fields[i] = value;
    }
    return true;
}

static bool read_valid(struct judge_context *context, const struct json_value *document, struct approval_set *set)
{
    const struct json_value *items = NULL;
    if (!pyaccess_items(judge_access(context), json_get_literal(document, "valid"), &items)) {
        return malformed(context);
    }
    set->valid = arena_allocate(context->arena, (items->count + 1) * sizeof *set->valid);
    set->count = items->count;
    for (size_t i = 0; i < items->count; i++) {
        if (!read_approval(context, items->items[i], &set->valid[i])) {
            return false;
        }
    }
    return true;
}

bool approvals_load_resolved(struct judge_context *context, const char *path, struct approval_set *set)
{
    struct json_value *document = NULL;
    struct name_list keys = {resolved_keys, 3};
    if (!judge_read_json(context, path, &document)) {
        return false;
    }
    if (!pycheck_exact_keys(document, keys)) {
        return judge_internal_error(context, text_of("approvals.resolved.json: not a resolved approvals document"));
    }
    const struct json_value *error = json_get_literal(document, "error");
    if (error->kind != JSON_NULL) {
        return raise_message(context, "", error);
    }
    return read_valid(context, document, set) &&
           pyaccess_items(judge_access(context), json_get_literal(document, "problems"), &set->problems);
}

const struct approval *approvals_covering(const struct approval_set *set, const char *kind, struct text scope)
{
    for (size_t i = 0; i < set->count; i++) {
        const struct approval *approval = &set->valid[i];
        if (json_is_string(approval->fields[0], kind) && approval->fields[1]->kind == JSON_STRING &&
            text_equal(approval->fields[1]->string, scope)) {
            return approval;
        }
    }
    return NULL;
}

static bool is_number(const struct json_value *value)
{
    return value->kind == JSON_INTEGER || value->kind == JSON_FLOAT || value->kind == JSON_TRUE || value->kind == JSON_FALSE;
}

static double number_of(const struct json_value *value)
{
    if (value->kind == JSON_FLOAT) {
        return value->real;
    }
    if (value->kind == JSON_INTEGER) {
        return value->digits.length > 0 ? 1e300 : (double)value->integer;
    }
    return value->kind == JSON_TRUE ? 1.0 : 0.0;
}

static bool same_stem(const struct json_value *left, const struct json_value *right)
{
    if (left->kind == JSON_STRING || right->kind == JSON_STRING) {
        return left->kind == right->kind && text_equal(left->string, right->string);
    }
    if (is_number(left) && is_number(right)) {
        return number_of(left) == number_of(right);
    }
    return left->kind == JSON_NULL && right->kind == JSON_NULL;
}

static bool has_stem(const struct approval_stems *used, const struct json_value *stem)
{
    for (size_t i = 0; i < used->count; i++) {
        if (same_stem(used->items[i], stem)) {
            return true;
        }
    }
    return false;
}

bool approvals_use(struct judge_context *context, struct approval_stems *used, const struct approval *approval)
{
    struct json_value *stem = approval->fields[4];
    if (stem->kind == JSON_ARRAY || stem->kind == JSON_OBJECT) {
        struct buffer message;
        buffer_start(&message, context->arena);
        buffer_add_string(&message, "unhashable type: '");
        buffer_add_string(&message, json_type_name(stem));
        buffer_add_byte(&message, '\'');
        return failure_raise(context->failure, "TypeError", buffer_text(&message));
    }
    if (has_stem(used, stem)) {
        return true;
    }
    struct json_value **grown = arena_allocate(context->arena, (used->count + 1) * sizeof *grown);
    if (used->count > 0) {
        memcpy(grown, used->items, used->count * sizeof *grown);
    }
    grown[used->count++] = stem;
    used->items = grown;
    return true;
}

static int compare_stems(const void *left, const void *right)
{
    const struct json_value *first = *(const struct json_value *const *)left;
    const struct json_value *second = *(const struct json_value *const *)right;
    if (first->kind == JSON_STRING) {
        return text_compare(first->string, second->string);
    }
    double difference = number_of(first) - number_of(second);
    return difference < 0 ? -1 : difference > 0 ? 1 : 0;
}

static bool comparable(const struct approval_stems *used)
{
    bool strings = true;
    bool numbers = true;
    for (size_t i = 0; i < used->count; i++) {
        strings = strings && used->items[i]->kind == JSON_STRING;
        numbers = numbers && is_number(used->items[i]);
    }
    return used->count < 2 || strings || numbers;
}

static bool refuse_order(struct judge_context *context, const struct approval_stems *used)
{
    struct buffer message;
    buffer_start(&message, context->arena);
    buffer_add_string(&message, "'<' not supported between instances of '");
    buffer_add_string(&message, json_type_name(used->items[1]));
    buffer_add_string(&message, "' and '");
    buffer_add_string(&message, json_type_name(used->items[0]));
    buffer_add_byte(&message, '\'');
    return failure_raise(context->failure, "TypeError", buffer_text(&message));
}

bool approvals_sorted_stems(struct judge_context *context, const struct approval_stems *used, struct json_value **list)
{
    if (!comparable(used)) {
        return refuse_order(context, used);
    }
    struct json_value **sorted = arena_allocate(context->arena, (used->count + 1) * sizeof *sorted);
    if (used->count > 0) {
        memcpy(sorted, used->items, used->count * sizeof *sorted);
    }
    qsort(sorted, used->count, sizeof *sorted, compare_stems);
    *list = json_new(context->arena, JSON_ARRAY);
    for (size_t i = 0; i < used->count; i++) {
        json_append(context->arena, *list, sorted[i]);
    }
    return true;
}
