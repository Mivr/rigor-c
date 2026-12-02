#ifndef RIGOR_MUTANTS_FINDINGS_H
#define RIGOR_MUTANTS_FINDINGS_H

#include "mutants_verdict.h"

void module_blindness(struct module_run *run);
void module_skipped(struct module_run *run, const struct json_value *product_cell);
void module_hidden(struct module_run *run);
void module_function_kinds(struct module_run *run);
struct json_value *module_summary(struct module_run *run, struct json_value *perf);

#endif
