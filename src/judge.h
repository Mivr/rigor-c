#ifndef RIGOR_JUDGE_H
#define RIGOR_JUDGE_H

#include "manifest.h"
#include "pyaccess.h"
#include "result.h"

struct judge_context {
    struct arena *arena;
    struct failure *failure;
    const struct manifest *manifest;
    struct gate_result *result;
    bool not_run;
};

bool judge_path(struct judge_context *context, const char *role, const char **path);
bool judge_read_json(struct judge_context *context, const char *path, struct json_value **document);
bool judge_read_toml(struct judge_context *context, const char *path, struct json_value **document);
bool judge_internal_error(struct judge_context *context, struct text message);
struct pyaccess judge_access(const struct judge_context *context);
struct json_value *judge_finding(struct judge_context *context, const char *rule, enum severity severity);

#endif
