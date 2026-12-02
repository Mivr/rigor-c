#ifndef RIGOR_GRADE_POLICY_H
#define RIGOR_GRADE_POLICY_H

#include "judge.h"
#include "toml_read.h"

struct toml_wrap {
    struct text prefix;
    bool decode_errors_only;
};

bool grade_policy_load(struct judge_context *context, const char *path, size_t extra_frames, struct json_value **document);
bool grade_policy_toml(struct judge_context *context, const struct toml_wrap *wrap, struct toml_input input,
                       struct json_value **document);
struct text grade_policy_prefix(struct arena *arena, const char *where);

#endif
