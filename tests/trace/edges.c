#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

enum
{
    EDGE_LIMIT = 1 << 20,
    NAME_LIMIT = 4096
};

static uint8_t outside[EDGE_LIMIT];
static uint8_t *reached = outside;
static uint32_t edge_count;

void __sanitizer_cov_trace_pc_guard_init(uint32_t *start, uint32_t *stop);
void __sanitizer_cov_trace_pc_guard(uint32_t *guard);

static void name_file(char *name, size_t size)
{
    char directory[NAME_LIMIT / 2];
    char program[NAME_LIMIT / 4];
    ssize_t length = readlink("/proc/self/exe", program, sizeof program - 1);
    program[length > 0 ? length : 0] = '\0';
    if (getcwd(directory, sizeof directory) == NULL)
    {
        directory[0] = '\0';
    }
    for (char *slash = strchr(directory, '/'); slash != NULL; slash = strchr(slash, '/'))
    {
        *slash = '%';
    }
    const char *base = strrchr(program, '/');
    (void)snprintf(name, size, "%s.edges/%s.%s.%ld", program, directory, base == NULL ? "" : base + 1, (long)getpid());
}

static void open_file(void)
{
    char name[NAME_LIMIT];
    name_file(name, sizeof name);
    int file = open(name, O_RDWR | O_CREAT | O_CLOEXEC, 0600);
    if (file < 0)
    {
        return;
    }
    void *shared = MAP_FAILED;
    if (ftruncate(file, EDGE_LIMIT) == 0)
    {
        shared = mmap(NULL, EDGE_LIMIT, PROT_READ | PROT_WRITE, MAP_SHARED, file, 0);
    }
    if (shared != MAP_FAILED)
    {
        reached = shared;
    }
    (void)close(file);
}

void __sanitizer_cov_trace_pc_guard_init(uint32_t *start, uint32_t *stop)
{
    if (start == stop || *start != 0)
    {
        return;
    }
    if (reached == outside)
    {
        open_file();
    }
    for (uint32_t *guard = start; guard < stop && edge_count < EDGE_LIMIT - 1; guard++)
    {
        edge_count++;
        *guard = edge_count;
    }
}

void __sanitizer_cov_trace_pc_guard(uint32_t *guard)
{
    if (reached[*guard] < UINT8_MAX)
    {
        reached[*guard]++;
    }
}
