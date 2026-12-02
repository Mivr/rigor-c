#ifndef RIGOR_GRADE_RUN_H
#define RIGOR_GRADE_RUN_H

#include "grade.h"

void grade_run_prepare(struct grade *grade);
bool grade_run_gates(struct grade *grade, bool *is_stopped);

#endif
