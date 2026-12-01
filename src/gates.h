#ifndef RIGOR_GATES_H
#define RIGOR_GATES_H

#include <stdbool.h>
#include <stddef.h>

enum role_kind { ROLE_REQUIRED, ROLE_OPTIONAL };

struct role_spec {
    const char *name;
    enum role_kind kind;
};

struct judge_context;

typedef bool judge_function(struct judge_context *context);

struct gate_spec {
    const char *name;
    const struct role_spec *roles;
    size_t role_count;
    judge_function *judge;
};

const struct gate_spec *gate_find(const char *name);
size_t gate_count(void);
const struct gate_spec *gate_at(size_t index);
bool gate_is_implemented(const struct gate_spec *gate);

#endif
