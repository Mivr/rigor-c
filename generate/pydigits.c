#include "pydigits.h"

#include "buffer.h"
#include "json_read_number.h"

#include <string.h>

struct signed_digits {
    bool negative;
    struct text digits;
};

static struct signed_digits digits_of(struct arena *arena, const struct json_value *value)
{
    struct buffer spelled;
    buffer_start(&spelled, arena);
    if (value->digits.length > 0) {
        buffer_add_text(&spelled, value->digits);
    } else {
        buffer_add_signed(&spelled, value->kind == JSON_INTEGER ? value->integer : value->kind == JSON_TRUE);
    }
    struct text digits = buffer_text(&spelled);
    struct signed_digits result = {digits.bytes[0] == '-', digits};
    if (result.negative) {
        result.digits.bytes++;
        result.digits.length--;
    }
    return result;
}

static int digit_at(struct text digits, size_t place)
{
    return place < digits.length ? digits.bytes[digits.length - 1 - place] - '0' : 0;
}

static int compare_magnitudes(struct text left, struct text right)
{
    if (left.length != right.length) {
        return left.length < right.length ? -1 : 1;
    }
    return memcmp(left.bytes, right.bytes, left.length);
}

static struct text combine(struct arena *arena, struct text large, struct text small, int sign)
{
    size_t size = large.length + 1;
    char *digits = arena_allocate(arena, size);
    int carry = 0;
    for (size_t place = 0; place < size; place++) {
        int digit = digit_at(large, place) + sign * digit_at(small, place) + carry;
        carry = digit < 0 ? -1 : digit / 10;
        digits[size - 1 - place] = (char)('0' + (digit + 10) % 10);
    }
    struct text result = {digits, size};
    while (result.length > 1 && result.bytes[0] == '0') {
        result.bytes++;
        result.length--;
    }
    return result;
}

struct json_value *pydigits_add(struct arena *arena, const struct json_value *left, const struct json_value *right)
{
    struct signed_digits first = digits_of(arena, left);
    struct signed_digits second = digits_of(arena, right);
    if (compare_magnitudes(first.digits, second.digits) < 0) {
        struct signed_digits kept = first;
        first = second;
        second = kept;
    }
    struct text magnitude = combine(arena, first.digits, second.digits, first.negative == second.negative ? 1 : -1);
    struct buffer spelled;
    buffer_start(&spelled, arena);
    buffer_add_string(&spelled, first.negative && !text_is(magnitude, "0") ? "-" : "");
    buffer_add_text(&spelled, magnitude);
    return json_integer_from_digits(arena, buffer_text(&spelled));
}
