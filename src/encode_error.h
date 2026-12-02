#ifndef RIGOR_ENCODE_ERROR_H
#define RIGOR_ENCODE_ERROR_H

#include "failure.h"

struct arena;

struct encode_problem {
    const char *codec;
    const char *reason;
    size_t start;
    size_t end;
};

bool encode_error_raise(struct arena *arena, struct text text, struct encode_problem problem, struct failure *failure);

#endif
