#include "option_integer.h"

#include "buffer.h"
#include "json_read_number.h"

static bool is_space(char byte)
{
    return byte == ' ' || (byte >= '\t' && byte <= '\r') || (byte >= 0x1C && byte <= 0x1F);
}

static bool is_digit(char byte)
{
    return byte >= '0' && byte <= '9';
}

static struct text strip(struct text value)
{
    while (value.length > 0 && is_space(value.bytes[0])) {
        value.bytes++;
        value.length--;
    }
    while (value.length > 0 && is_space(value.bytes[value.length - 1])) {
        value.length--;
    }
    return value;
}

static bool add_digits(struct buffer *out, struct text digits)
{
    bool after_digit = false;
    for (size_t i = 0; i < digits.length; i++) {
        char byte = digits.bytes[i];
        if (!is_digit(byte) && !(byte == '_' && after_digit)) {
            return false;
        }
        after_digit = is_digit(byte);
        if (after_digit) {
            buffer_add_byte(out, byte);
        }
    }
    return after_digit;
}

static struct text without_zeros(struct text digits)
{
    while (digits.length > 1 && digits.bytes[0] == '0') {
        digits.bytes++;
        digits.length--;
    }
    return digits;
}

struct json_value *option_integer(struct arena *arena, struct text spelling)
{
    struct text value = strip(spelling);
    bool has_sign = value.length > 0 && (value.bytes[0] == '-' || value.bytes[0] == '+');
    bool negative = has_sign && value.bytes[0] == '-';
    if (has_sign) {
        value.bytes++;
        value.length--;
    }
    struct buffer digits;
    buffer_start(&digits, arena);
    struct failure ignored;
    failure_clear(&ignored);
    if (!add_digits(&digits, value) || !json_integer_digits_fit(arena, buffer_text(&digits), &ignored)) {
        return NULL;
    }
    struct text magnitude = without_zeros(buffer_text(&digits));
    struct buffer number;
    buffer_start(&number, arena);
    buffer_add_string(&number, negative && !text_is(magnitude, "0") ? "-" : "");
    buffer_add_text(&number, magnitude);
    return json_integer_from_digits(arena, buffer_text(&number));
}
