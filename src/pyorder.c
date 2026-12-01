#include "pyorder.h"

#include "buffer.h"
#include "pycheck.h"
#include "pyvalue.h"

static bool is_number(const struct json_value *value)
{
    return value->kind == JSON_INTEGER || value->kind == JSON_FLOAT || value->kind == JSON_TRUE || value->kind == JSON_FALSE;
}

static double number_of(const struct json_value *value)
{
    if (value->kind == JSON_INTEGER) {
        return value->digits.length > 0 ? (value->digits.bytes[0] == '-' ? -1e308 : 1e308) : (double)value->integer;
    }
    return value->kind == JSON_FLOAT ? value->real : value->kind == JSON_TRUE ? 1.0 : 0.0;
}

static bool refuse(struct pyaccess access, const struct json_value *left, const struct json_value *right)
{
    struct buffer message;
    buffer_start(&message, access.arena);
    buffer_add_string(&message, "'<' not supported between instances of '");
    buffer_add_string(&message, json_type_name(left));
    buffer_add_string(&message, "' and '");
    buffer_add_string(&message, json_type_name(right));
    buffer_add_byte(&message, '\'');
    return pyaccess_raise(access, "TypeError", buffer_text(&message));
}

static bool lists_less(struct pyaccess access, const struct json_value *left, const struct json_value *right, bool *less)
{
    size_t shorter = left->count < right->count ? left->count : right->count;
    for (size_t i = 0; i < shorter; i++) {
        if (!pyvalue_equal(left->items[i], right->items[i])) {
            return pyorder_less(access, left->items[i], right->items[i], less);
        }
    }
    *less = left->count < right->count;
    return true;
}

bool pyorder_less(struct pyaccess access, const struct json_value *left, const struct json_value *right, bool *less)
{
    if (left->kind == JSON_INTEGER && right->kind == JSON_INTEGER) {
        *less = json_integer_compare(left, right) < 0;
        return true;
    }
    if (is_number(left) && is_number(right)) {
        *less = number_of(left) < number_of(right);
        return true;
    }
    if (left->kind == JSON_STRING && right->kind == JSON_STRING) {
        *less = text_compare(left->string, right->string) < 0;
        return true;
    }
    if (left->kind == JSON_ARRAY && right->kind == JSON_ARRAY) {
        return lists_less(access, left, right, less);
    }
    return refuse(access, left, right);
}

static bool count_run(struct pyaccess access, const struct json_value **items, size_t count, size_t *run)
{
    bool less = false;
    *run = count < 2 ? count : 2;
    if (count < 2 || !pyorder_less(access, items[1], items[0], &less)) {
        return count < 2;
    }
    bool descending = less;
    for (; *run < count; (*run)++) {
        if (!pyorder_less(access, items[*run], items[*run - 1], &less)) {
            return false;
        }
        if (less != descending) {
            break;
        }
    }
    for (size_t i = 0; descending && i < *run / 2; i++) {
        const struct json_value *swap = items[i];
        items[i] = items[*run - 1 - i];
        items[*run - 1 - i] = swap;
    }
    return true;
}

static bool insert(struct pyaccess access, const struct json_value **items, size_t start)
{
    const struct json_value *pivot = items[start];
    size_t low = 0;
    size_t high = start;
    while (low < high) {
        size_t middle = low + ((high - low) >> 1);
        bool less = false;
        if (!pyorder_less(access, pivot, items[middle], &less)) {
            return false;
        }
        high = less ? middle : high;
        low = less ? low : middle + 1;
    }
    for (size_t i = start; i > low; i--) {
        items[i] = items[i - 1];
    }
    items[low] = pivot;
    return true;
}

bool pyorder_sort(struct pyaccess access, const struct json_value **items, size_t count)
{
    size_t run = 0;
    if (!count_run(access, items, count, &run)) {
        return false;
    }
    for (size_t start = run; start < count; start++) {
        if (!insert(access, items, start)) {
            return false;
        }
    }
    return true;
}
