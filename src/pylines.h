#ifndef RIGOR_PYLINES_H
#define RIGOR_PYLINES_H

#include "arena.h"
#include "failure.h"

bool pylines_next(struct text *rest, struct text *line);
size_t pylines_count(struct text input);
bool pylines_next_word(struct text *rest, struct text *word);
bool pylines_is_blank(struct text line);
bool pylines_read_text(struct arena *arena, const char *path, struct text *contents, struct failure *failure);

#endif
