#define _POSIX_C_SOURCE 200809L

#include "output_file.h"

#include "encode_error.h"
#include "file_io.h"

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

static const struct codec ascii = {"ascii", 128};

bool output_file_write_ascii(struct arena *arena, const char *path, struct text contents, struct failure *failure)
{
    size_t start = 0;
    while (start < contents.length && (contents.bytes[start] & 0x80) == 0) {
        start++;
    }
    if (start == contents.length) {
        return output_file_write(arena, path, contents, failure);
    }
    return output_file_write(arena, path, text_of(""), failure) && encode_error_refuse(arena, ascii, contents, failure);
}
