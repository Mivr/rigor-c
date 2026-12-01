#include "suppressions.h"

#include "layout_text.h"
#include "pyrepr.h"
#include "repo_path.h"

#include <string.h>

struct added_line {
    const struct json_value *number;
    struct text line;
};

struct added_scan {
    struct suppressions *state;
    const struct git_change *change;
    struct text shown;
    struct text path;
    struct added_line *lines;
    size_t count;
    bool head_loaded;
    struct text *head;
    size_t head_count;
};

static bool refuse_number(struct suppressions *state, const struct json_value *number)
{
    struct buffer message;
    buffer_start(&message, state->context->arena);
    bool unhashable = number->kind == JSON_ARRAY || number->kind == JSON_OBJECT;
    buffer_add_string(&message, unhashable ? "unhashable type: '" : "unsupported operand type(s) for -: '");
    buffer_add_string(&message, json_type_name(number));
    buffer_add_string(&message, unhashable ? "'" : "' and 'int'");
    bool numeric = number->kind == JSON_INTEGER || number->kind == JSON_FLOAT || number->kind == JSON_TRUE ||
                   number->kind == JSON_FALSE;
    if (numeric) {
        return judge_internal_error(state->context, text_of("suppressions: rigor-c reads only small integer line numbers"));
    }
    return failure_raise(state->context->failure, "TypeError", buffer_text(&message));
}

static bool hashable_numbers(struct suppressions *state, const struct git_change *change)
{
    for (size_t i = 0; i < change->added_count; i++) {
        enum json_kind kind = change->added[i].number->kind;
        if (kind == JSON_ARRAY || kind == JSON_OBJECT) {
            return refuse_number(state, change->added[i].number);
        }
    }
    return true;
}

static bool small_integer(const struct json_value *number)
{
    return number->kind == JSON_INTEGER && number->digits.length == 0;
}

static bool same_key(const struct json_value *left, const struct json_value *right)
{
    if (small_integer(left) && small_integer(right)) {
        return left->integer == right->integer;
    }
    if (left->kind == JSON_STRING && right->kind == JSON_STRING) {
        return text_equal(left->string, right->string);
    }
    return left->kind == JSON_NULL && right->kind == JSON_NULL;
}

static void collect_lines(struct added_scan *scan)
{
    struct arena *arena = scan->state->context->arena;
    scan->lines = arena_allocate(arena, (scan->change->added_count + 1) * sizeof *scan->lines);
    scan->count = 0;
    for (size_t i = 0; i < scan->change->added_count; i++) {
        const struct git_added *added = &scan->change->added[i];
        size_t j = 0;
        while (j < scan->count && !same_key(scan->lines[j].number, added->number)) {
            j++;
        }
        scan->lines[j] = (struct added_line){added->number, patterns_latin1(arena, added->line)};
        scan->count += j == scan->count ? 1 : 0;
    }
}

static bool load_head(struct added_scan *scan)
{
    struct suppressions *state = scan->state;
    struct text bytes = {"", 0};
    scan->head_loaded = true;
    if (!json_is_string(scan->change->new_mode, "160000") &&
        !gitfacts_blob(judge_access(state->context), &state->facts, scan->change->new_blob, &bytes)) {
        return false;
    }
    scan->head = arena_allocate(state->context->arena, (bytes.length + 2) * sizeof *scan->head);
    scan->head_count = 0;
    size_t start = 0;
    for (size_t i = 0; i <= bytes.length; i++) {
        if (i == bytes.length || bytes.bytes[i] == '\n') {
            scan->head[scan->head_count++] = (struct text){bytes.bytes + start, i - start};
            start = i + 1;
        }
    }
    return true;
}

static bool line_above(struct added_scan *scan, long long number, struct text *above)
{
    for (size_t i = 0; i < scan->count; i++) {
        if (small_integer(scan->lines[i].number) && scan->lines[i].number->integer == number) {
            *above = scan->lines[i].line;
            return true;
        }
    }
    if (!scan->head_loaded && !load_head(scan)) {
        return false;
    }
    bool inside = number >= 1 && (unsigned long long)number <= scan->head_count;
    *above = inside ? patterns_latin1(scan->state->context->arena, scan->head[number - 1]) : text_of("");
    return true;
}

static bool any_secret(const struct suppressions *state)
{
    for (size_t i = 0; i < state->patterns.count; i++) {
        if (state->hits[i] && patterns_is_secret(i)) {
            return true;
        }
    }
    return false;
}

static bool scan_line(struct added_scan *scan, const struct added_line *added)
{
    struct suppressions *state = scan->state;
    long long number = added->number->integer;
    struct pattern_line line = {scan->path, added->line, text_of("")};
    patterns_matching(state->context->arena, &state->patterns, &line, state->hits);
    if (any_secret(state)) {
        if (!line_above(scan, number - 1, &line.above)) {
            return false;
        }
        patterns_matching(state->context->arena, &state->patterns, &line, state->hits);
    }
    for (size_t i = 0; i < state->patterns.count; i++) {
        struct violation violation = {scan->shown, number, i};
        if (state->hits[i] && !suppressions_violation(state, &violation, "forbidden-pattern")) {
            return false;
        }
    }
    return true;
}

static bool scan_added(struct suppressions *state, const struct git_change *change, struct text shown)
{
    struct added_scan scan = {state, change, shown, layout_escaped(state->context->arena, change->path), NULL, 0, false, NULL, 0};
    if (!hashable_numbers(state, change)) {
        return false;
    }
    collect_lines(&scan);
    for (size_t i = 0; i < scan.count; i++) {
        if (!small_integer(scan.lines[i].number)) {
            return refuse_number(state, scan.lines[i].number);
        }
        if (!scan_line(&scan, &scan.lines[i])) {
            return false;
        }
    }
    return true;
}

static bool raise_patch_error(struct suppressions *state, const struct json_value *error)
{
    struct buffer message;
    buffer_start(&message, state->context->arena);
    pystr_value(&message, error);
    return judge_internal_error(state->context, buffer_text(&message));
}

bool suppressions_change(struct suppressions *state, const struct git_change *change)
{
    if (json_is_string(change->status, "D")) {
        return true;
    }
    struct arena *arena = state->context->arena;
    struct text shown = repo_path_display(arena, change->path);
    if (patterns_is_binary_name(layout_escaped(arena, change->path))) {
        struct json_value *finding = judge_finding(state->context, "binary-artifact", SEVERITY_ERROR);
        json_put_literal(arena, finding, "path", json_string(arena, shown));
    }
    if (change->patch_error->kind != JSON_NULL) {
        return raise_patch_error(state, change->patch_error);
    }
    return scan_added(state, change, shown);
}
