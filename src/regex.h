#ifndef RIGOR_REGEX_H
#define RIGOR_REGEX_H

#include "arena.h"
#include "text.h"

struct regex_node;

struct regex {
    const struct regex_node *root;
};

bool regex_compile(struct arena *arena, const char *pattern, struct regex *regex);
bool regex_fullmatch(const struct regex *regex, struct text input);
bool regex_match(const struct regex *regex, struct text input);
bool regex_matches(struct arena *arena, const char *pattern, struct text input);

#endif
