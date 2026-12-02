#include "pylines.h"

#include "buffer.h"
#include "file_io.h"
#include "utf8.h"

#include <string.h>

static bool is_line_end(unsigned long code_point)
{
    return (code_point >= '\n' && code_point <= '\r') || (code_point >= 0x1C && code_point <= 0x1E) || code_point == 0x85 ||
           code_point == 0x2028 || code_point == 0x2029;
}

bool pylines_next(struct text *rest, struct text *line)
{
    if (rest->length == 0) {
        return false;
    }
    size_t offset = 0;
    size_t length = 0;
    unsigned long code_point = 0;
    while (offset < rest->length) {
        code_point = utf8_decode(*rest, offset, &length);
        if (is_line_end(code_point)) {
            break;
        }
        offset += length;
        length = 0;
    }
    bool is_pair = code_point == '\r' && offset + 1 < rest->length && rest->bytes[offset + 1] == '\n';
    *line = (struct text){rest->bytes, offset};
    size_t used = offset + length + (is_pair ? 1 : 0);
    *rest = (struct text){rest->bytes + used, rest->length - used};
    return true;
}

size_t pylines_count(struct text input)
{
    struct text line;
    size_t count = 0;
    while (pylines_next(&input, &line)) {
        count++;
    }
    return count;
}

static size_t span_of_words(struct text input, bool spaces)
{
    size_t offset = 0;
    while (offset < input.length) {
        size_t length = 1;
        if (utf8_is_python_space(utf8_decode(input, offset, &length)) != spaces) {
            break;
        }
        offset += length;
    }
    return offset;
}

bool pylines_next_word(struct text *rest, struct text *word)
{
    size_t spaces = span_of_words(*rest, true);
    *rest = (struct text){rest->bytes + spaces, rest->length - spaces};
    size_t length = span_of_words(*rest, false);
    *word = (struct text){rest->bytes, length};
    *rest = (struct text){rest->bytes + length, rest->length - length};
    return length > 0;
}

bool pylines_is_blank(struct text line)
{
    return span_of_words(line, true) == line.length;
}

static struct text with_plain_newlines(struct arena *arena, struct text input)
{
    struct buffer out;
    buffer_start(&out, arena);
    for (size_t i = 0; i < input.length; i++) {
        if (input.bytes[i] != '\r') {
            buffer_add_byte(&out, input.bytes[i]);
        } else if (i + 1 == input.length || input.bytes[i + 1] != '\n') {
            buffer_add_byte(&out, '\n');
        }
    }
    return buffer_text(&out);
}

bool pylines_read_text(struct arena *arena, const char *path, struct text *contents, struct failure *failure)
{
    struct text raw;
    if (!file_read(arena, path, &raw, failure) || !utf8_require_valid(arena, raw, failure)) {
        return false;
    }
    *contents = raw.length > 0 && memchr(raw.bytes, '\r', raw.length) != NULL ? with_plain_newlines(arena, raw) : raw;
    return true;
}
