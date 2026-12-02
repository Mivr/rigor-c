#define _POSIX_C_SOURCE 200809L

#include "scratch.h"

#include "file_io.h"
#include "paths.h"

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static const char name_pattern[] = "mutant-XXXXXX";

static bool is_usable(const char *directory)
{
    struct stat status;
    return directory != NULL && *directory != '\0' && stat(directory, &status) == 0 && S_ISDIR(status.st_mode) &&
           access(directory, W_OK | X_OK) == 0;
}

static const char *scratch_root(void)
{
    const char *const candidates[] = {getenv("TMPDIR"), getenv("TEMP"), getenv("TMP"), "/tmp", "/var/tmp", "/usr/tmp"};
    for (size_t i = 0; i < sizeof candidates / sizeof candidates[0]; i++) {
        if (is_usable(candidates[i])) {
            return candidates[i];
        }
    }
    return ".";
}

const char *scratch_path(struct arena *arena, struct text directory, const char *name)
{
    struct text path = path_join(arena, directory, text_of(name));
    return arena_copy(arena, path.bytes, path.length);
}

bool scratch_open(struct work work, struct text *directory)
{
    struct text base;
    if (!file_current_directory(work.arena, &base, work.failure)) {
        return false;
    }
    struct text root = path_absolute(work.arena, base, text_of(scratch_root()));
    struct text pattern = path_join(work.arena, root, text_of(name_pattern));
    char *made = arena_copy(work.arena, pattern.bytes, pattern.length);
    if (mkdtemp(made) == NULL) {
        return file_os_error(work.arena, errno, made, work.failure);
    }
    *directory = text_of(made);
    return true;
}

static int remove_tree(int parent, const char *name);

static int remove_entries(DIR *stream)
{
    int problem = 0;
    for (const struct dirent *entry = readdir(stream); entry != NULL && problem == 0; entry = readdir(stream)) {
        if (strcmp(entry->d_name, ".") != 0 && strcmp(entry->d_name, "..") != 0) {
            problem = remove_tree(dirfd(stream), entry->d_name);
        }
    }
    return problem;
}

static int unless_missing(int problem)
{
    return problem == ENOENT ? 0 : problem;
}

static int remove_directory(int parent, const char *name)
{
    int flags = O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC;
    int descriptor = openat(parent, name, flags);
    if (descriptor < 0 && errno == EACCES && fchmodat(parent, name, S_IRWXU, 0) == 0) {
        descriptor = openat(parent, name, flags);
    }
    DIR *stream = descriptor < 0 ? NULL : fdopendir(descriptor);
    if (stream == NULL) {
        return unless_missing(errno);
    }
    fchmod(descriptor, S_IRWXU);
    int problem = remove_entries(stream);
    closedir(stream);
    return problem != 0 || unlinkat(parent, name, AT_REMOVEDIR) == 0 ? problem : unless_missing(errno);
}

static int remove_tree(int parent, const char *name)
{
    if (unlinkat(parent, name, 0) == 0) {
        return 0;
    }
    return errno == ENOENT ? 0 : remove_directory(parent, name);
}

bool scratch_close(struct work work, struct text directory)
{
    const char *path = arena_copy(work.arena, directory.bytes, directory.length);
    int problem = remove_directory(AT_FDCWD, path);
    return problem == 0 || file_os_error(work.arena, problem, path, work.failure);
}
