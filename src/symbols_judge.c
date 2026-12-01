#include "symbols_judge.h"

#include "buffer.h"
#include "pycheck.h"
#include "pyrepr.h"
#include "symbols.h"

struct symbols_inputs {
    struct facts_set facts;
    struct policy policy;
    struct text_set libc;
    struct text_set android;
    bool has_android;
    struct third_party third;
    struct facts_split split;
    struct text_set reserved;
    struct text_set reserved_android;
    const char *paths[6];
};

static bool load_android(struct judge_context *context, struct symbols_inputs *inputs)
{
    const struct json_value *android = json_get_literal(context->manifest->inputs, "libc_android");
    inputs->has_android = android != NULL && android->kind == JSON_STRING;
    if (!inputs->has_android) {
        return true;
    }
    return judge_path(context, "libc_android", &inputs->paths[3]) &&
           facts_load_symbol_list(context->arena, inputs->paths[3], &inputs->android, context->failure);
}

static bool load_inputs(struct judge_context *context, struct symbols_inputs *inputs)
{
    struct arena *arena = context->arena;
    return judge_path(context, "facts", &inputs->paths[0]) &&
           facts_load_directory(arena, inputs->paths[0], &inputs->facts, context->failure) &&
           judge_path(context, "policy", &inputs->paths[1]) &&
           policy_load(arena, inputs->paths[1], &inputs->policy, context->failure) && judge_path(context, "libc", &inputs->paths[2]) &&
           facts_load_symbol_list(arena, inputs->paths[2], &inputs->libc, context->failure) && load_android(context, inputs) &&
           judge_path(context, "third_party", &inputs->paths[4]) &&
           third_party_load(arena, inputs->paths[4], &inputs->third, context->failure);
}

static bool policy_problem(struct judge_context *context, struct text label, const char *why, const struct text_set *outside)
{
    struct buffer message;
    buffer_start(&message, context->arena);
    buffer_add_string(&message, outside != NULL ? "policy: module " : "policy: ");
    buffer_add_text(&message, label);
    buffer_add_string(&message, why);
    if (outside != NULL) {
        pycheck_texts(&message, outside->items, outside->count);
    }
    return judge_internal_error(context, buffer_text(&message));
}

static bool check_policy(struct judge_context *context, const struct symbols_inputs *inputs)
{
    for (size_t i = 0; i < inputs->policy.module_count; i++) {
        const struct policy_module *module = &inputs->policy.modules[i];
        struct text_set outside = text_set_minus(context->arena, &module->third_party, &inputs->third.trusted);
        if (outside.count > 0) {
            return policy_problem(context, module->label, " permits third-party labels the gate does not allow: ", &outside);
        }
        if (text_set_has(&inputs->third.trusted, module->label)) {
            return policy_problem(context, module->label, " is a trusted third-party library, not a module", NULL);
        }
    }
    return true;
}

static void coverage_findings(struct judge_context *context, const struct symbols_inputs *inputs)
{
    const struct facts_list *products = &inputs->split.products;
    for (size_t i = 0; i < products->count; i++) {
        struct text label = products->items[i]->label;
        if (!text_set_has(&inputs->policy.trusted, label) && policy_module_find(&inputs->policy, label) == NULL) {
            symbols_finding(context, "module-not-in-policy", label);
        }
    }
    for (size_t i = 0; i < inputs->policy.module_count; i++) {
        if (facts_list_find(products, inputs->policy.modules[i].label) == NULL) {
            symbols_finding(context, "policy-module-without-facts", inputs->policy.modules[i].label);
        }
    }
    for (size_t i = 0; i < inputs->policy.trusted.count; i++) {
        if (facts_list_find(products, inputs->policy.trusted.items[i]) == NULL) {
            symbols_finding(context, "trusted-module-without-facts", inputs->policy.trusted.items[i]);
        }
    }
}

static void obsolete_findings(struct judge_context *context, const struct policy *policy)
{
    for (size_t i = 0; i < policy->obsolete.count; i++) {
        struct json_value *finding = judge_finding(context, "policy-level-key", SEVERITY_ERROR);
        struct buffer value;
        buffer_start(&value, context->arena);
        pyrepr_value(&value, policy->obsolete.items[i].value);
        json_put_literal(context->arena, finding, "module", json_string(context->arena, policy->obsolete.items[i].label));
        json_put_literal(context->arena, finding, "value", json_string(context->arena, buffer_text(&value)));
    }
}

struct label_walk {
    struct text *stack;
    size_t depth;
    struct text *seen;
    size_t seen_count;
};

static bool walk_seen(struct label_walk *walk, struct text label)
{
    for (size_t i = 0; i < walk->seen_count; i++) {
        if (text_equal(walk->seen[i], label)) {
            return true;
        }
    }
    walk->seen[walk->seen_count++] = label;
    return false;
}

static void push_deps(struct arena *arena, struct label_walk *walk, const struct text_set *deps)
{
    struct text *grown = arena_allocate(arena, (walk->depth + deps->count + 1) * sizeof *grown);
    for (size_t i = 0; i < walk->depth; i++) {
        grown[i] = walk->stack[i];
    }
    for (size_t i = 0; i < deps->count; i++) {
        grown[walk->depth + i] = deps->items[i];
    }
    walk->stack = grown;
    walk->depth += deps->count;
}

static size_t walk_capacity(const struct symbols_inputs *inputs)
{
    size_t total = 1;
    for (size_t i = 0; i < inputs->split.products.count; i++) {
        total += inputs->split.products.items[i]->deps.count;
    }
    return total;
}

static struct text_set test_only_hits(struct judge_context *context, const struct symbols_inputs *inputs, const struct facts *item)
{
    struct label_walk walk = {NULL, 0, NULL, 0};
    size_t total = walk_capacity(inputs);
    walk.seen = arena_allocate(context->arena, total * sizeof *walk.seen);
    struct text *hits = arena_allocate(context->arena, total * sizeof *hits);
    size_t hit_count = 0;
    push_deps(context->arena, &walk, &item->deps);
    while (walk.depth > 0) {
        struct text dep = walk.stack[--walk.depth];
        const struct facts *next = facts_list_find(&inputs->split.products, dep);
        bool fresh = !walk_seen(&walk, dep);
        if (fresh && text_set_has(&inputs->third.test_allowed, dep)) {
            hits[hit_count++] = dep;
        } else if (fresh && next != NULL) {
            push_deps(context->arena, &walk, &next->deps);
        }
    }
    struct text_set found;
    text_set_build(context->arena, hits, hit_count, &found);
    return found;
}

static void test_only_findings(struct judge_context *context, const struct symbols_inputs *inputs)
{
    for (size_t i = 0; i < inputs->split.products.count; i++) {
        const struct facts *item = inputs->split.products.items[i];
        if (text_is(item->kind, "c_test")) {
            continue;
        }
        struct text_set hits = test_only_hits(context, inputs, item);
        for (size_t j = 0; j < hits.count; j++) {
            struct json_value *finding = symbols_finding(context, "test-only-dep", item->label);
            json_put_literal(context->arena, finding, "dep", json_string(context->arena, hits.items[j]));
        }
    }
}

static void reserve(struct arena *arena, struct symbols_inputs *inputs)
{
    struct text_set reserved = {NULL, 0};
    for (size_t i = 0; i < inputs->split.products.count; i++) {
        const struct facts *item = inputs->split.products.items[i];
        if (text_set_has(&inputs->policy.trusted, item->label)) {
            struct text_set exports = facts_exports(arena, item);
            reserved = text_set_join(arena, &reserved, &exports);
        }
    }
    for (size_t i = 0; i < inputs->split.libraries.count; i++) {
        struct text_set exports = facts_exports(arena, inputs->split.libraries.items[i]);
        reserved = text_set_join(arena, &reserved, &exports);
    }
    inputs->reserved_android = text_set_join(arena, &reserved, inputs->has_android ? &inputs->android : &inputs->libc);
    inputs->reserved = text_set_join(arena, &reserved, &inputs->libc);
}

static const struct facts *dep_owner(struct judge_context *context, const struct symbols_inputs *inputs,
                                     const struct symbols_target *target, struct text dep)
{
    const struct facts *library = facts_list_find(&inputs->split.libraries, dep);
    const struct facts *product = facts_list_find(&inputs->split.products, dep);
    const char *rule = library != NULL ? "third-party-not-permitted" : "missing-dep-facts";
    if (library != NULL && text_set_has(&target->module->third_party, dep)) {
        return library;
    }
    if (library == NULL && product != NULL) {
        return product;
    }
    struct json_value *finding = symbols_finding(context, rule, target->facts->label);
    json_put_literal(context->arena, finding, "dep", json_string(context->arena, dep));
    return NULL;
}

static void add_owners(struct arena *arena, struct symbol_owners *owners, const struct facts *owner, struct text dep)
{
    struct text_set exports = facts_exports(arena, owner);
    struct symbol_owner *grown = arena_allocate(arena, (owners->count + exports.count + 1) * sizeof *grown);
    for (size_t i = 0; i < owners->count; i++) {
        grown[i] = owners->items[i];
    }
    for (size_t i = 0; i < exports.count; i++) {
        struct symbol_owner entry = {exports.items[i], dep, owners->count + i};
        grown[owners->count + i] = entry;
    }
    owners->items = grown;
    owners->count += exports.count;
}

static void dep_exports(struct judge_context *context, const struct symbols_inputs *inputs, struct symbols_target *target)
{
    const struct text_set *deps = &target->facts->deps;
    target->allowed.items = NULL;
    target->allowed.count = 0;
    for (size_t i = 0; i < deps->count; i++) {
        struct text dep = deps->items[i];
        if (text_is(dep, "gate//rt:require") || text_is(dep, "gate//rt:conv")) {
            continue;
        }
        const struct facts *owner = dep_owner(context, inputs, target, dep);
        if (owner != NULL) {
            add_owners(context->arena, &target->allowed, owner, dep);
        }
    }
    symbol_owners_finish(&target->allowed);
}

static long long target_rules(struct judge_context *context, const struct symbols_inputs *inputs, const struct facts *item)
{
    static const struct policy_module unlisted;
    const struct policy_module *module = policy_module_find(&inputs->policy, item->label);
    bool android = text_is(item->kind, "c_android_so");
    struct symbols_target *target = arena_allocate(context->arena, sizeof *target);
    struct symbols_target first = {context, item, module != NULL ? module : &unlisted, &inputs->policy, &inputs->third,
                                   {NULL, 0}, facts_exports(context->arena, item),
                                   android ? &inputs->reserved_android : &inputs->reserved};
    *target = first;
    dep_exports(context, inputs, target);
    symbols_target_findings(target);
    return (long long)item->unit_count;
}

static void put_count(struct judge_context *context, const char *key, long long count)
{
    json_put_literal(context->arena, context->result->metadata, key, json_integer(context->arena, count));
}

static bool judge_products(struct judge_context *context, struct symbols_inputs *inputs)
{
    long long units = 0;
    coverage_findings(context, inputs);
    obsolete_findings(context, &inputs->policy);
    test_only_findings(context, inputs);
    reserve(context->arena, inputs);
    for (size_t i = 0; i < inputs->split.products.count; i++) {
        const struct facts *item = inputs->split.products.items[i];
        if (!text_set_has(&inputs->policy.trusted, item->label)) {
            units += target_rules(context, inputs, item);
        }
    }
    put_count(context, "targets", (long long)inputs->split.products.count);
    put_count(context, "libraries", (long long)inputs->split.libraries.count);
    put_count(context, "units", units);
    return symbols_ram_findings(context, &inputs->split, &inputs->policy);
}

static bool has_test(const struct facts_set *facts)
{
    for (size_t i = 0; i < facts->count; i++) {
        if (text_is(facts->items[i].kind, "c_test")) {
            return true;
        }
    }
    return false;
}

static bool thread_findings(struct judge_context *context, struct symbols_inputs *inputs)
{
    struct json_value *threads = NULL;
    if (!has_test(&inputs->facts)) {
        return true;
    }
    return judge_path(context, "threads", &inputs->paths[5]) && judge_read_json(context, inputs->paths[5], &threads) &&
           symbols_thread_findings(context, &inputs->facts, threads);
}

bool symbols_judge(struct judge_context *context)
{
    struct symbols_inputs *inputs = arena_allocate(context->arena, sizeof *inputs);
    if (!load_inputs(context, inputs) || !check_policy(context, inputs)) {
        return false;
    }
    third_party_split(context, &inputs->facts, &inputs->third, &inputs->split);
    return judge_products(context, inputs) && thread_findings(context, inputs);
}
