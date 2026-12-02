#include "toolchain.h"

bool toolchain_gate_run(const struct grading *grading, struct gate_result *result)
{
    struct arena *arena = grading->arena;
    result_start(arena, result, text_of("toolchain"));
    if (grading->options.uncached) {
        return grading_refuse(grading, "--uncached is not written yet: the toolchain trees are not verified", text_of(""));
    }
    json_put_literal(arena, result_add_finding(arena, result, "toolchain-not-verified", SEVERITY_INFO), "reason", json_literal(arena, "cached grade"));
    json_put_literal(arena, result->metadata, "verified", json_boolean(arena, false));
    return true;
}
