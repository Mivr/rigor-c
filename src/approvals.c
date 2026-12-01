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

static int compare_keys(const struct approval *approval, struct text kind, struct text scope)
{
    int order = text_compare(approval->fields[0]->string, kind);
    return order != 0 ? order : text_compare(approval->fields[1]->string, scope);
}

static int compare_approvals(const void *left, const void *right)
{
    const struct approval *first = *(const struct approval *const *)left;
    const struct approval *second = *(const struct approval *const *)right;
    int order = compare_keys(first, second->fields[0]->string, second->fields[1]->string);
    return order != 0 ? order : first < second ? -1 : first > second;
}

static void index_approvals(struct arena *arena, struct approval_set *set)
{
    set->sorted = arena_allocate(arena, (set->count + 1) * sizeof *set->sorted);
    set->sorted_count = 0;
    for (size_t i = 0; i < set->count; i++) {
        const struct approval *approval = &set->valid[i];
        if (approval->fields[0]->kind == JSON_STRING && approval->fields[1]->kind == JSON_STRING) {
            set->sorted[set->sorted_count++] = approval;
        }
    }
    if (set->sorted_count > 0) {
        qsort(set->sorted, set->sorted_count, sizeof *set->sorted, compare_approvals);
    }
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
    index_approvals(context->arena, set);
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
    size_t low = 0;
    size_t high = set->sorted_count;
    while (low < high) {
        size_t middle = low + (high - low) / 2;
        if (compare_keys(set->sorted[middle], text_of(kind), scope) < 0) {
            low = middle + 1;
        } else {
            high = middle;
        }
    }
    bool found = low < set->sorted_count && compare_keys(set->sorted[low], text_of(kind), scope) == 0;
    return found ? set->sorted[low] : NULL;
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

struct stem_slot {
    struct json_value *stem;
    size_t index;
};

static int stem_rank(const struct json_value *stem)
{
    return stem->kind == JSON_STRING ? 0 : is_number(stem) ? 1 : 2;
}

static int compare_slot_values(const struct stem_slot *first, const struct stem_slot *second)
{
    int rank = stem_rank(first->stem);
    if (rank != stem_rank(second->stem)) {
        return rank < stem_rank(second->stem) ? -1 : 1;
    }
    if (rank == 0) {
        return text_compare(first->stem->string, second->stem->string);
    }
    double difference = rank == 1 ? number_of(first->stem) - number_of(second->stem) : 0.0;
    return difference < 0 ? -1 : difference > 0 ? 1 : 0;
}

static int compare_slots(const void *left, const void *right)
{
    const struct stem_slot *first = left;
    const struct stem_slot *second = right;
    int order = compare_slot_values(first, second);
    return order != 0 ? order : first->index < second->index ? -1 : first->index > second->index;
}

static int compare_slot_order(const void *left, const void *right)
{
    const struct stem_slot *first = left;
    const struct stem_slot *second = right;
    return first->index < second->index ? -1 : first->index > second->index;
}

static struct approval_stems unique_stems(struct arena *arena, const struct approval_stems *used)
{
    struct stem_slot *slots = arena_allocate(arena, (used->count + 1) * sizeof *slots);
    for (size_t i = 0; i < used->count; i++) {
        slots[i] = (struct stem_slot){used->items[i], i};
    }
    qsort(slots, used->count, sizeof *slots, compare_slots);
    size_t kept = 0;
    for (size_t i = 0; i < used->count; i++) {
        if (kept == 0 || !same_stem(slots[kept - 1].stem, slots[i].stem)) {
            slots[kept++] = slots[i];
        }
    }
    qsort(slots, kept, sizeof *slots, compare_slot_order);
    struct approval_stems unique = {arena_allocate(arena, (kept + 1) * sizeof *unique.items), kept, kept};
    for (size_t i = 0; i < kept; i++) {
        unique.items[i] = slots[i].stem;
    }
    return unique;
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
    if (used->count == used->capacity) {
        size_t capacity = used->capacity == 0 ? 16 : used->capacity * 2;
        struct json_value **grown = arena_allocate(context->arena, capacity * sizeof *grown);
        if (used->count > 0) {
            memcpy(grown, used->items, used->count * sizeof *grown);
        }
        used->items = grown;
        used->capacity = capacity;
    }
    used->items[used->count++] = stem;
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

bool approvals_sorted_stems(struct judge_context *context, const struct approval_stems *all, struct json_value **list)
{
    struct approval_stems unique = unique_stems(context->arena, all);
    const struct approval_stems *used = &unique;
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
