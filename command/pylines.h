#ifndef RIGOR_PYLINES_H
#define RIGOR_PYLINES_H

#include "arena.h"
#include "text.h"

struct line_list {
    struct text *items;
    size_t count;
};

struct line_list pylines_split(struct arena *arena, struct text value);
struct line_list pylines_words(struct arena *arena, struct text value);
bool pylines_is_blank(struct text value);

#endif
