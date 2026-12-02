#include "native_text.h"

#include "utf8.h"

#include <stdio.h>
#include <string.h>

enum { SURROGATE_ESCAPE_BASE = 0xDC00, FIRST_SURROGATE = 0xD800, LAST_SURROGATE = 0xDFFF, SURROGATE_LEAD = 0xED, UTF8_CAPACITY = 4 };

struct text native_text_decode(struct arena *arena, const char *native)
{
    struct text input = text_of(native);
    struct utf8_problem problem;
    if (!utf8_find_problem(input, &problem)) {
        return input;
    }
    struct buffer out;
    buffer_start(&out, arena);
    for (size_t offset = 0; offset < input.length;) {
        size_t length = utf8_valid_length(input, offset);
        if (length == 0) {
            char encoded[UTF8_CAPACITY];
            unsigned char byte = (unsigned char)input.bytes[offset];
            buffer_add(&out, encoded, utf8_encode(SURROGATE_ESCAPE_BASE + (unsigned long)byte, encoded));
            offset++;
        } else {
            buffer_add(&out, input.bytes + offset, length);
            offset += length;
        }
    }
    return buffer_text(&out);
}

static bool is_surrogate(unsigned long code_point)
{
    return code_point >= FIRST_SURROGATE && code_point <= LAST_SURROGATE;
}

void native_text_print_error(struct arena *arena, struct text line)
{
    if (line.length == 0 || memchr(line.bytes, SURROGATE_LEAD, line.length) == NULL) {
        fwrite(line.bytes, 1, line.length, stderr);
        return;
    }
    struct buffer out;
    buffer_start(&out, arena);
    for (size_t offset = 0; offset < line.length;) {
        size_t length = 1;
        unsigned long code_point = utf8_decode(line, offset, &length);
        if (is_surrogate(code_point)) {
            buffer_add_string(&out, "\\u");
            buffer_add_hex(&out, code_point, 4);
        } else {
            buffer_add(&out, line.bytes + offset, length);
        }
        offset += length;
    }
    fwrite(buffer_text(&out).bytes, 1, out.length, stderr);
}
