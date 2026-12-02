#include "unicode_normal.h"
#include "vectors.h"

#include <string.h>

enum unicode_mode { MODE_NFC, MODE_NFKC, MODE_CASEFOLD, MODE_LOWER, MODE_DECIMAL, MODE_XID_START, MODE_XID_CONTINUE, MODE_UPPER, MODE_DIGIT, MODE_UNKNOWN };

static const char *const mode_names[] = {"nfc", "nfkc", "casefold", "lower", "decimal", "xid_start", "xid_continue", "upper", "digit"};

static struct text split_at(struct text *rest, char separator)
{
    const char *found = memchr(rest->bytes, separator, rest->length);
    size_t length = found == NULL ? rest->length : (size_t)(found - rest->bytes);
    struct text piece = {rest->bytes, length};
    size_t skip = found == NULL ? length : length + 1;
    rest->bytes += skip;
    rest->length -= skip;
    return piece;
}

static unsigned long hex_number(struct text word)
{
    unsigned long number = 0;
    for (size_t i = 0; i < word.length; i++) {
        char digit = word.bytes[i];
        unsigned long value = digit <= '9' ? (unsigned long)(digit - '0') : (unsigned long)(digit - 'A' + 10);
        number = number * 16 + value;
    }
    return number;
}

static struct code_points parse_code_points(struct arena *arena, struct text spaced)
{
    size_t count = 0;
    for (size_t i = 0; i < spaced.length; i++) {
        count += spaced.bytes[i] == ' ' ? 1 : 0;
    }
    struct code_points parsed = {arena_allocate(arena, (count + 2) * sizeof *parsed.items), 0};
    struct text rest = spaced;
    while (rest.length > 0) {
        parsed.items[parsed.count] = hex_number(split_at(&rest, ' '));
        parsed.count++;
    }
    return parsed;
}

static struct json_value *integers(struct arena *arena, struct code_points values)
{
    struct json_value *array = json_new(arena, JSON_ARRAY);
    for (size_t i = 0; i < values.count; i++) {
        json_append(arena, array, json_integer(arena, (long long)values.items[i]));
    }
    return array;
}

static struct code_points decimal_digits(struct arena *arena, struct code_points input)
{
    struct code_points digits = {arena_allocate(arena, (input.count + 1) * sizeof *digits.items), input.count};
    for (size_t i = 0; i < input.count; i++) {
        int digit = unicode_decimal_digit(input.items[i]);
        digits.items[i] = digit < 0 ? input.items[i] : (unsigned long)digit;
    }
    return digits;
}

static struct code_points transform(struct arena *arena, enum unicode_mode mode, struct code_points input)
{
    if (mode == MODE_CASEFOLD || mode == MODE_LOWER) {
        return mode == MODE_CASEFOLD ? unicode_casefold(arena, input) : unicode_lower(arena, input);
    }
    return mode == MODE_DECIMAL ? decimal_digits(arena, input) : unicode_normalize(arena, input, mode == MODE_NFKC);
}

static bool answer(enum unicode_mode mode, unsigned long code_point)
{
    if (mode == MODE_UPPER || mode == MODE_DIGIT) {
        return mode == MODE_UPPER ? unicode_is_upper(code_point) : unicode_is_digit(code_point);
    }
    return mode == MODE_XID_START ? unicode_is_xid_start(code_point) : unicode_is_xid_continue(code_point);
}

static struct json_value *string_result(struct arena *arena, enum unicode_mode mode, struct code_points input)
{
    if (mode < MODE_XID_START) {
        return integers(arena, transform(arena, mode, input));
    }
    struct json_value *array = json_new(arena, JSON_ARRAY);
    for (size_t i = 0; i < input.count; i++) {
        json_append(arena, array, json_boolean(arena, answer(mode, input.items[i])));
    }
    return array;
}

static struct json_value *strings_result(struct arena *arena, enum unicode_mode mode, struct text rest)
{
    struct json_value *array = json_new(arena, JSON_ARRAY);
    size_t count = 1;
    for (size_t i = 0; i < rest.length; i++) {
        count += rest.bytes[i] == ';' ? 1 : 0;
    }
    for (size_t i = 0; i < count; i++) {
        struct code_points input = parse_code_points(arena, split_at(&rest, ';'));
        json_append(arena, array, string_result(arena, mode, input));
    }
    return array;
}

static void add_change(struct arena *arena, struct json_value *array, unsigned long code_point, struct code_points output)
{
    struct json_value *entry = json_new(arena, JSON_ARRAY);
    json_append(arena, entry, json_integer(arena, (long long)code_point));
    json_append(arena, entry, integers(arena, output));
    json_append(arena, array, entry);
}

static struct json_value *changed_code_points(struct arena *arena, enum unicode_mode mode, unsigned long first, unsigned long last)
{
    struct json_value *array = json_new(arena, JSON_ARRAY);
    struct arena scratch;
    arena_open(&scratch);
    for (unsigned long code_point = first; code_point <= last; code_point++) {
        unsigned long single = code_point;
        struct code_points input = {&single, 1};
        struct code_points output = transform(&scratch, mode, input);
        if (output.count != 1 || output.items[0] != code_point) {
            add_change(arena, array, code_point, output);
        }
    }
    arena_close(&scratch);
    return array;
}

static void add_range(struct arena *arena, struct json_value *array, unsigned long first, unsigned long last)
{
    struct json_value *range = json_new(arena, JSON_ARRAY);
    json_append(arena, range, json_integer(arena, (long long)first));
    json_append(arena, range, json_integer(arena, (long long)last));
    json_append(arena, array, range);
}

static struct json_value *true_ranges(struct arena *arena, enum unicode_mode mode, unsigned long first, unsigned long last)
{
    struct json_value *array = json_new(arena, JSON_ARRAY);
    unsigned long start = first;
    bool inside = false;
    for (unsigned long code_point = first; code_point <= last + 1; code_point++) {
        bool now = code_point <= last && answer(mode, code_point);
        if (now && !inside) {
            start = code_point;
        }
        if (!now && inside) {
            add_range(arena, array, start, code_point - 1);
        }
        inside = now;
    }
    return array;
}

static struct json_value *block_result(struct arena *arena, enum unicode_mode mode, struct text rest)
{
    unsigned long first = hex_number(split_at(&rest, ' '));
    unsigned long last = hex_number(rest);
    if (mode < MODE_XID_START) {
        return changed_code_points(arena, mode, first, last);
    }
    return true_ranges(arena, mode, first, last);
}

static enum unicode_mode mode_of(struct text name)
{
    for (size_t i = 0; i < MODE_UNKNOWN; i++) {
        if (text_is(name, mode_names[i])) {
            return (enum unicode_mode)i;
        }
    }
    return MODE_UNKNOWN;
}

static bool judge_vector(struct arena *arena, struct text input, struct json_value **result, struct failure *failure)
{
    struct text rest = input;
    struct text name = split_at(&rest, '\0');
    struct text suffix = text_of("_block");
    bool block = name.length > suffix.length && memcmp(name.bytes + name.length - suffix.length, suffix.bytes, suffix.length) == 0;
    struct text base = {name.bytes, block ? name.length - suffix.length : name.length};
    enum unicode_mode mode = mode_of(base);
    if (mode == MODE_UNKNOWN) {
        return failure_raise(failure, "error", text_of("unknown mode"));
    }
    *result = block ? block_result(arena, mode, rest) : strings_result(arena, mode, rest);
    return true;
}

int main(int argument_count, char **arguments)
{
    return vectors_check(argument_count > 1 ? arguments[1] : "tests", "unicode_vectors.txt", judge_vector);
}
