#ifndef RIGOR_PYORDER_H
#define RIGOR_PYORDER_H

#include "pyaccess.h"

bool pyorder_less(struct pyaccess access, const struct json_value *left, const struct json_value *right, bool *less);
bool pyorder_sort(struct pyaccess access, const struct json_value **items, size_t count);

#endif
