#include "regex_node.h"

#include "unicode_normal.h"
#include "utf8.h"

#include <stdint.h>
#include <string.h>

struct regex_step {
    const struct regex_node *node;
    size_t count;
    size_t start;
    const struct regex_step *next;
};

struct regex_run {
    struct text input;
    bool whole;
    size_t *starts;
    size_t *ends;
    size_t end;
};

bool regex_is_word(unsigned long code_point)
{
    return code_point == '_' || unicode_is_alnum(code_point);
}

static bool in_categories(unsigned categories, unsigned long code_point)
{
    bool word = (categories & REGEX_WORD) != 0 && regex_is_word(code_point);
    bool space = (categories & REGEX_SPACE) != 0 && unicode_is_space(code_point);
    return word || space || ((categories & REGEX_DIGIT) != 0 && unicode_is_decimal(code_point));
}

bool regex_class_has(const struct regex_node *node, unsigned long code_point)
{
    if (in_categories(node->categories, code_point)) {
        return !node->negated;
    }
    for (size_t i = 0; i < node->range_count; i++) {
        if (code_point >= node->ranges[i].low && code_point <= node->ranges[i].high) {
            return !node->negated;
        }
    }
    return node->negated;
}

static bool class_at(struct regex_run *run, const struct regex_node *node, size_t position, size_t *length)
{
    if (position >= run->input.length) {
        return false;
    }
    return regex_class_has(node, utf8_decode(run->input, position, length));
}

static bool run_step(struct regex_run *run, const struct regex_step *step, size_t position);

static bool run_next(struct regex_run *run, const struct regex_step *step, size_t position)
{
    if (step == NULL) {
        run->end = position;
        return !run->whole || position == run->input.length;
    }
    return run_step(run, step, position);
}

static bool at_end(struct regex_run *run, size_t position)
{
    size_t length = run->input.length;
    return position == length || (position + 1 == length && run->input.bytes[position] == '\n');
}

static bool run_sequence(struct regex_run *run, const struct regex_step *step, size_t position)
{
    if (step->count == step->node->child_count) {
        return run_next(run, step->next, position);
    }
    struct regex_step rest = {step->node, step->count + 1, position, step->next};
    struct regex_step child = {step->node->children[step->count], 0, position, &rest};
    return run_step(run, &child, position);
}

static bool run_choice(struct regex_run *run, const struct regex_step *step, size_t position)
{
    for (size_t i = 0; i < step->node->child_count; i++) {
        struct regex_step child = {step->node->children[i], 0, position, step->next};
        if (run_step(run, &child, position)) {
            return true;
        }
    }
    return false;
}

static bool can_repeat(const struct regex_step *step, size_t position, bool *enough)
{
    bool empty = step->count > 0 && position == step->start;
    *enough = step->count >= step->node->minimum || empty;
    return step->count < step->node->maximum && !empty;
}

static bool run_repeat(struct regex_run *run, const struct regex_step *step, size_t position)
{
    const struct regex_node *node = step->node;
    bool enough = false;
    bool more = can_repeat(step, position, &enough);
    struct regex_step again = {node, step->count + 1, position, step->next};
    struct regex_step child = {node->children[0], 0, position, &again};
    if (node->lazy) {
        return (enough && run_next(run, step->next, position)) || (more && run_step(run, &child, position));
    }
    return (more && run_step(run, &child, position)) || (enough && run_next(run, step->next, position));
}

static size_t step_back(struct text input, size_t position, size_t floor)
{
    position--;
    while (position > floor && ((unsigned char)input.bytes[position] & 0xC0) == 0x80) {
        position--;
    }
    return position;
}

static bool run_greedy_class(struct regex_run *run, const struct regex_step *step, size_t position)
{
    const struct regex_node *node = step->node;
    size_t end = position;
    size_t count = 0;
    size_t length = 1;
    while (count < node->maximum && class_at(run, node->children[0], end, &length)) {
        end += length;
        count++;
    }
    for (;;) {
        if (count >= node->minimum && run_next(run, step->next, end)) {
            return true;
        }
        if (count <= node->minimum) {
            return false;
        }
        end = step_back(run->input, end, position);
        count--;
    }
}

static bool run_lazy_class(struct regex_run *run, const struct regex_step *step, size_t position)
{
    const struct regex_node *node = step->node;
    size_t count = 0;
    size_t length = 1;
    for (;;) {
        if (count >= node->minimum && run_next(run, step->next, position)) {
            return true;
        }
        if (count >= node->maximum || !class_at(run, node->children[0], position, &length)) {
            return false;
        }
        position += length;
        count++;
    }
}

static bool run_repetition(struct regex_run *run, const struct regex_step *step, size_t position)
{
    if (step->node->children[0]->kind != REGEX_CLASS) {
        return run_repeat(run, step, position);
    }
    return step->node->lazy ? run_lazy_class(run, step, position) : run_greedy_class(run, step, position);
}

static bool word_before(const struct regex_run *run, size_t position)
{
    if (position == 0) {
        return false;
    }
    size_t length = 1;
    size_t back = step_back(run->input, position, 0);
    return regex_is_word(utf8_decode(run->input, back, &length));
}

static bool word_at(const struct regex_run *run, size_t position)
{
    size_t length = 1;
    return position < run->input.length && regex_is_word(utf8_decode(run->input, position, &length));
}

static bool run_assertion(struct regex_run *run, const struct regex_step *step, size_t position)
{
    const struct regex_node *node = step->node;
    bool holds = node->kind == REGEX_END ? at_end(run, position) : position == 0;
    if (node->kind == REGEX_BOUNDARY) {
        holds = (word_before(run, position) != word_at(run, position)) != node->negated;
    } else if (node->kind == REGEX_BEHIND) {
        size_t length = 1;
        size_t back = position == 0 ? 0 : step_back(run->input, position, 0);
        holds = position == 0 || !regex_class_has(node->children[0], utf8_decode(run->input, back, &length));
    }
    return holds && run_next(run, step->next, position);
}

static bool close_group(struct regex_run *run, const struct regex_step *step, size_t position)
{
    size_t group = step->node->group;
    size_t old_start = run->starts[group];
    size_t old_end = run->ends[group];
    run->starts[group] = step->start;
    run->ends[group] = position;
    if (run_next(run, step->next, position)) {
        return true;
    }
    run->starts[group] = old_start;
    run->ends[group] = old_end;
    return false;
}

static bool run_group(struct regex_run *run, const struct regex_step *step, size_t position)
{
    if (step->count == 1) {
        return close_group(run, step, position);
    }
    struct regex_step close = {step->node, 1, position, step->next};
    struct regex_step child = {step->node->children[0], 0, position, &close};
    return run_step(run, &child, position);
}

static bool run_step(struct regex_run *run, const struct regex_step *step, size_t position)
{
    size_t length = 1;
    switch (step->node->kind) {
    case REGEX_CLASS:
        return class_at(run, step->node, position, &length) && run_next(run, step->next, position + length);
    case REGEX_SEQUENCE:
        return run_sequence(run, step, position);
    case REGEX_CHOICE:
        return run_choice(run, step, position);
    case REGEX_GROUP:
        return run_group(run, step, position);
    case REGEX_REPEAT:
        return run_repetition(run, step, position);
    default:
        return run_assertion(run, step, position);
    }
}

static bool run_from(struct regex_run *run, const struct regex *regex, size_t position)
{
    for (size_t i = 0; i < regex->group_count; i++) {
        run->starts[i] = SIZE_MAX;
        run->ends[i] = SIZE_MAX;
    }
    struct regex_step step = {regex->root, 0, position, NULL};
    return run_step(run, &step, position);
}

static bool run_from_start(const struct regex *regex, struct text input, bool whole)
{
    size_t starts[16];
    size_t ends[16];
    struct regex_run run = {input, whole, starts, ends, 0};
    return regex->group_count <= 16 && run_from(&run, regex, 0);
}

bool regex_fullmatch(const struct regex *regex, struct text input)
{
    return run_from_start(regex, input, true);
}

bool regex_match(const struct regex *regex, struct text input)
{
    return run_from_start(regex, input, false);
}

bool regex_matches(struct arena *arena, const char *pattern, struct text input)
{
    struct regex regex;
    return regex_compile(arena, pattern, &regex) && regex_fullmatch(&regex, input);
}

bool regex_search(struct arena *arena, const struct regex *regex, struct text input, struct regex_found *found)
{
    size_t slots = regex->group_count + 1;
    bool given = found->starts != NULL && slots <= 16;
    size_t *starts = given ? found->starts : arena_allocate(arena, slots * sizeof(size_t));
    size_t *ends = given ? found->ends : arena_allocate(arena, slots * sizeof(size_t));
    struct regex_run run = {input, false, starts, ends, 0};
    size_t position = found->end;
    for (;;) {
        if (run_from(&run, regex, position)) {
            *found = (struct regex_found){input, position, run.end, run.starts, run.ends};
            return true;
        }
        if (position >= input.length) {
            return false;
        }
        size_t length = 1;
        utf8_decode(input, position, &length);
        position += length;
    }
}

bool regex_group(const struct regex *regex, const struct regex_found *found, const char *name, struct text *value)
{
    for (size_t i = 0; i < regex->group_count; i++) {
        const char *group_name = regex->group_names[i];
        if (group_name != NULL && strcmp(group_name, name) == 0 && found->starts[i] != SIZE_MAX) {
            *value = (struct text){found->input.bytes + found->starts[i], found->ends[i] - found->starts[i]};
            return true;
        }
    }
    return false;
}
