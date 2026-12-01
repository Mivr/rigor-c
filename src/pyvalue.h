#ifndef RIGOR_PYVALUE_H
#define RIGOR_PYVALUE_H

#include "pyaccess.h"

bool pyvalue_is_number(const struct json_value *value);
bool pyvalue_equal(const struct json_value *left, const struct json_value *right);
bool pyvalue_less(struct pyaccess access, const struct json_value *left, const struct json_value *right, bool *less);
bool pyvalue_sort(struct pyaccess access, struct json_value **items, size_t count);

#endif
