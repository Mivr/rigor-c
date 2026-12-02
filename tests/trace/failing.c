#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

union function {
    void *found;
    int (*look)(const char *, struct stat *);
};

static const char *part = NULL;
static const char *report = NULL;
static long wanted = 0;
static long count = 0;

__attribute__((constructor)) static void read_request(void)
{
    const char *number = getenv("FAIL_LOOK");
    part = getenv("FAIL_PART");
    report = getenv("FAIL_REPORT");
    wanted = number == NULL ? 0 : strtol(number, NULL, 10);
    if (wanted <= 0 || part == NULL || report == NULL) {
        abort();
    }
    part = strdup(part);
    report = strdup(report);
}

static void tell(const char *path)
{
    int descriptor = open(report, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    size_t length = strlen(path);
    if (descriptor < 0 || write(descriptor, path, length) != (ssize_t)length) {
        abort();
    }
    close(descriptor);
}

static int look(const char *name, const char *path, struct stat *status)
{
    union function function = {.found = dlsym(RTLD_NEXT, name)};
    if (function.found == NULL) {
        abort();
    }
    if (strstr(path, part) == NULL || ++count != wanted) {
        return function.look(path, status);
    }
    tell(path);
    errno = EIO;
    return -1;
}

int stat(const char *restrict path, struct stat *restrict status)
{
    return look("stat", path, status);
}

int lstat(const char *restrict path, struct stat *restrict status)
{
    return look("lstat", path, status);
}
