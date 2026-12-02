#include "pyvalue.h"

#include "buffer.h"
#include "pycheck.h"

#include <math.h>
#include <string.h>

enum { FIRST_MERGED_COUNT = 64, MERGE_RUN = 32 };

bool pyvalue_is_number(const struct json_value *value)
{
    return value->kind == JSON_INTEGER || value->kind == JSON_FLOAT || value->kind == JSON_TRUE || value->kind == JSON_FALSE;
}

bool pyvalue_is_nan(const struct json_value *value)
{
    return value->kind == JSON_FLOAT && isnan(value->real);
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
    if (pyvalue_is_nan(left) || pyvalue_is_nan(right)) {
        return pyvalue_is_nan(left) && pyvalue_is_nan(right);
    }
    if (pyvalue_is_number(left) && pyvalue_is_number(right)) {
        return pycheck_number_compare(left, right) == 0;
    }
    if (left->kind != right->kind) {
        return false;
    }
    if (left->kind == JSON_STRING) {
        return text_equal(left->string, right->string);
    }
    return left->kind == JSON_NULL || members_equal(left, right);
}

static bool refuse_order(struct pyaccess access, const struct json_value *left, const struct json_value *right)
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

static bool pyvalue_less(struct pyaccess access, const struct json_value *left, const struct json_value *right, bool *less);

static bool lists_less(struct pyaccess access, const struct json_value *left, const struct json_value *right, bool *less)
{
    size_t shared = left->count < right->count ? left->count : right->count;
    for (size_t i = 0; i < shared; i++) {
        if (left->items[i]->kind == JSON_INTEGER && right->items[i]->kind == JSON_INTEGER) {
            int order = json_integer_compare(left->items[i], right->items[i]);
            if (order != 0) {
                *less = order < 0;
                return true;
            }
            continue;
        }
        if (!pyvalue_equal(left->items[i], right->items[i])) {
            return pyvalue_less(access, left->items[i], right->items[i], less);
        }
    }
    *less = left->count < right->count;
    return true;
}

static bool pyvalue_less(struct pyaccess access, const struct json_value *left, const struct json_value *right, bool *less)
{
    if (left->kind == JSON_STRING && right->kind == JSON_STRING) {
        *less = text_compare(left->string, right->string) < 0;
        return true;
    }
    if (pyvalue_is_number(left) && pyvalue_is_number(right)) {
        *less = pycheck_number_compare(left, right) < 0;
        return true;
    }
    if (left->kind == JSON_ARRAY && right->kind == JSON_ARRAY) {
        return lists_less(access, left, right, less);
    }
    return refuse_order(access, left, right);
}

static void reverse(struct json_value **items, size_t count)
{
    for (size_t i = 0; i < count / 2; i++) {
        struct json_value *kept = items[i];
        items[i] = items[count - 1 - i];
        items[count - 1 - i] = kept;
    }
}

static bool count_run(struct pyaccess access, struct json_value **items, size_t count, size_t *run)
{
    bool less = false;
    *run = count;
    if (count < 2 || !pyvalue_less(access, items[1], items[0], &less)) {
        return count < 2;
    }
    bool descending = less;
    for (*run = 2; *run < count; (*run)++) {
        if (!pyvalue_less(access, items[*run], items[*run - 1], &less)) {
            return false;
        }
        if (less != descending) {
            break;
        }
    }
    if (descending) {
        reverse(items, *run);
    }
    return true;
}

static bool insert_sorted(struct pyaccess access, struct json_value **items, size_t start)
{
    struct json_value *pivot = items[start];
    size_t low = 0;
    size_t high = start;
    while (low < high) {
        size_t middle = low + (high - low) / 2;
        bool less = false;
        if (!pyvalue_less(access, pivot, items[middle], &less)) {
            return false;
        }
        low = less ? low : middle + 1;
        high = less ? middle : high;
    }
    memmove(items + low + 1, items + low, (start - low) * sizeof *items);
    items[low] = pivot;
    return true;
}

static bool insert_all(struct pyaccess access, struct json_value **items, size_t count)
{
    size_t run = 0;
    if (!count_run(access, items, count, &run)) {
        return false;
    }
    for (size_t start = run; start < count; start++) {
        if (!insert_sorted(access, items, start)) {
            return false;
        }
    }
    return true;
}

struct merge_halves {
    struct json_value **items;
    struct json_value **scratch;
    size_t middle;
    size_t count;
};

static bool merge(struct pyaccess access, struct merge_halves halves)
{
    memcpy(halves.scratch, halves.items, halves.middle * sizeof *halves.items);
    size_t left = 0;
    size_t right = halves.middle;
    for (size_t place = 0; left < halves.middle && right < halves.count; place++) {
        bool less = false;
        if (!pyvalue_less(access, halves.items[right], halves.scratch[left], &less)) {
            return false;
        }
        halves.items[place] = less ? halves.items[right++] : halves.scratch[left++];
    }
    if (left < halves.middle) {
        memcpy(halves.items + left + right - halves.middle, halves.scratch + left, (halves.middle - left) * sizeof *halves.items);
    }
    return true;
}

static bool merge_sort(struct pyaccess access, struct json_value **items, size_t count)
{
    for (size_t start = 0; start < count; start += MERGE_RUN) {
        if (!insert_all(access, items + start, count - start < MERGE_RUN ? count - start : MERGE_RUN)) {
            return false;
        }
    }
    struct json_value **scratch = arena_allocate(access.arena, count * sizeof *scratch);
    for (size_t width = MERGE_RUN; width < count; width *= 2) {
        for (size_t start = 0; start + width < count; start += 2 * width) {
            size_t rest = count - start;
            if (!merge(access, (struct merge_halves){items + start, scratch, width, rest < 2 * width ? rest : 2 * width})) {
                return false;
            }
        }
    }
    return true;
}

bool pyvalue_sort(struct pyaccess access, struct json_value **items, size_t count)
{
    return count < FIRST_MERGED_COUNT ? insert_all(access, items, count) : merge_sort(access, items, count);
}

bool pyvalue_hashable(struct pyaccess access, const struct json_value *value)
{
    if (value->kind == JSON_ARRAY || value->kind == JSON_OBJECT) {
        return pyaccess_raise_typed(access, "unhashable type: '", value, "'");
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
        return pyaccess_raise_typed(access, "'in <string>' requires string as left operand, not ", value, "");
    }
    if (container->kind == JSON_OBJECT) {
        return pyvalue_hashable(access, value);
    }
    if (container->kind != JSON_ARRAY) {
        return pyaccess_raise_typed(access, "argument of type '", container, "' is not iterable");
    }
    for (size_t i = 0; i < container->count && !*found; i++) {
        *found = pyvalue_equal(container->items[i], value);
    }
    return true;
}
