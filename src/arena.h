#ifndef RIGOR_ARENA_H
#define RIGOR_ARENA_H

#include <stddef.h>

struct arena_block;

struct arena {
    struct arena_block *newest;
};

void arena_open(struct arena *arena);
void arena_close(struct arena *arena);
void *arena_allocate(struct arena *arena, size_t size);
char *arena_copy(struct arena *arena, const char *bytes, size_t length);

#endif
