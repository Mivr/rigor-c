#include "pydigits.h"

#include "buffer.h"
#include "pyrepr.h"
#include "unicode_normal.h"
#include "utf8.h"

enum { INTEGER_DIGITS_LIMIT = 4300, SHOWN_CHARACTERS = 200 };

bool pydigits_are(struct text value)
{
    size_t offset = 0;
    while (offset < value.length) {
        size_t length = 1;
        if (!unicode_is_digit(utf8_decode(value, offset, &length))) {
            return false;
        }
        offset += length;
    }
    return value.length > 0;
}

static char decimal_digit(unsigned long code_point)
{
    unsigned long first = code_point;
    while (first > 0 && unicode_is_decimal(first - 1)) {
        first--;
    }
    return (char)('0' + (code_point - first) % 10);
}

static bool invalid_literal(struct pyaccess access, struct text value)
{
    struct buffer message;
    buffer_start(&message, access.arena);
    pyrepr_text(&message, value);
    struct text shown = buffer_text(&message);
    size_t end = 0;
    for (size_t i = 0; i < SHOWN_CHARACTERS && end < shown.length; i++) {
        size_t length = 1;
        utf8_decode(shown, end, &length);
        end += length;
    }
    shown.length = end;
    struct buffer error;
    buffer_start(&error, access.arena);
    buffer_add_string(&error, "invalid literal for int() with base 10: ");
    buffer_add_text(&error, shown);
    return pyaccess_raise(access, "ValueError", buffer_text(&error));
}

static bool too_long(struct pyaccess access, size_t count)
{
    struct buffer error;
    buffer_start(&error, access.arena);
    buffer_add_string(&error, "Exceeds the limit (4300 digits) for integer string conversion: value has ");
    buffer_add_unsigned(&error, count);
    buffer_add_string(&error, " digits; use sys.set_int_max_str_digits() to increase the limit");
    return pyaccess_raise(access, "ValueError", buffer_text(&error));
}

static bool convert(struct text value, struct buffer *converted)
{
    size_t offset = 0;
    while (offset < value.length) {
        size_t length = 1;
        unsigned long code_point = utf8_decode(value, offset, &length);
        if (!unicode_is_decimal(code_point)) {
            return false;
        }
        buffer_add_byte(converted, decimal_digit(code_point));
        offset += length;
    }
    return true;
}

static bool is_ascii(struct text value)
{
    for (size_t i = 0; i < value.length; i++) {
        if ((unsigned char)value.bytes[i] >= 0x80) {
            return false;
        }
    }
    return true;
}

bool pydigits_integer(struct pyaccess access, struct text value, struct text *digits)
{
    struct buffer converted;
    buffer_start(&converted, access.arena);
    bool plain = is_ascii(value);
    if (!plain && !convert(value, &converted)) {
        return invalid_literal(access, value);
    }
    *digits = plain ? value : buffer_text(&converted);
    if (digits->length > INTEGER_DIGITS_LIMIT) {
        return too_long(access, digits->length);
    }
    while (digits->length > 1 && digits->bytes[0] == '0') {
        digits->bytes++;
        digits->length--;
    }
    return true;
}
