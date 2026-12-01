#define _POSIX_C_SOURCE 200809L

#include "file_io.h"

#include "buffer.h"
#include "pyrepr.h"

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

struct error_kind {
    int error_number;
    const char *kind;
};

static const struct error_kind error_kinds[] = {
    {ENOENT, "FileNotFoundError"}, {EACCES, "PermissionError"},   {EPERM, "PermissionError"},
    {EISDIR, "IsADirectoryError"}, {ENOTDIR, "NotADirectoryError"}, {EEXIST, "FileExistsError"},
};

bool file_os_error(struct arena *arena, int error_number, const char *path, struct failure *failure)
{
    const char *kind = "OSError";
    for (size_t i = 0; i < sizeof error_kinds / sizeof error_kinds[0]; i++) {
        if (error_kinds[i].error_number == error_number) {
            kind = error_kinds[i].kind;
        }
    }
    struct buffer message;
    buffer_start(&message, arena);
    buffer_add_string(&message, "[Errno ");
    buffer_add_signed(&message, error_number);
    buffer_add_string(&message, "] ");
    buffer_add_string(&message, strerror(error_number));
    buffer_add_string(&message, ": ");
    pyrepr_text(&message, text_of(path));
    return failure_raise(failure, kind, buffer_text(&message));
}

enum { READ_CHUNK = 1 << 16 };

static bool read_all(struct buffer *out, int descriptor)
{
    for (;;) {
        ssize_t count = read(descriptor, buffer_reserve(out, READ_CHUNK), READ_CHUNK);
        if (count < 0 && errno == EINTR) {
            continue;
        }
        if (count <= 0) {
            return count == 0;
        }
        buffer_commit(out, (size_t)count);
    }
}

bool file_read(struct arena *arena, const char *path, struct text *contents, struct failure *failure)
{
    int descriptor = open(path, O_RDONLY | O_CLOEXEC);
    if (descriptor < 0) {
        return file_os_error(arena, errno, path, failure);
    }
    struct stat status;
    int problem = fstat(descriptor, &status) != 0 ? errno : S_ISDIR(status.st_mode) ? EISDIR : 0;
    struct buffer out;
    buffer_start(&out, arena);
    buffer_add(&out, "", 0);
    if (problem == 0 && !read_all(&out, descriptor)) {
        problem = errno;
    }
    close(descriptor);
    if (problem != 0) {
        return file_os_error(arena, problem, path, failure);
    }
    *contents = buffer_text(&out);
    return true;
}

static char *temporary_template(struct arena *arena, const char *path)
{
    const char *slash = strrchr(path, '/');
    struct buffer name;
    buffer_start(&name, arena);
    if (slash != NULL) {
        buffer_add(&name, path, (size_t)(slash - path) + 1);
    }
    buffer_add_string(&name, ".rigor-XXXXXX");
    return name.bytes;
}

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

bool file_write_atomic(struct arena *arena, const char *path, struct text contents, struct failure *failure)
{
    char *temporary = temporary_template(arena, path);
    int descriptor = mkstemp(temporary);
    if (descriptor < 0) {
        return file_os_error(arena, errno, temporary, failure);
    }
    bool written = write_all(descriptor, contents) && fchmod(descriptor, 0644) == 0;
    int problem = written ? 0 : errno;
    if (close(descriptor) != 0 && problem == 0) {
        problem = errno;
    }
    if (problem == 0 && rename(temporary, path) != 0) {
        problem = errno;
    }
    if (problem != 0) {
        unlink(temporary);
        return file_os_error(arena, problem, path, failure);
    }
    return true;
}

bool file_remove_if_present(struct arena *arena, const char *path, struct failure *failure)
{
    if (unlink(path) == 0 || errno == ENOENT) {
        return true;
    }
    return file_os_error(arena, errno, path, failure);
}

bool file_is_regular(const char *path)
{
    struct stat status;
    return stat(path, &status) == 0 && S_ISREG(status.st_mode);
}

bool file_current_directory(struct arena *arena, struct text *directory, struct failure *failure)
{
    enum { PATH_CAPACITY = 4096 };
    char *bytes = arena_allocate(arena, PATH_CAPACITY);
    if (getcwd(bytes, PATH_CAPACITY) == NULL) {
        return file_os_error(arena, errno, ".", failure);
    }
    *directory = text_of(bytes);
    return true;
}
