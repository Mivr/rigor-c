#ifndef RIGOR_APPROVALS_H
#define RIGOR_APPROVALS_H

#include "judge.h"

struct approval {
    struct json_value *fields[5];
};

struct approval_set {
    struct approval *valid;
    size_t count;
    const struct json_value *problems;
    const struct approval **sorted;
    size_t sorted_count;
};

struct approval_stems {
    struct json_value **items;
    size_t count;
    size_t capacity;
};

bool approvals_load_resolved(struct judge_context *context, const char *path, struct approval_set *set);
const struct approval *approvals_covering(const struct approval_set *set, const char *kind, struct text scope);
bool approvals_use(struct judge_context *context, struct approval_stems *used, const struct approval *approval);
bool approvals_sorted_stems(struct judge_context *context, const struct approval_stems *used, struct json_value **list);

#endif
