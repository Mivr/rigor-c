#define _POSIX_C_SOURCE 200809L

#include "gate_files.h"

#include "directory.h"

#include <errno.h>
#include <string.h>
#include <unistd.h>

static const char program_link[] = "/proc/self/exe";

bool gate_files_path(struct signing signing, const char *name, const char **path)
{
    enum { PROGRAM_CAPACITY = 4096 };
    char *program = arena_allocate(signing.arena, PROGRAM_CAPACITY);
    ssize_t length = readlink(program_link, program, PROGRAM_CAPACITY);
    if (length < 0 || length == PROGRAM_CAPACITY) {
        return file_os_error(signing.arena, length < 0 ? errno : ENAMETOOLONG, program_link, signing.failure);
    }
    program[length] = '\0';
    *path = directory_join(signing.arena, path_parent(signing.arena, program), text_of(name));
    return true;
}
