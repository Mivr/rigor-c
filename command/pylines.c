#include "pylines.h"

#include "buffer.h"
#include "utf8.h"

static void add_piece(struct buffer *pieces, struct text value, size_t start, size_t end)
{
    struct text piece = {value.bytes + start, end - start};
    buffer_add(pieces, (const char *)&piece, sizeof piece);
}

static struct line_list finished(struct buffer *pieces)
{
    union {
        char *bytes;
        struct text *items;
    } storage = {pieces->bytes};
    struct line_list list = {storage.items, pieces->length / sizeof *list.items};
    return list;
}

static bool ends_line(unsigned long code_point)
{
    return (code_point >= '\n' && code_point <= '\r') || (code_point >= 0x1C && code_point <= 0x1E) || code_point == 0x85 ||
           code_point == 0x2028 || code_point == 0x2029;
}

struct line_list pylines_split(struct arena *arena, struct text value)
{
    struct buffer pieces;
    buffer_start(&pieces, arena);
    size_t start = 0;
    size_t length = 1;
    for (size_t offset = 0; offset < value.length; offset += length) {
        unsigned long code_point = utf8_decode(value, offset, &length);
        if (!ends_line(code_point)) {
            continue;
        }
        add_piece(&pieces, value, start, offset);
        if (code_point == '\r' && offset + 1 < value.length && value.bytes[offset + 1] == '\n') {
            length = 2;
        }
        start = offset + length;
    }
    if (start < value.length) {
        add_piece(&pieces, value, start, value.length);
    }
    return finished(&pieces);
}

struct line_list pylines_words(struct arena *arena, struct text value)
{
    struct buffer pieces;
    buffer_start(&pieces, arena);
    size_t start = 0;
    size_t length = 1;
    for (size_t offset = 0; offset < value.length; offset += length) {
        if (utf8_is_python_space(utf8_decode(value, offset, &length))) {
            if (start < offset) {
                add_piece(&pieces, value, start, offset);
            }
            start = offset + length;
        }
    }
    if (start < value.length) {
        add_piece(&pieces, value, start, value.length);
    }
    return finished(&pieces);
}

bool pylines_is_blank(struct text value)
{
    size_t length = 1;
    for (size_t offset = 0; offset < value.length; offset += length) {
        if (!utf8_is_python_space(utf8_decode(value, offset, &length))) {
            return false;
        }
    }
    return true;
}
