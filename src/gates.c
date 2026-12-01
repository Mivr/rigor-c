#include "gates.h"

#include <string.h>

static const struct gate_spec all_gates[] = {
    {"applicability", NULL, 0, NULL},
    {"buckfiles", NULL, 0, NULL},
    {"build", NULL, 0, NULL},
    {"contract", NULL, 0, NULL},
    {"decoupling", NULL, 0, NULL},
    {"fuzz", NULL, 0, NULL},
    {"layering", NULL, 0, NULL},
    {"mode-divergence", NULL, 0, NULL},
    {"mutants", NULL, 0, NULL},
    {"mutants-witness", NULL, 0, NULL},
    {"oracle", NULL, 0, NULL},
    {"perf", NULL, 0, NULL},
    {"semantic-suppressions", NULL, 0, NULL},
    {"sim", NULL, 0, NULL},
    {"structure", NULL, 0, NULL},
    {"suppressions", NULL, 0, NULL},
    {"symbols", NULL, 0, NULL},
    {"tests-msan", NULL, 0, NULL},
    {"tests-release", NULL, 0, NULL},
    {"tests-san", NULL, 0, NULL},
    {"tests-stub", NULL, 0, NULL},
    {"tests-tsan", NULL, 0, NULL},
    {"witness-tests", NULL, 0, NULL},
};

size_t gate_count(void)
{
    return sizeof all_gates / sizeof all_gates[0];
}

const struct gate_spec *gate_at(size_t index)
{
    return index < gate_count() ? &all_gates[index] : NULL;
}

const struct gate_spec *gate_find(const char *name)
{
    for (size_t i = 0; i < gate_count(); i++) {
        if (strcmp(all_gates[i].name, name) == 0) {
            return &all_gates[i];
        }
    }
    return NULL;
}

bool gate_is_implemented(const struct gate_spec *gate)
{
    return gate->judge != NULL;
}
