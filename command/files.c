#define _POSIX_C_SOURCE 200809L

#include "files.h"

#include "buffer.h"
#include "directory.h"
#include "native_text.h"
#include "pyrepr.h"

#include <errno.h>
#include <fcntl.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

enum { DIRECTORY_MODE = 0777, FILE_MODE = 0666, READ_ONLY_MODE = 0444 };

bool files_make_directory(struct arena *arena, const char *path, struct failure *failure)
{
    return mkdir(path, DIRECTORY_MODE) == 0 || file_os_error(arena, errno, path, failure);
}

static const char *without_last_slashes(struct arena *arena, const char *path)
{
    size_t length = strlen(path);
    return length > 0 && path[length - 1] == '/' ? path_parent(arena, path) : path;
}

static bool is_missing(const char *path)
{
    struct stat status;
    return path[0] != '\0' && stat(path, &status) != 0;
}

static bool make_missing(struct arena *arena, const char *path, bool may_exist, struct failure *failure)
{
    return mkdir(path, DIRECTORY_MODE) == 0 || (may_exist && directory_exists(path)) ||
           file_os_error(arena, errno, path, failure);
}

struct missing_path {
    const char *path;
    struct missing_path *below;
};

static struct missing_path *missing_parents(struct arena *arena, const char *path)
{
    struct missing_path *first = NULL;
    const char *parent = path_parent(arena, without_last_slashes(arena, path));
    while (is_missing(parent)) {
        struct missing_path *entry = arena_allocate(arena, sizeof *entry);
        entry->path = parent;
        entry->below = first;
        first = entry;
        parent = path_parent(arena, without_last_slashes(arena, parent));
    }
    return first;
}

static bool ends_in_dot(const char *path)
{
    size_t length = strlen(path);
    return length > 1 && path[length - 1] == '.' && path[length - 2] == '/';
}

bool files_make_directories(struct arena *arena, const char *path, bool may_exist, struct failure *failure)
{
    const struct missing_path *missing = missing_parents(arena, path);
    for (const struct missing_path *entry = missing; entry != NULL; entry = entry->below) {
        struct failure problem;
        failure_clear(&problem);
        if (!ends_in_dot(entry->path) && !make_missing(arena, entry->path, may_exist, &problem) &&
            strcmp(problem.kind, "FileExistsError") != 0) {
            return failure_raise(failure, problem.kind, problem.message);
        }
    }
    return (missing != NULL && ends_in_dot(path)) || make_missing(arena, path, may_exist, failure);
}

static int write_all(int descriptor, struct text contents)
{
    size_t written = 0;
    while (written < contents.length) {
        ssize_t count = write(descriptor, contents.bytes + written, contents.length - written);
        if (count < 0 && errno != EINTR) {
            return errno;
        }
        written += count > 0 ? (size_t)count : 0;
    }
    return 0;
}

bool files_create(struct arena *arena, const char *path, struct text contents, struct failure *failure)
{
    int descriptor = open(path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, FILE_MODE);
    if (descriptor < 0) {
        return file_os_error(arena, errno, path, failure);
    }
    int problem = write_all(descriptor, contents);
    if (close(descriptor) != 0 && problem == 0) {
        problem = errno;
    }
    return problem == 0 || file_os_error(arena, problem, NULL, failure);
}

bool files_make_read_only(struct arena *arena, const char *path, struct failure *failure)
{
    return chmod(path, READ_ONLY_MODE) == 0 || file_os_error(arena, errno, path, failure);
}

bool files_failed_as_bytes(struct arena *arena, const char *path, struct failure *failure)
{
    struct buffer shown;
    buffer_start(&shown, arena);
    pyrepr_text(&shown, native_text_decode(arena, path));
    if (text_ends_with(failure->message, buffer_text(&shown))) {
        struct buffer message;
        buffer_start(&message, arena);
        buffer_add(&message, failure->message.bytes, failure->message.length - shown.length);
        pyrepr_bytes(&message, text_of(path));
        failure->message = buffer_text(&message);
    }
    return false;
}

char *files_with_suffix(struct arena *arena, const char *path, const char *suffix)
{
    struct buffer out;
    buffer_start(&out, arena);
    buffer_add_string(&out, path);
    buffer_add_string(&out, suffix);
    return out.bytes;
}
