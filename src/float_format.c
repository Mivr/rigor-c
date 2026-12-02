#include "float_format.h"

#include <float.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { MAX_SIGNIFICANT_DIGITS = 17, SCIENTIFIC_CAPACITY = 40, FIXED_LOW_EXPONENT = -4, FIXED_HIGH_EXPONENT = 16 };

struct decimal {
    char digits[MAX_SIGNIFICANT_DIGITS + 1];
    size_t digit_count;
    int exponent;
};

static void read_scientific(const char *scientific, struct decimal *decimal)
{
    decimal->digit_count = 0;
    for (const char *cursor = scientific; *cursor != 'e'; cursor++) {
        if (*cursor >= '0' && *cursor <= '9') {
            decimal->digits[decimal->digit_count++] = *cursor;
        }
    }
    while (decimal->digit_count > 1 && decimal->digits[decimal->digit_count - 1] == '0') {
        decimal->digit_count--;
    }
    decimal->digits[decimal->digit_count] = '\0';
    decimal->exponent = atoi(strchr(scientific, 'e') + 1);
}

static void shortest_decimal(double magnitude, struct decimal *decimal)
{
    char scientific[SCIENTIFIC_CAPACITY];
    for (int precision = magnitude < DBL_MIN ? 1 : DBL_DIG; precision <= MAX_SIGNIFICANT_DIGITS; precision++) {
        snprintf(scientific, sizeof scientific, "%.*e", precision - 1, magnitude);
        if (strtod(scientific, NULL) == magnitude) {
            break;
        }
    }
    read_scientific(scientific, decimal);
}

static void add_zeros(struct buffer *out, int count)
{
    for (int i = 0; i < count; i++) {
        buffer_add_byte(out, '0');
    }
}

static void add_fixed(struct buffer *out, const struct decimal *decimal)
{
    int point = decimal->exponent + 1;
    int digit_count = (int)decimal->digit_count;
    if (point <= 0) {
        buffer_add_string(out, "0.");
        add_zeros(out, -point);
        buffer_add(out, decimal->digits, decimal->digit_count);
        return;
    }
    if (point >= digit_count) {
        buffer_add(out, decimal->digits, decimal->digit_count);
        add_zeros(out, point - digit_count);
        buffer_add_string(out, ".0");
        return;
    }
    buffer_add(out, decimal->digits, (size_t)point);
    buffer_add_byte(out, '.');
    buffer_add(out, decimal->digits + point, decimal->digit_count - (size_t)point);
}

static void add_scientific(struct buffer *out, const struct decimal *decimal)
{
    buffer_add_byte(out, decimal->digits[0]);
    if (decimal->digit_count > 1) {
        buffer_add_byte(out, '.');
        buffer_add(out, decimal->digits + 1, decimal->digit_count - 1);
    }
    buffer_add_string(out, decimal->exponent < 0 ? "e-" : "e+");
    int magnitude = decimal->exponent < 0 ? -decimal->exponent : decimal->exponent;
    if (magnitude < 10) {
        buffer_add_byte(out, '0');
    }
    buffer_add_signed(out, magnitude);
}

static bool add_special(struct buffer *out, double number)
{
    if (isnan(number)) {
        buffer_add_string(out, "nan");
        return true;
    }
    if (isinf(number)) {
        buffer_add_string(out, number < 0 ? "-inf" : "inf");
        return true;
    }
    if (number == 0.0) {
        buffer_add_string(out, signbit(number) ? "-0.0" : "0.0");
        return true;
    }
    return false;
}

void float_format_python(struct buffer *out, double number)
{
    if (add_special(out, number)) {
        return;
    }
    if (number < 0) {
        buffer_add_byte(out, '-');
    }
    struct decimal decimal;
    shortest_decimal(fabs(number), &decimal);
    if (decimal.exponent >= FIXED_LOW_EXPONENT && decimal.exponent < FIXED_HIGH_EXPONENT) {
        add_fixed(out, &decimal);
    } else {
        add_scientific(out, &decimal);
    }
}
