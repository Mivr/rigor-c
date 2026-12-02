#ifndef RIGOR_REFUSAL_H
#define RIGOR_REFUSAL_H

#include "buffer.h"
#include "failure.h"

bool refusal_raise(struct arena *arena, struct failure *failure, struct text before, const char *after);
int refusal_report(struct arena *arena, const struct failure *failure);

#endif
