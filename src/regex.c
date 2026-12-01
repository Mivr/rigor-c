#include "regex.h"

#include "utf8.h"

#include <stdint.h>
#include <string.h>

enum regex_kind { REGEX_CLASS, REGEX_SEQUENCE, REGEX_CHOICE, REGEX_REPEAT, REGEX_END };

enum { REGEX_CAPACITY = 32, OPEN_BRACE = 0x7B, CLOSE_BRACE = 0x7D };

struct regex_range {
    unsigned long low;
    unsigned long high;
};

struct regex_node {
    enum regex_kind kind;
    bool negated;
    bool lazy;
    struct regex_range *ranges;
    size_t range_count;
    struct regex_node **children;
    size_t child_count;
    size_t child_capacity;
    size_t minimum;
    size_t maximum;
};

struct regex_parser {
    struct arena *arena;
    struct text pattern;
    size_t offset;
    bool broken;
};

struct regex_step {
    const struct regex_node *node;
    size_t count;
    size_t start;
    const struct regex_step *next;
};

struct regex_run {
    struct text input;
    bool whole;
};

static struct regex_node *parse_choice(struct regex_parser *parser);

static struct regex_node *new_node(struct regex_parser *parser, enum regex_kind kind)
{
    struct regex_node *node = arena_allocate(parser->arena, sizeof *node);
    memset(node, 0, sizeof *node);
    node->kind = kind;
    return node;
}

static char peek(const struct regex_parser *parser)
{
    return parser->offset < parser->pattern.length ? parser->pattern.bytes[parser->offset] : '\0';
}

static bool accept(struct regex_parser *parser, char wanted)
{
    if (peek(parser) != wanted || parser->offset >= parser->pattern.length) {
        return false;
    }
    parser->offset++;
    return true;
}

static void add_child(struct regex_parser *parser, struct regex_node *node, struct regex_node *child)
{
    if (node->child_count == node->child_capacity) {
        size_t capacity = node->child_capacity == 0 ? 8 : node->child_capacity * 2;
        struct regex_node **children = arena_allocate(parser->arena, capacity * sizeof *children);
        if (node->child_count > 0) {
            memcpy(children, node->children, node->child_count * sizeof *children);
        }
        node->children = children;
        node->child_capacity = capacity;
    }
    node->children[node->child_count++] = child;
}

static void add_range(struct regex_parser *parser, struct regex_node *node, unsigned long low, unsigned long high)
{
    if (node->range_count == REGEX_CAPACITY || low > high) {
        parser->broken = true;
        return;
    }
    if (node->ranges == NULL) {
        node->ranges = arena_allocate(parser->arena, REGEX_CAPACITY * sizeof *node->ranges);
    }
    node->ranges[node->range_count].low = low;
    node->ranges[node->range_count].high = high;
    node->range_count++;
}

static unsigned long next_code_point(struct regex_parser *parser)
{
    if (parser->offset >= parser->pattern.length) {
        parser->broken = true;
        return 0;
    }
    size_t length = 1;
    unsigned long code_point = utf8_decode(parser->pattern, parser->offset, &length);
    parser->offset += length;
    return code_point;
}

static unsigned long escaped_code_point(struct regex_parser *parser)
{
    unsigned long code_point = next_code_point(parser);
    bool letter = (code_point >= 'a' && code_point <= 'z') || (code_point >= 'A' && code_point <= 'Z');
    bool digit = code_point >= '0' && code_point <= '9';
    if (code_point == 'n') {
        return '\n';
    }
    if (code_point == 't') {
        return '\t';
    }
    parser->broken = parser->broken || letter || digit;
    return code_point;
}

static unsigned long class_member(struct regex_parser *parser)
{
    unsigned long code_point = next_code_point(parser);
    return code_point == '\\' ? escaped_code_point(parser) : code_point;
}

static struct regex_node *parse_class(struct regex_parser *parser)
{
    struct regex_node *node = new_node(parser, REGEX_CLASS);
    node->negated = accept(parser, '^');
    bool first = true;
    while (!parser->broken && (first || peek(parser) != ']')) {
        first = false;
        unsigned long low = class_member(parser);
        bool range = peek(parser) == '-' && parser->offset + 1 < parser->pattern.length &&
                     parser->pattern.bytes[parser->offset + 1] != ']';
        unsigned long high = low;
        if (range) {
            parser->offset++;
            high = class_member(parser);
        }
        add_range(parser, node, low, high);
    }
    parser->broken = parser->broken || !accept(parser, ']');
    return node;
}

static struct regex_node *single(struct regex_parser *parser, unsigned long code_point, bool negated)
{
    struct regex_node *node = new_node(parser, REGEX_CLASS);
    node->negated = negated;
    add_range(parser, node, code_point, code_point);
    return node;
}

static struct regex_node *parse_group(struct regex_parser *parser)
{
    if (accept(parser, '?') && !accept(parser, ':')) {
        parser->broken = true;
    }
    struct regex_node *node = parse_choice(parser);
    parser->broken = parser->broken || !accept(parser, ')');
    return node;
}

static bool is_refused_atom(unsigned long code_point)
{
    return code_point == '*' || code_point == '+' || code_point == '?' || code_point == OPEN_BRACE || code_point == '^';
}

static struct regex_node *parse_atom(struct regex_parser *parser)
{
    unsigned long code_point = next_code_point(parser);
    if (code_point == '(') {
        return parse_group(parser);
    }
    if (code_point == '[') {
        return parse_class(parser);
    }
    if (code_point == '$') {
        return new_node(parser, REGEX_END);
    }
    if (code_point == '.' || code_point == '\\') {
        return code_point == '.' ? single(parser, '\n', true) : single(parser, escaped_code_point(parser), false);
    }
    parser->broken = parser->broken || is_refused_atom(code_point);
    return single(parser, code_point, false);
}

static size_t parse_number(struct regex_parser *parser, size_t absent)
{
    size_t value = 0;
    bool seen = false;
    while (peek(parser) >= '0' && peek(parser) <= '9') {
        value = value * 10 + (size_t)(peek(parser) - '0');
        parser->offset++;
        seen = true;
    }
    return seen ? value : absent;
}

static void parse_bounds(struct regex_parser *parser, struct regex_node *node)
{
    node->minimum = parse_number(parser, SIZE_MAX);
    node->maximum = accept(parser, ',') ? parse_number(parser, SIZE_MAX) : node->minimum;
    parser->broken = parser->broken || node->minimum == SIZE_MAX || node->minimum > node->maximum || !accept(parser, CLOSE_BRACE);
}

static bool repeatable(const struct regex_node *atom, const struct regex_node *repeat)
{
    return atom->kind == REGEX_CLASS || (atom->kind != REGEX_END && repeat->maximum <= 1);
}

static struct regex_node *parse_repeat(struct regex_parser *parser)
{
    struct regex_node *atom = parse_atom(parser);
    char quantifier = peek(parser);
    if (quantifier != '*' && quantifier != '+' && quantifier != '?' && quantifier != OPEN_BRACE) {
        return atom;
    }
    parser->offset++;
    struct regex_node *node = new_node(parser, REGEX_REPEAT);
    add_child(parser, node, atom);
    node->minimum = quantifier == '+' ? 1 : 0;
    node->maximum = quantifier == '?' ? 1 : SIZE_MAX;
    if (quantifier == OPEN_BRACE) {
        parse_bounds(parser, node);
    }
    node->lazy = accept(parser, '?');
    parser->broken = parser->broken || !repeatable(atom, node);
    return node;
}

static struct regex_node *parse_sequence(struct regex_parser *parser)
{
    struct regex_node *node = new_node(parser, REGEX_SEQUENCE);
    while (!parser->broken && parser->offset < parser->pattern.length && peek(parser) != '|' && peek(parser) != ')') {
        add_child(parser, node, parse_repeat(parser));
    }
    return node;
}

static struct regex_node *parse_choice(struct regex_parser *parser)
{
    struct regex_node *node = new_node(parser, REGEX_CHOICE);
    add_child(parser, node, parse_sequence(parser));
    while (!parser->broken && accept(parser, '|')) {
        add_child(parser, node, parse_sequence(parser));
    }
    return node->child_count == 1 ? node->children[0] : node;
}

bool regex_compile(struct arena *arena, const char *pattern, struct regex *regex)
{
    struct regex_parser parser = {arena, text_of(pattern), 0, false};
    regex->root = parse_choice(&parser);
    return !parser.broken && parser.offset == parser.pattern.length;
}

static bool class_has(const struct regex_node *node, unsigned long code_point)
{
    for (size_t i = 0; i < node->range_count; i++) {
        if (code_point >= node->ranges[i].low && code_point <= node->ranges[i].high) {
            return !node->negated;
        }
    }
    return node->negated;
}

static bool class_at(const struct regex_run *run, const struct regex_node *node, size_t position, size_t *length)
{
    if (position >= run->input.length) {
        return false;
    }
    return class_has(node, utf8_decode(run->input, position, length));
}

static bool run_step(const struct regex_run *run, const struct regex_step *step, size_t position);

static bool run_next(const struct regex_run *run, const struct regex_step *step, size_t position)
{
    if (step == NULL) {
        return !run->whole || position == run->input.length;
    }
    return run_step(run, step, position);
}

static bool at_end(const struct regex_run *run, size_t position)
{
    size_t length = run->input.length;
    return position == length || (position + 1 == length && run->input.bytes[position] == '\n');
}

static bool run_sequence(const struct regex_run *run, const struct regex_step *step, size_t position)
{
    if (step->count == step->node->child_count) {
        return run_next(run, step->next, position);
    }
    struct regex_step rest = {step->node, step->count + 1, position, step->next};
    struct regex_step child = {step->node->children[step->count], 0, position, &rest};
    return run_step(run, &child, position);
}

static bool run_choice(const struct regex_run *run, const struct regex_step *step, size_t position)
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

static bool run_repeat(const struct regex_run *run, const struct regex_step *step, size_t position)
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

static bool run_greedy_class(const struct regex_run *run, const struct regex_step *step, size_t position)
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

static bool run_lazy_class(const struct regex_run *run, const struct regex_step *step, size_t position)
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

static bool run_step(const struct regex_run *run, const struct regex_step *step, size_t position)
{
    size_t length = 1;
    switch (step->node->kind) {
    case REGEX_CLASS:
        return class_at(run, step->node, position, &length) && run_next(run, step->next, position + length);
    case REGEX_END:
        return at_end(run, position) && run_next(run, step->next, position);
    case REGEX_SEQUENCE:
        return run_sequence(run, step, position);
    case REGEX_CHOICE:
        return run_choice(run, step, position);
    default:
        break;
    }
    if (step->node->children[0]->kind != REGEX_CLASS) {
        return run_repeat(run, step, position);
    }
    return step->node->lazy ? run_lazy_class(run, step, position) : run_greedy_class(run, step, position);
}

static bool run_from_start(const struct regex *regex, struct text input, bool whole)
{
    struct regex_run run = {input, whole};
    struct regex_step step = {regex->root, 0, 0, NULL};
    return run_step(&run, &step, 0);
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
