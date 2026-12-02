#ifndef RIGOR_SIM_JUDGE_H
#define RIGOR_SIM_JUDGE_H

#include "judge.h"

struct sim_inputs {
    const char *policy;
    const char *facts;
    const char *results;
    const char *applicability;
    const char *spec;
    const char *salt;
    const char *salt_id;
    const char *regressions;
    const struct json_value *tier;
};

bool sim_report(struct judge_context *context, const struct sim_inputs *inputs);
bool sim_judge(struct judge_context *context);

#endif
