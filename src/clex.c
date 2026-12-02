#include "clex.h"

#include "unicode_normal.h"

#include <string.h>

enum piece_kind { PIECE_NEWLINE, PIECE_RAW, PIECE_COMMENT, PIECE_OPEN, PIECE_CODE };

struct lexer {
    struct arena *arena;
    struct clex_nfa nfa;
    struct clex_chars chars;
    struct clex_set state;
    uint32_t last;
    uint32_t *line;
    size_t length;
    size_t start;
    bool started;
    size_t capacity;
    struct clex_refusals *found;
};

static const char marker_why[] = "a GNU line marker: only the compiler writes one";
static const char directive_why[] = "a directive after Unicode white space or a universal character name: the compile honours it, clang -E does not";

static size_t line_end(const struct clex_chars *chars, size_t index)
{
    while (index < chars->count && chars->points[index] != '\n') {
        index++;
    }
    return index;
}

static size_t literal_end(const struct clex_chars *chars, size_t index)
{
    uint32_t quote = chars->points[index++];
    while (index < chars->count && chars->points[index] != quote && chars->points[index] != '\n') {
        bool escaped = chars->points[index] == '\\' && index + 1 < chars->count && chars->points[index + 1] != '\n';
        index += escaped ? 2 : 1;
    }
    return index < chars->count && chars->points[index] == quote ? index + 1 : index;
}

static size_t comment_end(const struct clex_chars *chars, size_t index)
{
    size_t end = index + 2;
    while (end + 1 < chars->count && !(chars->points[end] == '*' && chars->points[end + 1] == '/')) {
        end++;
    }
    return end + 1 < chars->count ? end + 2 : 0;
}

static size_t header_end(const struct clex_chars *chars, size_t index)
{
    while (index < chars->count && chars->points[index] != '>' && chars->points[index] != '\n') {
        index++;
    }
    return index;
}

static bool starts_raw(const struct lexer *lexer, uint32_t point)
{
    bool joined = point == '_' || point == '$' || unicode_is_alnum(point);
    return (lexer->last == 'r' || lexer->last == 'g') && !joined && clex_has(&lexer->state, lexer->nfa.raw_end);
}

static bool starts_header(const struct lexer *lexer)
{
    return clex_has(&lexer->state, lexer->nfa.directive_end) || clex_has(&lexer->state, lexer->nfa.has_end);
}

static enum piece_kind comment_piece(const struct clex_chars *chars, size_t index, size_t *end)
{
    bool line = chars->points[index + 1] == '/';
    *end = line ? line_end(chars, index) : comment_end(chars, index);
    return *end == 0 ? PIECE_OPEN : PIECE_COMMENT;
}

static enum piece_kind code_piece(const struct lexer *lexer, size_t index, size_t *end)
{
    uint32_t point = lexer->chars.points[index];
    if (point == '<' && starts_header(lexer)) {
        *end = header_end(&lexer->chars, index);
    } else if (point == '"' || point == '\'') {
        *end = literal_end(&lexer->chars, index);
    }
    return PIECE_CODE;
}

static enum piece_kind piece(const struct lexer *lexer, size_t index, size_t *end)
{
    const struct clex_chars *chars = &lexer->chars;
    uint32_t point = chars->points[index];
    uint32_t next = index + 1 < chars->count ? chars->points[index + 1] : 0;
    *end = index + 1;
    if (point == '\n') {
        return PIECE_NEWLINE;
    }
    if (starts_raw(lexer, point)) {
        *end = line_end(chars, index);
        return PIECE_RAW;
    }
    if (point == '/' && (next == '/' || next == '*')) {
        return comment_piece(chars, index, end);
    }
    return code_piece(lexer, index, end);
}

static void read_point(struct lexer *lexer, uint32_t point)
{
    lexer->line[lexer->length++] = point;
    clex_step(&lexer->nfa, &lexer->state, point);
    lexer->last = point;
}

static void add_refusal(struct lexer *lexer, const char *rule, const char *why)
{
    struct clex_refusals *found = lexer->found;
    if (found->count == lexer->capacity) {
        size_t capacity = lexer->capacity * 2 + 8;
        struct clex_refusal *items = arena_allocate(lexer->arena, capacity * sizeof *items);
        if (found->count > 0) {
            memcpy(items, found->items, found->count * sizeof *items);
        }
        found->items = items;
        lexer->capacity = capacity;
    }
    struct clex_refusal refusal = {lexer->start, rule, why};
    found->items[found->count++] = refusal;
}

static size_t hash_end(const uint32_t *points, size_t count, size_t offset)
{
    if (offset < count && points[offset] == '#') {
        return offset + 1;
    }
    return offset + 1 < count && points[offset] == '%' && points[offset + 1] == ':' ? offset + 2 : 0;
}

static bool plain_blanks(const uint32_t *points, size_t from, size_t stop)
{
    for (size_t i = from; i < stop; i++) {
        if (points[i] != ' ' && points[i] != '\t' && points[i] != '\f' && points[i] != '\v') {
            return false;
        }
    }
    return true;
}

static bool name_point(uint32_t point)
{
    return (point >= 'a' && point <= 'z') || (point >= 'A' && point <= 'Z') || (point >= '0' && point <= '9') || point == '_';
}

static size_t hex_escape(const uint32_t *points, size_t count, size_t offset, size_t digits)
{
    size_t found = 0;
    while (found < digits && offset + 2 + found < count && clex_is_hex(points[offset + 2 + found])) {
        found++;
    }
    return found == digits ? digits + 2 : 0;
}

static size_t braced_escape(const uint32_t *points, size_t count, size_t offset)
{
    if (offset + 2 >= count || points[offset + 2] != '{') {
        return 0;
    }
    size_t close = offset + 3;
    while (close < count && points[close] != '}' && points[close] != '\n') {
        close++;
    }
    return close < count && points[close] == '}' ? close - offset + 1 : 0;
}

static size_t escape_length(const uint32_t *points, size_t count, size_t offset)
{
    uint32_t kind = offset + 1 < count && points[offset] == '\\' ? points[offset + 1] : 0;
    size_t length = kind == 'u' ? hex_escape(points, count, offset, 4) : kind == 'U' ? hex_escape(points, count, offset, 8) : 0;
    if (length == 0 && (kind == 'u' || kind == 'N')) {
        length = braced_escape(points, count, offset);
    }
    return length;
}

size_t clex_space_end(const uint32_t *points, size_t count, size_t offset)
{
    while (offset < count) {
        size_t unit = clex_is_blank(points[offset]) ? 1 : escape_length(points, count, offset);
        if (unit == 0) {
            return offset;
        }
        offset += unit;
    }
    return offset;
}

static void check_line(struct lexer *lexer)
{
    const uint32_t *points = lexer->line;
    size_t count = lexer->length;
    size_t before = clex_space_end(points, count, 0);
    size_t after_hash = hash_end(points, count, before);
    if (after_hash == 0) {
        return;
    }
    size_t name = clex_space_end(points, count, after_hash);
    if (name < count && points[name] >= '0' && points[name] <= '9') {
        add_refusal(lexer, "line-marker", marker_why);
    }
    size_t name_end = name;
    while (name_end < count && name_point(points[name_end])) {
        name_end++;
    }
    size_t end = clex_space_end(points, count, name_end);
    bool plain = plain_blanks(points, 0, before) && plain_blanks(points, after_hash, name) && plain_blanks(points, name_end, end);
    if (!plain) {
        add_refusal(lexer, "unicode-directive", directive_why);
    }
}

static void finish_line(struct lexer *lexer)
{
    check_line(lexer);
    lexer->length = 0;
    lexer->started = false;
    lexer->state = clex_start(&lexer->nfa);
    lexer->last = 0;
}

static bool lex_piece(struct lexer *lexer, size_t index, size_t *end)
{
    enum piece_kind kind = piece(lexer, index, end);
    if (!lexer->started) {
        lexer->start = lexer->chars.lines[index];
        lexer->started = true;
    }
    if (kind == PIECE_OPEN) {
        lexer->found->open = true;
        lexer->found->open_line = lexer->chars.lines[index];
        return false;
    }
    if (kind == PIECE_NEWLINE) {
        finish_line(lexer);
    } else if (kind == PIECE_COMMENT) {
        read_point(lexer, ' ');
    } else {
        for (size_t i = index; i < *end; i++) {
            read_point(lexer, lexer->chars.points[i]);
        }
    }
    return true;
}

void clex_source_refusals(struct arena *arena, struct text bytes, struct clex_refusals *found)
{
    struct lexer *lexer = arena_allocate(arena, sizeof *lexer);
    memset(lexer, 0, sizeof *lexer);
    memset(found, 0, sizeof *found);
    lexer->arena = arena;
    lexer->found = found;
    clex_build(arena, &lexer->nfa);
    lexer->chars = clex_logical_chars(arena, bytes);
    lexer->line = arena_allocate(arena, (lexer->chars.count + 1) * sizeof *lexer->line);
    finish_line(lexer);
    size_t index = 0;
    while (index < lexer->chars.count) {
        size_t end = index + 1;
        if (!lex_piece(lexer, index, &end)) {
            return;
        }
        index = end;
    }
    if (lexer->length > 0) {
        check_line(lexer);
    }
}
