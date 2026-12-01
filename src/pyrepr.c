#include "pyrepr.h"

#include "float_format.h"
#include "utf8.h"

static bool contains_byte(struct text value, char wanted)
{
    for (size_t i = 0; i < value.length; i++) {
        if (value.bytes[i] == wanted) {
            return true;
        }
    }
    return false;
}

struct code_point_range {
    unsigned long first;
    unsigned long last;
};

static const struct code_point_range unprintable_ranges[] = {
    {0x80, 0xA0},     {0xAD, 0xAD},     {0x2000, 0x200F}, {0x2028, 0x202F}, {0x205F, 0x206F},
    {0x3000, 0x3000}, {0xD800, 0xF8FF}, {0xFEFF, 0xFEFF}, {0xFFFE, 0xFFFF}, {0xF0000, 0x10FFFF},
};

static bool is_printable_beyond_ascii(unsigned long code_point)
{
    size_t range_count = sizeof unprintable_ranges / sizeof unprintable_ranges[0];
    for (size_t i = 0; i < range_count; i++) {
        if (code_point >= unprintable_ranges[i].first && code_point <= unprintable_ranges[i].last) {
            return false;
        }
    }
    return true;
}

static void add_escaped(struct buffer *out, unsigned long code_point)
{
    if (code_point <= 0xFF) {
        buffer_add_string(out, "\\x");
        buffer_add_hex(out, code_point, 2);
    } else if (code_point <= 0xFFFF) {
        buffer_add_string(out, "\\u");
        buffer_add_hex(out, code_point, 4);
    } else {
        buffer_add_string(out, "\\U");
        buffer_add_hex(out, code_point, 8);
    }
}

static void add_ascii(struct buffer *out, char character, char quote)
{
    if (character == quote || character == '\\') {
        buffer_add_byte(out, '\\');
        buffer_add_byte(out, character);
    } else if (character == '\t') {
        buffer_add_string(out, "\\t");
    } else if (character == '\n') {
        buffer_add_string(out, "\\n");
    } else if (character == '\r') {
        buffer_add_string(out, "\\r");
    } else if (character < ' ' || character == 0x7F) {
        add_escaped(out, (unsigned long)(unsigned char)character);
    } else {
        buffer_add_byte(out, character);
    }
}

void pyrepr_text(struct buffer *out, struct text value)
{
    char quote = contains_byte(value, '\'') && !contains_byte(value, '"') ? '"' : '\'';
    buffer_add_byte(out, quote);
    size_t offset = 0;
    while (offset < value.length) {
        size_t length = 1;
        unsigned long code_point = utf8_decode(value, offset, &length);
        if (code_point < 0x80) {
            add_ascii(out, (char)code_point, quote);
        } else if (is_printable_beyond_ascii(code_point)) {
            buffer_add(out, value.bytes + offset, length);
        } else {
            add_escaped(out, code_point);
        }
        offset += length;
    }
    buffer_add_byte(out, quote);
}

static void add_items(struct buffer *out, const struct json_value *array)
{
    buffer_add_byte(out, '[');
    for (size_t i = 0; i < array->count; i++) {
        buffer_add_string(out, i == 0 ? "" : ", ");
        pyrepr_value(out, array->items[i]);
    }
    buffer_add_byte(out, ']');
}

static void add_members(struct buffer *out, const struct json_value *object)
{
    buffer_add_byte(out, '{');
    for (size_t i = 0; i < object->count; i++) {
        buffer_add_string(out, i == 0 ? "" : ", ");
        pyrepr_text(out, object->members[i].key);
        buffer_add_string(out, ": ");
        pyrepr_value(out, object->members[i].value);
    }
    buffer_add_byte(out, '}');
}

static void add_integer(struct buffer *out, const struct json_value *value)
{
    if (value->digits.length > 0) {
        buffer_add_text(out, value->digits);
    } else {
        buffer_add_signed(out, value->integer);
    }
}

void pyrepr_value(struct buffer *out, const struct json_value *value)
{
    static const char *const constant_names[] = {"None", "False", "True"};
    if (value->kind <= JSON_TRUE) {
        buffer_add_string(out, constant_names[value->kind]);
    } else if (value->kind == JSON_INTEGER) {
        add_integer(out, value);
    } else if (value->kind == JSON_FLOAT) {
        float_format_python(out, value->real);
    } else if (value->kind == JSON_STRING) {
        pyrepr_text(out, value->string);
    } else if (value->kind == JSON_ARRAY) {
        add_items(out, value);
    } else {
        add_members(out, value);
    }
}

void pystr_value(struct buffer *out, const struct json_value *value)
{
    if (value->kind == JSON_STRING) {
        buffer_add_text(out, value->string);
    } else {
        pyrepr_value(out, value);
    }
}
