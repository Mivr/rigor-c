#ifndef RIGOR_GITFACTS_H
#define RIGOR_GITFACTS_H

#include "failure.h"
#include "json.h"

struct git_change {
    struct json_value *old_mode;
    struct json_value *new_mode;
    struct json_value *status;
    struct text path;
};

struct git_tree_entry {
    struct json_value *mode;
    struct text path;
};

struct gitfacts {
    struct json_value *document;
    struct git_change *changed;
    size_t changed_count;
    struct git_tree_entry *tree;
    size_t tree_count;
};

bool gitfacts_load(struct arena *arena, const char *directory, struct gitfacts *facts, struct failure *failure);

#endif
