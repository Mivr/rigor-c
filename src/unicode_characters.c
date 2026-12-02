#include "unicode_normal.h"
#include "unicode_table.h"

static const unsigned int identifier_start_flag = 1;
static const unsigned int identifier_continue_flag = 2;
static const unsigned int alnum_flag = 4;
static const unsigned int decimal_flag = 8;
static const unsigned int space_flag = 16;

static size_t add_folding(unsigned long *items, size_t written, unsigned long code_point)
{
    struct unicode_mapping mapping = unicode_folding(code_point);
    if (mapping.count == 0) {
        items[written] = code_point;
        return written + 1;
    }
    for (size_t i = 0; i < mapping.count; i++) {
        items[written + i] = mapping.items == NULL ? mapping.single : mapping.items[i];
    }
    return written + mapping.count;
}

struct code_points unicode_casefold(struct arena *arena, struct code_points input)
{
    size_t count = 0;
    for (size_t i = 0; i < input.count; i++) {
        struct unicode_mapping mapping = unicode_folding(input.items[i]);
        count += mapping.count == 0 ? 1 : mapping.count;
    }
    struct code_points result = {arena_allocate(arena, (count + 1) * sizeof *result.items), 0};
    for (size_t i = 0; i < input.count; i++) {
        result.count = add_folding(result.items, result.count, input.items[i]);
    }
    return result;
}

bool unicode_is_xid_start(unsigned long code_point)
{
    return (unicode_identifier_flags(code_point) & identifier_start_flag) != 0;
}

bool unicode_is_xid_continue(unsigned long code_point)
{
    return (unicode_identifier_flags(code_point) & identifier_continue_flag) != 0;
}

bool unicode_is_alnum(unsigned long code_point)
{
    return (unicode_identifier_flags(code_point) & alnum_flag) != 0;
}

bool unicode_is_decimal(unsigned long code_point)
{
    return (unicode_identifier_flags(code_point) & decimal_flag) != 0;
}

bool unicode_is_space(unsigned long code_point)
{
    return (unicode_identifier_flags(code_point) & space_flag) != 0;
}
