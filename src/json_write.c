#include "json_write.h"

#include "float_format.h"
#include "utf8.h"

#include <math.h>
#include <stdlib.h>

enum { ENCODER_DEPTH = 9997, SORT_KEY_DEPTH = 4 };

static bool write_value(struct buffer *out, const struct json_value *value, size_t depth, struct failure *failure);

static void add_code_point(struct buffer *out, unsigned long code_point)
{
    if (code_point >= 0x10000) {
        unsigned long reduced = code_point - 0x10000;
        add_code_point(out, 0xD800 | (reduced >> 10));
        add_code_point(out, 0xDC00 | (reduced & 0x3FF));
        return;
    }
    buffer_add_string(out, "\\u");
    buffer_add_hex(out, code_point, 4);
}

static void add_character(struct buffer *out, unsigned long code_point)
{
    static const char letters[] = "\"\\\b\f\n\r\t";
    static const char *const escapes[] = {"\\\"", "\\\\", "\\b", "\\f", "\\n", "\\r", "\\t"};
    for (size_t i = 0; letters[i] != '\0'; i++) {
        if (code_point == (unsigned long)(unsigned char)letters[i]) {
            buffer_add_string(out, escapes[i]);
            return;
        }
    }
    if (code_point >= ' ' && code_point <= '~') {
        buffer_add_byte(out, (char)code_point);
        return;
    }
    add_code_point(out, code_point);
}

static size_t plain_run(struct text value, size_t offset)
{
    size_t end = offset;
    while (end < value.length && value.bytes[end] >= ' ' && value.bytes[end] <= '~' && value.bytes[end] != '"' && value.bytes[end] != '\\') {
        end++;
    }
    return end - offset;
}

static void add_string(struct buffer *out, struct text value)
{
    buffer_add_byte(out, '"');
    size_t offset = 0;
    while (offset < value.length) {
        size_t length = plain_run(value, offset);
        if (length > 0) {
            buffer_add(out, value.bytes + offset, length);
        } else {
            add_character(out, utf8_decode(value, offset, &length));
        }
        offset += length;
    }
    buffer_add_byte(out, '"');
}

static bool add_float(struct buffer *out, double number, struct failure *failure)
{
    if (isfinite(number)) {
        float_format_python(out, number);
        return true;
    }
    struct buffer message;
    buffer_start(&message, out->arena);
    buffer_add_string(&message, "Out of range float values are not JSON compliant: ");
    float_format_python(&message, number);
    return failure_raise(failure, "ValueError", buffer_text(&message));
}

static bool add_items(struct buffer *out, const struct json_value *array, size_t depth, struct failure *failure)
{
    buffer_add_byte(out, '[');
    for (size_t i = 0; i < array->count; i++) {
        if (i > 0) {
            buffer_add_byte(out, ',');
        }
        if (!write_value(out, array->items[i], depth, failure)) {
            return false;
        }
    }
    buffer_add_byte(out, ']');
    return true;
}

static int compare_members(const void *left, const void *right)
{
    const struct json_member *const *first = left;
    const struct json_member *const *second = right;
    return text_compare((*first)->key, (*second)->key);
}

static bool add_members(struct buffer *out, const struct json_value *object, size_t depth, struct failure *failure)
{
    const struct json_member **sorted = arena_allocate(out->arena, (object->count + 1) * sizeof *sorted);
    for (size_t i = 0; i < object->count; i++) {
        sorted[i] = &object->members[i];
    }
    qsort(sorted, object->count, sizeof *sorted, compare_members);
    buffer_add_byte(out, '{');
    for (size_t i = 0; i < object->count; i++) {
        buffer_add_string(out, i > 0 ? "," : "");
        add_string(out, sorted[i]->key);
        buffer_add_byte(out, ':');
        if (!write_value(out, sorted[i]->value, depth, failure)) {
            return false;
        }
    }
    buffer_add_byte(out, '}');
    return true;
}

static void add_integer(struct buffer *out, const struct json_value *value)
{
    if (value->digits.length > 0) {
        buffer_add_text(out, value->digits);
    } else {
        buffer_add_signed(out, value->integer);
    }
}

static bool add_container(struct buffer *out, const struct json_value *container, size_t depth, struct failure *failure)
{
    if (depth >= ENCODER_DEPTH) {
        return failure_raise(failure, "RecursionError", text_of("maximum recursion depth exceeded while encoding a JSON object"));
    }
    return container->kind == JSON_ARRAY ? add_items(out, container, depth + 1, failure) : add_members(out, container, depth + 1, failure);
}

static bool write_value(struct buffer *out, const struct json_value *value, size_t depth, struct failure *failure)
{
    static const char *const constant_spellings[] = {"null", "false", "true"};
    if (value->kind <= JSON_TRUE) {
        buffer_add_string(out, constant_spellings[value->kind]);
    } else if (value->kind == JSON_INTEGER) {
        add_integer(out, value);
    } else if (value->kind == JSON_FLOAT) {
        return add_float(out, value->real, failure);
    } else if (value->kind == JSON_STRING) {
        add_string(out, value->string);
    } else {
        return add_container(out, value, depth, failure);
    }
    return true;
}

bool json_write_canonical(struct buffer *out, const struct json_value *value, struct failure *failure)
{
    return write_value(out, value, 0, failure);
}

static bool canonical_bytes(struct buffer *out, const struct json_value *value, size_t depth, struct failure *failure)
{
    bool written = write_value(out, value, depth, failure);
    buffer_add_byte(out, '\n');
    return written;
}

bool json_canonical_bytes(struct arena *arena, const struct json_value *value, struct text *bytes, struct failure *failure)
{
    struct buffer out;
    buffer_start(&out, arena);
    bool written = canonical_bytes(&out, value, 0, failure);
    *bytes = buffer_text(&out);
    return written;
}

bool json_canonical_sort_key(struct arena *arena, const struct json_value *value, struct text *bytes, struct failure *failure)
{
    struct buffer out;
    buffer_start(&out, arena);
    bool written = canonical_bytes(&out, value, SORT_KEY_DEPTH, failure);
    *bytes = buffer_text(&out);
    return written;
}
