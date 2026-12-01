#include "pyvalue.h"

#include "buffer.h"
#include "pycheck.h"

static bool is_number(const struct json_value *value)
{
    return value->kind == JSON_INTEGER || value->kind == JSON_FLOAT || value->kind == JSON_TRUE || value->kind == JSON_FALSE;
}

static double number_value(const struct json_value *value)
{
    if (value->kind == JSON_FLOAT) {
        return value->real;
    }
    return value->kind == JSON_INTEGER ? (double)value->integer : value->kind == JSON_TRUE ? 1.0 : 0.0;
}

static bool numbers_equal(const struct json_value *left, const struct json_value *right)
{
    if (left->kind == JSON_INTEGER && right->kind == JSON_INTEGER) {
        return json_integer_compare(left, right) == 0;
    }
    bool big = (left->kind == JSON_INTEGER && left->digits.length > 0) || (right->kind == JSON_INTEGER && right->digits.length > 0);
    return !big && number_value(left) == number_value(right);
}

static bool members_equal(const struct json_value *left, const struct json_value *right)
{
    if (left->count != right->count) {
        return false;
    }
    for (size_t i = 0; i < left->count; i++) {
        const struct json_value *other = left->kind == JSON_ARRAY ? right->items[i] : json_get(right, left->members[i].key);
        const struct json_value *mine = left->kind == JSON_ARRAY ? left->items[i] : left->members[i].value;
        if (other == NULL || !pyvalue_equal(mine, other)) {
            return false;
        }
    }
    return true;
}

bool pyvalue_equal(const struct json_value *left, const struct json_value *right)
{
    if (is_number(left) && is_number(right)) {
        return numbers_equal(left, right);
    }
    if (left->kind != right->kind) {
        return false;
    }
    if (left->kind == JSON_STRING) {
        return text_equal(left->string, right->string);
    }
    return left->kind == JSON_NULL || members_equal(left, right);
}

static bool raise_typed(struct pyaccess access, const char *before, const struct json_value *value, const char *after)
{
    struct buffer message;
    buffer_start(&message, access.arena);
    buffer_add_string(&message, before);
    buffer_add_string(&message, json_type_name(value));
    buffer_add_string(&message, after);
    return pyaccess_raise(access, "TypeError", buffer_text(&message));
}

bool pyvalue_hashable(struct pyaccess access, const struct json_value *value)
{
    if (value->kind == JSON_ARRAY || value->kind == JSON_OBJECT) {
        return raise_typed(access, "unhashable type: '", value, "'");
    }
    return true;
}

bool pyvalue_hashable_items(struct pyaccess access, const struct json_value *iterable, const struct json_value **items)
{
    if (!pyaccess_items(access, iterable, items)) {
        return false;
    }
    for (size_t i = 0; i < (*items)->count; i++) {
        if (!pyvalue_hashable(access, (*items)->items[i])) {
            return false;
        }
    }
    return true;
}

bool pyvalue_contains(struct pyaccess access, const struct json_value *container, const struct json_value *value, bool *found)
{
    *found = false;
    if (value->kind == JSON_STRING) {
        return pycheck_contains_text(access, container, value->string, found);
    }
    if (container->kind == JSON_STRING) {
        return raise_typed(access, "'in <string>' requires string as left operand, not ", value, "");
    }
    if (container->kind == JSON_OBJECT) {
        return pyvalue_hashable(access, value);
    }
    if (container->kind != JSON_ARRAY) {
        return raise_typed(access, "argument of type '", container, "' is not iterable");
    }
    for (size_t i = 0; i < container->count && !*found; i++) {
        *found = pyvalue_equal(container->items[i], value);
    }
    return true;
}
