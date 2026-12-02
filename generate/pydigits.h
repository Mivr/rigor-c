#ifndef RIGOR_PYDIGITS_H
#define RIGOR_PYDIGITS_H

#include "json.h"

struct json_value *pydigits_add(struct arena *arena, const struct json_value *left, const struct json_value *right);

#endif
