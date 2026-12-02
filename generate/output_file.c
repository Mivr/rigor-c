#define _POSIX_C_SOURCE 200809L

#include "output_file.h"

#include "file_io.h"

#include <errno.h>
#include <fcntl.h>
#include <unistd.h>

bool output_file_write(struct arena *arena, const char *path, struct text contents, struct failure *failure)
{
    int descriptor = open(path, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0666);
    if (descriptor < 0) {
        return file_os_error(arena, errno, path, failure);
    }
    if (!file_write_all(descriptor, contents)) {
        int problem = errno;
        close(descriptor);
        return file_os_error(arena, problem, NULL, failure);
    }
    return close(descriptor) == 0 || file_os_error(arena, errno, NULL, failure);
}
