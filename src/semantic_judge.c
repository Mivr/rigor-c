#include "semantic_judge.h"

#include "semantic_unit.h"
#include "third_party.h"

static bool target_findings(struct judge_context *context, const struct facts *item, const struct policy *policy, long long *units)
{
    struct unit_scope *scope = arena_allocate(context->arena, sizeof *scope);
    struct unit_scope first = {context, item, NULL, policy_module_find(policy, item->label), policy};
    *scope = first;
    for (size_t j = 0; j < item->unit_count; j++) {
        scope->unit = &item->units[j];
        *units += 1;
        if (!semantic_unit_findings(scope)) {
            return false;
        }
    }
    return true;
}

struct semantic_inputs {
    struct facts_set facts;
    struct policy policy;
    struct third_party third;
    struct facts_split split;
    const char *facts_path;
    const char *policy_path;
    const char *third_path;
};

static bool load_inputs(struct judge_context *context, struct semantic_inputs *inputs)
{
    struct arena *arena = context->arena;
    return judge_path(context, "facts", &inputs->facts_path) &&
           facts_load_directory(arena, inputs->facts_path, &inputs->facts, context->failure) &&
           judge_path(context, "policy", &inputs->policy_path) &&
           policy_load(arena, inputs->policy_path, &inputs->policy, context->failure) &&
           judge_path(context, "third_party", &inputs->third_path) &&
           third_party_load(arena, inputs->third_path, &inputs->third, context->failure);
}

bool semantic_judge(struct judge_context *context)
{
    struct semantic_inputs *inputs = arena_allocate(context->arena, sizeof *inputs);
    if (!load_inputs(context, inputs)) {
        return false;
    }
    third_party_split(context, &inputs->facts, &inputs->third, &inputs->split);
    long long *units = arena_allocate(context->arena, sizeof *units);
    *units = 0;
    for (size_t i = 0; i < inputs->split.products.count; i++) {
        if (!target_findings(context, inputs->split.products.items[i], &inputs->policy, units)) {
            return false;
        }
    }
    struct json_value *metadata = context->result->metadata;
    json_put_literal(context->arena, metadata, "targets", json_integer(context->arena, (long long)inputs->split.products.count));
    json_put_literal(context->arena, metadata, "units", json_integer(context->arena, *units));
    return true;
}
