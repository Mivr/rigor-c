#include "pytext.h"

#include "unicode_classes.h"
#include "unicode_normal.h"
#include "utf8.h"

#include <string.h>

static const struct text replacement_character = {"\xEF\xBF\xBD", 3};

struct text pytext_decode(struct arena *arena, struct text bytes)
{
    struct utf8_problem problem;
    if (!utf8_find_problem(bytes, &problem)) {
        return bytes;
    }
    struct buffer out;
    buffer_start(&out, arena);
    struct text rest = bytes;
    while (utf8_find_problem(rest, &problem)) {
        if (problem.start > 0) {
            buffer_add(&out, rest.bytes, problem.start);
        }
        buffer_add_text(&out, replacement_character);
        rest = text_from(rest, problem.end);
    }
    buffer_add_text(&out, rest);
    return buffer_text(&out);
}

static bool space_at(struct text value, size_t offset, size_t *length)
{
    unsigned long code_point = utf8_decode(value, offset, length);
    return unicode_is_space(code_point);
}

static size_t character_before(struct text value, size_t end)
{
    size_t start = end - 1;
    while (start > 0 && ((unsigned char)value.bytes[start] & 0xC0) == 0x80) {
        start--;
    }
    return start;
}

struct text pytext_strip(struct text value)
{
    size_t start = 0;
    size_t length = 0;
    while (start < value.length && space_at(value, start, &length)) {
        start += length;
    }
    size_t end = value.length;
    while (end > start && space_at(value, character_before(value, end), &length)) {
        end = character_before(value, end);
    }
    return text_slice(value, start, end);
}

static bool breaks_line(unsigned long code_point)
{
    bool control = (code_point >= 0x0A && code_point <= 0x0D) || (code_point >= 0x1C && code_point <= 0x1E);
    return control || code_point == 0x85 || code_point == 0x2028 || code_point == 0x2029;
}

static size_t line_break_length(struct text value, size_t offset, size_t *length)
{
    unsigned char first = (unsigned char)value.bytes[offset];
    if (first >= ' ' && first < 0x80) {
        *length = 1;
        return 0;
    }
    bool breaks = breaks_line(utf8_decode(value, offset, length));
    bool pair = value.bytes[offset] == '\r' && offset + 1 < value.length && value.bytes[offset + 1] == '\n';
    return !breaks ? 0 : pair ? 2 : *length;
}

struct list pytext_splitlines(struct arena *arena, struct text value)
{
    struct list lines = {NULL, 0, 0};
    size_t start = 0;
    size_t offset = 0;
    while (offset < value.length) {
        size_t length = 0;
        size_t line_break = line_break_length(value, offset, &length);
        if (line_break == 0) {
            offset += length;
            continue;
        }
        list_add_text(arena, &lines, text_slice(value, start, offset));
        offset += line_break;
        start = offset;
    }
    if (start < value.length) {
        list_add_text(arena, &lines, text_from(value, start));
    }
    return lines;
}

struct list pytext_split_words(struct arena *arena, struct text value)
{
    struct list words = {NULL, 0, 0};
    size_t offset = 0;
    size_t length = 0;
    while (offset < value.length) {
        size_t start = offset;
        while (offset < value.length && !space_at(value, offset, &length)) {
            offset += length;
        }
        if (offset > start) {
            list_add_text(arena, &words, text_slice(value, start, offset));
        }
        offset += offset < value.length ? length : 0;
    }
    return words;
}

struct list pytext_split_on(struct arena *arena, struct text value, char separator)
{
    struct list parts = {NULL, 0, 0};
    size_t start = 0;
    for (size_t i = 0; i <= value.length; i++) {
        if (i == value.length || value.bytes[i] == separator) {
            list_add_text(arena, &parts, text_slice(value, start, i));
            start = i + 1;
        }
    }
    return parts;
}

struct text pytext_upper_ascii(struct arena *arena, struct text value)
{
    char *copy = arena_copy(arena, value.bytes, value.length);
    for (size_t i = 0; i < value.length; i++) {
        copy[i] = (char)(copy[i] >= 'a' && copy[i] <= 'z' ? copy[i] - 'a' + 'A' : copy[i]);
    }
    struct text upper = {copy, value.length};
    return upper;
}

bool pytext_is_lowercase(struct text value)
{
    bool lowercase = false;
    size_t offset = 0;
    while (offset < value.length) {
        size_t length = 0;
        unsigned long code_point = utf8_decode(value, offset, &length);
        if (unicode_is_uppercase(code_point)) {
            return false;
        }
        lowercase = lowercase || unicode_is_lowercase(code_point);
        offset += length;
    }
    return lowercase;
}
