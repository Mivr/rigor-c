#include "sim_hashes.h"

#include "buffer.h"
#include "json_read_number.h"
#include "pylines.h"
#include "pyrepr.h"
#include "text_set.h"
#include "unicode_normal.h"
#include "utf8.h"

#include <stdlib.h>
#include <string.h>

enum { FIRST_CAPACITY = 64, MAX_QUOTED = 200 };

static bool refuse_line(struct arena *arena, struct text line, struct failure *failure)
{
    struct buffer message;
    buffer_start(&message, arena);
    buffer_add_string(&message, "bad hashes line: ");
    pyrepr_text(&message, line);
    return failure_raise(failure, "ValueError", buffer_text(&message));
}

static bool split_line(struct text line, struct sim_hash_row *row)
{
    struct text *parts[] = {&row->index, &row->seed, &row->trace, &row->state};
    size_t part = 0;
    size_t start = 0;
    for (size_t i = 0; i <= line.length; i++) {
        if (i < line.length && line.bytes[i] != ' ') {
            continue;
        }
        if (part == sizeof parts / sizeof parts[0]) {
            return false;
        }
        *parts[part++] = (struct text){line.bytes + start, i - start};
        start = i + 1;
    }
    return part == sizeof parts / sizeof parts[0];
}

static bool is_ascii_number(struct text word)
{
    for (size_t i = 0; i < word.length; i++) {
        if (word.bytes[i] < '0' || word.bytes[i] > '9') {
            return false;
        }
    }
    return word.length > 0;
}

static bool is_digits(struct text word)
{
    size_t offset = 0;
    size_t length = 0;
    while (offset < word.length && unicode_is_digit(utf8_decode(word, offset, &length))) {
        offset += length;
    }
    return word.length > 0 && offset == word.length;
}

static struct text leading_decimals(struct arena *arena, struct text word)
{
    struct buffer digits;
    buffer_start(&digits, arena);
    size_t length = 0;
    for (size_t offset = 0; offset < word.length; offset += length) {
        int digit = unicode_decimal_digit(utf8_decode(word, offset, &length));
        if (digit < 0) {
            break;
        }
        buffer_add_byte(&digits, (char)('0' + digit));
    }
    return buffer_text(&digits);
}

static struct text first_code_points(struct text value, size_t most)
{
    size_t offset = 0;
    size_t length = 0;
    for (size_t count = 0; count < most && offset < value.length; count++) {
        utf8_decode(value, offset, &length);
        offset += length;
    }
    return (struct text){value.bytes, offset};
}

static bool refuse_literal(struct arena *arena, struct text word, struct failure *failure)
{
    struct buffer quoted;
    buffer_start(&quoted, arena);
    pyrepr_text(&quoted, word);
    struct buffer message;
    buffer_start(&message, arena);
    buffer_add_string(&message, "invalid literal for int() with base 10: ");
    buffer_add_text(&message, first_code_points(buffer_text(&quoted), MAX_QUOTED));
    return failure_raise(failure, "ValueError", buffer_text(&message));
}

static bool read_index(struct arena *arena, struct text *index, struct failure *failure)
{
    struct text word = *index;
    *index = is_ascii_number(word) ? word : leading_decimals(arena, word);
    if (index->length < utf8_count_code_points(word, word.length)) {
        return refuse_literal(arena, word, failure);
    }
    if (!json_integer_digits_fit(arena, *index, failure)) {
        return false;
    }
    while (index->length > 1 && index->bytes[0] == '0') {
        index->bytes++;
        index->length--;
    }
    return true;
}

static int compare_indices(struct text left, struct text right)
{
    if (left.length != right.length) {
        return left.length < right.length ? -1 : 1;
    }
    return left.length == 0 ? 0 : memcmp(left.bytes, right.bytes, left.length);
}

static int compare_rows(const void *left, const void *right)
{
    const struct sim_hash_row *first = left;
    const struct sim_hash_row *second = right;
    int order = compare_indices(first->index, second->index);
    return order != 0 ? order : (first->order > second->order) - (first->order < second->order);
}

static void add_row(struct arena *arena, struct sim_hashes *hashes, struct sim_hash_row row)
{
    if (hashes->count == hashes->capacity) {
        size_t capacity = hashes->capacity == 0 ? FIRST_CAPACITY : hashes->capacity * 2;
        struct sim_hash_row *rows = arena_allocate(arena, capacity * sizeof *rows);
        if (hashes->count > 0) {
            memcpy(rows, hashes->rows, hashes->count * sizeof *rows);
        }
        hashes->rows = rows;
        hashes->capacity = capacity;
    }
    row.order = hashes->count;
    hashes->rows[hashes->count++] = row;
}

static bool read_row(struct arena *arena, struct text line, struct sim_hash_row *row, struct failure *failure)
{
    if (!split_line(line, row) || !(is_ascii_number(row->index) || is_digits(row->index))) {
        return refuse_line(arena, line, failure);
    }
    return read_index(arena, &row->index, failure);
}

static size_t first_repeated_row(struct arena *arena, const struct sim_hashes *hashes, size_t start)
{
    size_t count = hashes->count - start;
    struct text *indices = arena_allocate(arena, (count + 1) * sizeof *indices);
    for (size_t i = 0; i < count; i++) {
        indices[i] = hashes->rows[start + i].index;
    }
    return start + text_first_repeat(arena, indices, count);
}

bool sim_hashes_parse(struct arena *arena, struct text input, struct sim_hashes *hashes, struct failure *failure)
{
    size_t start = hashes->count;
    struct text rest = input;
    struct text line;
    struct text *lines = arena_allocate(arena, (pylines_count(input) + 1) * sizeof *lines);
    size_t read = 0;
    struct failure problem;
    failure_clear(&problem);
    while (!problem.raised && pylines_next(&rest, &line)) {
        struct sim_hash_row row;
        if (read_row(arena, line, &row, &problem)) {
            add_row(arena, hashes, row);
            lines[read++] = line;
        }
    }
    size_t repeated = first_repeated_row(arena, hashes, start);
    if (repeated < hashes->count) {
        return refuse_line(arena, lines[repeated - start], failure);
    }
    return !problem.raised || failure_raise(failure, problem.kind, problem.message);
}

void sim_hashes_settle(struct sim_hashes *hashes)
{
    if (hashes->count == 0) {
        return;
    }
    qsort(hashes->rows, hashes->count, sizeof *hashes->rows, compare_rows);
    size_t kept = 0;
    for (size_t i = 0; i < hashes->count; i++) {
        bool replaced = i + 1 < hashes->count && compare_indices(hashes->rows[i].index, hashes->rows[i + 1].index) == 0;
        if (!replaced) {
            hashes->rows[kept++] = hashes->rows[i];
        }
    }
    hashes->count = kept;
}

size_t sim_hashes_distinct_traces(struct arena *arena, const struct sim_hashes *hashes)
{
    struct text *traces = arena_allocate(arena, (hashes->count + 1) * sizeof *traces);
    for (size_t i = 0; i < hashes->count; i++) {
        traces[i] = hashes->rows[i].trace;
    }
    struct text_set distinct;
    text_set_build(arena, traces, hashes->count, &distinct);
    return distinct.count;
}

const struct sim_hash_row *sim_hashes_find(const struct sim_hashes *hashes, struct text index)
{
    for (size_t i = 0; i < hashes->count; i++) {
        if (text_equal(hashes->rows[i].index, index)) {
            return &hashes->rows[i];
        }
    }
    return NULL;
}

struct text sim_hashes_text(struct arena *arena, const struct sim_hashes *hashes)
{
    struct buffer out;
    buffer_start(&out, arena);
    for (size_t i = 0; i < hashes->count; i++) {
        const struct sim_hash_row *row = &hashes->rows[i];
        const struct text parts[] = {row->index, row->seed, row->trace, row->state};
        for (size_t part = 0; part < sizeof parts / sizeof parts[0]; part++) {
            buffer_add_string(&out, part > 0 ? " " : "");
            buffer_add_text(&out, parts[part]);
        }
        buffer_add_byte(&out, '\n');
    }
    return buffer_text(&out);
}
