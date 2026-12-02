#ifndef RIGOR_ORACLE_JUDGE_H
#define RIGOR_ORACLE_JUDGE_H

#include "judge.h"

struct oracle_inputs {
    const char *policy;
    const char *bundle;
    const char *normalise;
    const char *excluded;
    const char *results;
    size_t extra_frames;
};

bool oracle_report(struct judge_context *context, const struct oracle_inputs *inputs);
bool oracle_judge(struct judge_context *context);

#endif
