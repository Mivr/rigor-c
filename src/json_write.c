#include "json_write.h"

#include "float_format.h"
#include "utf8.h"

#include <math.h>
#include <stdlib.h>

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

static size_t plain_length(struct text value, size_t start)
{
    size_t offset = start;
    while (offset < value.length && value.bytes[offset] >= ' ' && value.bytes[offset] <= '~' && value.bytes[offset] != '"' &&
           value.bytes[offset] != '\\') {
        offset++;
    }
    return offset - start;
}

static void add_string(struct buffer *out, struct text value)
{
    buffer_add_byte(out, '"');
    size_t offset = 0;
    while (offset < value.length) {
        size_t plain = plain_length(value, offset);
        if (plain > 0) {
            buffer_add(out, value.bytes + offset, plain);
            offset += plain;
            continue;
        }
        size_t length = 1;
        add_character(out, utf8_decode(value, offset, &length));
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
    if (failure == NULL) {
        buffer_add_string(out, isnan(number) ? "NaN" : number < 0 ? "-Infinity" : "Infinity");
        return true;
    }
    struct buffer message;
    buffer_start(&message, out->arena);
    buffer_add_string(&message, "Out of range float values are not JSON compliant: ");
    float_format_python(&message, number);
    return failure_raise(failure, "ValueError", buffer_text(&message));
}

static bool add_items(struct buffer *out, const struct json_value *array, struct failure *failure)
{
    buffer_add_byte(out, '[');
    for (size_t i = 0; i < array->count; i++) {
        if (i > 0) {
            buffer_add_byte(out, ',');
        }
        if (!json_write_canonical(out, array->items[i], failure)) {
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

static bool add_members(struct buffer *out, const struct json_value *object, struct failure *failure)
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
        if (!json_write_canonical(out, sorted[i]->value, failure)) {
            return false;
        }
    }
    buffer_add_byte(out, '}');
    return true;
}

void json_add_integer(struct buffer *out, const struct json_value *value)
{
    if (value->digits.length > 0) {
        buffer_add_text(out, value->digits);
    } else {
        buffer_add_signed(out, value->integer);
    }
}

bool json_write_canonical(struct buffer *out, const struct json_value *value, struct failure *failure)
{
    static const char *const constant_spellings[] = {"null", "false", "true"};
    if (value->kind <= JSON_TRUE) {
        buffer_add_string(out, constant_spellings[value->kind]);
    } else if (value->kind == JSON_INTEGER) {
        json_add_integer(out, value);
    } else if (value->kind == JSON_FLOAT) {
        return add_float(out, value->real, failure);
    } else if (value->kind == JSON_STRING) {
        add_string(out, value->string);
    } else if (value->kind == JSON_ARRAY) {
        return add_items(out, value, failure);
    } else {
        return add_members(out, value, failure);
    }
    return true;
}

bool json_canonical_bytes(struct arena *arena, const struct json_value *value, struct text *bytes, struct failure *failure)
{
    struct buffer out;
    buffer_start(&out, arena);
    if (!json_write_canonical(&out, value, failure)) {
        return false;
    }
    buffer_add_byte(&out, '\n');
    *bytes = buffer_text(&out);
    return true;
}
