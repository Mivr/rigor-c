#include "regex.h"
#include "vectors.h"

#include <string.h>

static struct text field(struct text *rest)
{
    const char *zero = memchr(rest->bytes, '\0', rest->length);
    size_t length = zero == NULL ? rest->length : (size_t)(zero - rest->bytes);
    struct text value = {rest->bytes, length};
    size_t skip = zero == NULL ? length : length + 1;
    rest->bytes += skip;
    rest->length -= skip;
    return value;
}

static bool judge_vector(struct arena *arena, struct text input, struct json_value **result, struct failure *failure)
{
    struct text rest = input;
    struct text mode = field(&rest);
    struct text pattern = field(&rest);
    struct regex regex;
    if (!regex_compile(arena, arena_copy(arena, pattern.bytes, pattern.length), &regex)) {
        return failure_raise(failure, "error", text_of("the pattern does not compile"));
    }
    bool matched = text_is(mode, "full") ? regex_fullmatch(&regex, rest) : regex_match(&regex, rest);
    *result = json_boolean(arena, matched);
    return true;
}

int main(int argument_count, char **arguments)
{
    return vectors_check(argument_count > 1 ? arguments[1] : "tests", "regex_vectors.txt", judge_vector);
}
