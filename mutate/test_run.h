#ifndef RIGOR_TEST_RUN_H
#define RIGOR_TEST_RUN_H

#include "json.h"
#include "work.h"

extern const double test_run_longest;

struct test_run {
    const struct list *command;
    double limit;
    double wall;
};

bool test_run(struct work work, struct test_run *run, struct json_value **record);
double test_run_adaptive_limit(double wall, bool timed_out);

#endif
