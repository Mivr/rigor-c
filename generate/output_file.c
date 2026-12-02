#define _POSIX_C_SOURCE 200809L

#include "output_file.h"

#include "buffer.h"
#include "file_io.h"
#include "utf8.h"

#include <errno.h>
#include <fcntl.h>
#include <unistd.h>

static bool write_all(int descriptor, struct text contents)
{
    size_t written = 0;
    while (written < contents.length) {
        ssize_t count = write(descriptor, contents.bytes + written, contents.length - written);
        if (count < 0 && errno != EINTR) {
            return false;
        }
        written += count > 0 ? (size_t)count : 0;
    }
    return true;
}

bool output_file_write(struct arena *arena, const char *path, struct text contents, struct failure *failure)
{
    int descriptor = open(path, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0666);
    if (descriptor < 0) {
        return file_os_error(arena, errno, path, failure);
    }
    if (!write_all(descriptor, contents)) {
        int problem = errno;
        close(descriptor);
        return file_os_error(arena, problem, NULL, failure);
    }
    return close(descriptor) == 0 || file_os_error(arena, errno, NULL, failure);
}

static size_t count_unencodable(struct text contents, size_t start)
{
    size_t count = 0;
    while (start < contents.length && (contents.bytes[start] & 0x80) != 0) {
        size_t length = 1;
        utf8_decode(contents, start, &length);
        start += length;
        count++;
    }
    return count;
}

static void add_escape(struct buffer *message, unsigned long code_point)
{
    bool small = code_point <= 0xFF;
    bool large = code_point > 0xFFFF;
    buffer_add_string(message, small ? "\\x" : large ? "\\U" : "\\u");
    buffer_add_hex(message, code_point, small ? 2 : large ? 8 : 4);
}

static bool refuse_encoding(struct arena *arena, struct text contents, size_t start, struct failure *failure)
{
    size_t position = utf8_count_code_points(contents, start);
    size_t count = count_unencodable(contents, start);
    struct buffer message;
    buffer_start(&message, arena);
    buffer_add_string(&message, "'ascii' codec can't encode character");
    if (count == 1) {
        size_t length = 1;
        buffer_add_string(&message, " '");
        add_escape(&message, utf8_decode(contents, start, &length));
        buffer_add_byte(&message, '\'');
    }
    buffer_add_string(&message, count == 1 ? " in position " : "s in position ");
    buffer_add_unsigned(&message, position);
    if (count > 1) {
        buffer_add_byte(&message, '-');
        buffer_add_unsigned(&message, position + count - 1);
    }
    buffer_add_string(&message, ": ordinal not in range(128)");
    return failure_raise(failure, "UnicodeEncodeError", buffer_text(&message));
}

bool output_file_write_ascii(struct arena *arena, const char *path, struct text contents, struct failure *failure)
{
    size_t start = 0;
    while (start < contents.length && (contents.bytes[start] & 0x80) == 0) {
        start++;
    }
    if (start == contents.length) {
        return output_file_write(arena, path, contents, failure);
    }
    return output_file_write(arena, path, text_of(""), failure) && refuse_encoding(arena, contents, start, failure);
}
