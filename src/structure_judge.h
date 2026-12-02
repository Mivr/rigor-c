#ifndef RIGOR_STRUCTURE_JUDGE_H
#define RIGOR_STRUCTURE_JUDGE_H

#include "judge.h"
#include "text_set.h"

struct structure_labels {
    struct json_value **items;
    size_t count;
};

bool structure_judge(struct judge_context *context);
bool structure_grade_policy(struct judge_context *context, struct text_set *listed, struct text_set *allow);
bool structure_generated_policy(struct judge_context *context, const struct structure_labels *built, const struct text_set *allow,
                                struct text_set *listed);
bool structure_header_findings(struct judge_context *context, const struct json_value *plan);

#endif
