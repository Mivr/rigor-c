#ifndef RIGOR_LAYERING_H
#define RIGOR_LAYERING_H

#include "failure.h"
#include "json.h"
#include "regex.h"
#include "text_set.h"

struct text_list {
    struct text *items;
    size_t count;
};

struct layer {
    struct text name;
    struct text_list modules;
};

struct layer_edge {
    struct text source;
    struct text target;
    struct text kind;
    struct text_set symbols;
};

struct architecture {
    struct layer *layers;
    size_t layer_count;
    struct text_list testkit;
    struct text_list composition;
    struct layer_edge *edges;
    size_t edge_count;
};

struct layering_reader {
    struct arena *arena;
    struct failure *failure;
    struct regex pattern;
    struct regex layer_name;
    struct regex label;
    struct regex symbol;
    struct architecture *architecture;
};

bool layering_load(struct arena *arena, const char *path, struct architecture *architecture, struct failure *failure);
bool layering_fail(const struct layering_reader *reader, struct text why);
bool layering_parse_edges(const struct layering_reader *reader, const struct json_value *document);
bool layering_matches(struct text pattern, struct text label);
bool layering_any(const struct text_list *patterns, struct text label);
size_t layering_rank(const struct architecture *architecture, struct text layer);
bool layering_is_layer(const struct architecture *architecture, struct text name);

#endif
