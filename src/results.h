#ifndef RIGOR_RESULTS_H
#define RIGOR_RESULTS_H

#include "failure.h"
#include "json.h"
#include "regex.h"

struct test_record {
    struct text test_id;
    struct text status;
    const struct json_value *reason;
};

struct test_records {
    struct test_record *items;
    size_t count;
};

bool results_parse_directory(struct arena *arena, const char *directory, struct test_records *records, struct failure *failure);
bool results_test_id(const struct regex *pattern, const struct json_value *value);
bool results_compile_test_id(struct arena *arena, struct regex *pattern);

#endif
