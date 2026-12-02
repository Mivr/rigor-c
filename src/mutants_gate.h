#ifndef RIGOR_MUTANTS_GATE_H
#define RIGOR_MUTANTS_GATE_H

#include "judge.h"
#include "mutants_plan.h"

struct gate_inputs {
    const struct json_value *plan;
    const struct json_value *built;
    const struct planned_modules *modules;
    const struct text_set *head_kind;
    bool witness;
};

struct gate_answer {
    struct json_value *findings;
    struct json_value *summaries;
    struct json_value *used;
    struct json_value *used_by_kind;
};

bool mutants_module_at(struct judge_context *context, const struct planned_modules *modules, const struct json_value *index,
                       const struct planned_module **module);
bool mutants_built_policy(struct judge_context *context, const struct gate_inputs *inputs, struct planned_modules *built);
bool mutants_judge_modules(struct judge_context *context, const struct gate_inputs *inputs, struct gate_answer *answer);

#endif
