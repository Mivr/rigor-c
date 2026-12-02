#ifndef RIGOR_STRUCTURE_DECIDE_H
#define RIGOR_STRUCTURE_DECIDE_H

#include "structure_model.h"
#include "text_set.h"

void structure_platform_findings(struct structure_model *model);
void structure_fact_findings(struct structure_model *model, const struct text_set *allow_unions);
void structure_name_findings(struct structure_model *model);
void structure_integer_findings(struct structure_model *model);
bool structure_decide(struct structure_model *model, const struct structure_set *set, const struct text_set *listed,
                      const struct text_set *allow_unions);

#endif
