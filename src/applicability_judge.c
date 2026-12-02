#include "applicability_judge.h"

#include "applicability.h"
#include "buffer.h"
#include "directory.h"
#include "file_io.h"
#include "json_write.h"
#include "pyrepr.h"
#include "pyvalue.h"
#include "sha256.h"
#include "toml_read.h"

#include <stdlib.h>

struct applicability_inputs {
    struct facts_set facts;
    struct structure_set structures;
    struct json_value *policy;
    struct third_party third;
    bool every_sourced;
    struct text_set sourced;
    const struct json_value *tables;
    struct json_member *sorted_tables;
    size_t table_count;
};

static bool load_structures(struct judge_context *context, struct structure_set *set)
{
    const char *path = NULL;
    struct directory_listing listing;
    set->count = 0;
    if (!judge_path(context, "structure", &path)) {
        return false;
    }
    if (!directory_exists(path)) {
        return true;
    }
    if (!directory_list(context->arena, path, &listing, context->failure)) {
        return false;
    }
    return listing.count == 0 || structure_load_directory(context->arena, path, set, context->failure);
}

static bool toml_problem(struct judge_context *context, const char *path, const struct failure *inner)
{
    if (!failure_is_value_error(inner)) {
        return failure_raise(context->failure, inner->kind, inner->message);
    }
    struct buffer message;
    buffer_start(&message, context->arena);
    buffer_add_string(&message, path);
    buffer_add_string(&message, " is not valid TOML: ");
    buffer_add_text(&message, inner->message);
    return judge_internal_error(context, buffer_text(&message));
}

static bool load_policy(struct judge_context *context, struct json_value **document)
{
    const char *path = NULL;
    struct text bytes;
    if (!judge_path(context, "policy", &path)) {
        return false;
    }
    if (!file_is_regular(path)) {
        struct buffer message;
        buffer_start(&message, context->arena);
        buffer_add_string(&message, "missing ");
        buffer_add_string(&message, path);
        return judge_internal_error(context, buffer_text(&message));
    }
    struct failure inner;
    failure_clear(&inner);
    struct toml_input input = {{"", 0}, 1};
    if (!file_read(context->arena, path, &bytes, context->failure)) {
        return false;
    }
    input.bytes = bytes;
    return toml_parse_deeper(context->arena, input, document, &inner) || toml_problem(context, path, &inner);
}

static void string_set(struct arena *arena, const struct json_value *items, struct text_set *set)
{
    struct text *labels = arena_allocate(arena, (items->count + 1) * sizeof *labels);
    size_t count = 0;
    for (size_t i = 0; i < items->count; i++) {
        labels[count] = items->items[i]->string;
        count += items->items[i]->kind == JSON_STRING ? 1 : 0;
    }
    text_set_build(arena, labels, count, set);
}

static bool load_sourced(struct judge_context *context, struct applicability_inputs *inputs)
{
    const char *path = NULL;
    struct json_value *plan = NULL;
    struct json_value *sourced = NULL;
    const struct json_value *items = NULL;
    if (!judge_path(context, "plan", &path) || !judge_read_json(context, path, &plan) ||
        !pyaccess_key(judge_access(context), plan, "sourced", &sourced)) {
        return false;
    }
    inputs->every_sourced = sourced->kind == JSON_NULL;
    if (inputs->every_sourced) {
        return true;
    }
    if (!pyvalue_hashable_items(judge_access(context), sourced, &items)) {
        return false;
    }
    string_set(context->arena, items, &inputs->sourced);
    return true;
}

static bool load_inputs(struct judge_context *context, struct applicability_inputs *inputs)
{
    const char *facts_path = NULL;
    const char *third_path = NULL;
    return judge_path(context, "facts", &facts_path) &&
           facts_load_directory(context->arena, facts_path, &inputs->facts, context->failure) &&
           load_structures(context, &inputs->structures) && load_policy(context, &inputs->policy) &&
           judge_path(context, "third_party", &third_path) &&
           third_party_load(context->arena, third_path, &inputs->third, context->failure) && load_sourced(context, inputs);
}

static int compare_members(const void *left, const void *right)
{
    return text_compare(((const struct json_member *)left)->key, ((const struct json_member *)right)->key);
}

static void index_tables(struct arena *arena, struct applicability_inputs *inputs)
{
    size_t count = inputs->tables == NULL ? 0 : inputs->tables->count;
    inputs->sorted_tables = arena_allocate(arena, (count + 1) * sizeof *inputs->sorted_tables);
    for (size_t i = 0; i < count; i++) {
        inputs->sorted_tables[i] = inputs->tables->members[i];
    }
    qsort(inputs->sorted_tables, count, sizeof *inputs->sorted_tables, compare_members);
    inputs->table_count = count;
}

static bool module_tables(struct judge_context *context, struct applicability_inputs *inputs)
{
    const struct json_value *tables = json_get_literal(inputs->policy, "module");
    bool tabular = tables == NULL || tables->kind == JSON_OBJECT;
    for (size_t i = 0; tabular && tables != NULL && i < tables->count; i++) {
        tabular = tables->members[i].value->kind == JSON_OBJECT;
    }
    inputs->tables = tables;
    if (!tabular) {
        return judge_internal_error(context, text_of("policy: [module] must be a table of tables"));
    }
    index_tables(context->arena, inputs);
    return true;
}

static const struct json_value *table_of(const struct applicability_inputs *inputs, struct text label)
{
    struct json_member key = {label, NULL};
    const struct json_member *found =
        inputs->table_count == 0 ? NULL : bsearch(&key, inputs->sorted_tables, inputs->table_count, sizeof key, compare_members);
    return found == NULL ? NULL : found->value;
}

static void obsolete_findings(struct judge_context *context, const struct applicability_inputs *inputs)
{
    for (size_t i = 0; i < inputs->table_count; i++) {
        const struct json_value *level = json_get_literal(inputs->sorted_tables[i].value, "level");
        if (level == NULL) {
            continue;
        }
        struct json_value *finding = judge_finding(context, "level-key-obsolete", SEVERITY_ERROR);
        struct buffer value;
        buffer_start(&value, context->arena);
        pyrepr_value(&value, level);
        json_put_literal(context->arena, finding, "module", json_string(context->arena, inputs->sorted_tables[i].key));
        json_put_literal(context->arena, finding, "value", json_string(context->arena, buffer_text(&value)));
    }
}

static bool graded(const struct facts *facts)
{
    bool product = facts->label.length >= 2 && facts->label.bytes[0] == '/' && facts->label.bytes[1] == '/';
    return product && (text_is(facts->kind, "c_library") || text_is(facts->kind, "c_binary") || text_is(facts->kind, "c_sim"));
}

static void structure_missing(struct judge_context *context, const struct applicability_inputs *inputs, const struct facts *facts,
                              const struct structure *structure)
{
    bool expected = inputs->every_sourced ? facts->unit_count > 0 : text_set_has(&inputs->sourced, facts->label);
    if (expected && structure == NULL) {
        struct json_value *finding = judge_finding(context, "structure-missing", SEVERITY_ERROR);
        json_put_literal(context->arena, finding, "module", json_string(context->arena, facts->label));
    }
}

static bool judge_module(struct judge_context *context, const struct applicability_inputs *inputs, const struct facts *facts,
                         struct json_value *modules)
{
    const struct structure *structure = structure_find(&inputs->structures, facts->label);
    struct applicability_row *row = arena_allocate(context->arena, sizeof *row);
    const struct json_value *table = table_of(inputs, facts->label);
    structure_missing(context, inputs, facts, structure);
    row->label = facts->label;
    row->kind = facts->kind;
    if (!applicability_declared(context, facts->label, table, row)) {
        return false;
    }
    struct floor_input floor = {facts, structure, &inputs->third};
    profiles_floor(context->arena, &floor, &row->reasons);
    applicability_profiles(context->arena, row);
    applicability_row_findings(context, row);
    json_put(context->arena, modules, facts->label, applicability_row_json(context->arena, row));
    return true;
}

static void applies_findings(struct judge_context *context, const struct json_value *modules)
{
    for (size_t i = 0; i < modules->count; i++) {
        struct json_value *finding = judge_finding(context, "applies", SEVERITY_INFO);
        const struct json_value *entry = modules->members[i].value;
        json_put_literal(context->arena, finding, "module", json_string(context->arena, modules->members[i].key));
        for (size_t j = 0; j < entry->count; j++) {
            json_put(context->arena, finding, entry->members[j].key, entry->members[j].value);
        }
    }
}

static bool write_table(struct judge_context *context, struct json_value *modules)
{
    struct arena *arena = context->arena;
    struct json_value *table = json_new(arena, JSON_OBJECT);
    struct text bytes;
    json_put_literal(arena, table, "schema", json_literal(arena, "applicability/1"));
    json_put_literal(arena, table, "modules", modules);
    if (!json_canonical_bytes(arena, table, &bytes, context->failure)) {
        return false;
    }
    struct buffer digest;
    buffer_start(&digest, arena);
    sha256_hex(&digest, bytes);
    struct json_value *finding = judge_finding(context, "applicability-table", SEVERITY_INFO);
    json_put_literal(arena, finding, "sha256", json_string(arena, buffer_text(&digest)));
    json_put_literal(arena, finding, "modules", json_integer(arena, (long long)modules->count));
    json_put_literal(arena, context->result->metadata, "modules", json_integer(arena, (long long)modules->count));
    judge_add_output(context, "table", bytes);
    return true;
}

bool applicability_judge(struct judge_context *context)
{
    struct applicability_inputs *inputs = arena_allocate(context->arena, sizeof *inputs);
    struct json_value *modules = json_new(context->arena, JSON_OBJECT);
    if (!load_inputs(context, inputs) || !module_tables(context, inputs)) {
        return false;
    }
    obsolete_findings(context, inputs);
    for (size_t i = 0; i < inputs->facts.count; i++) {
        const struct facts *facts = &inputs->facts.items[i];
        if (graded(facts) && !judge_module(context, inputs, facts, modules)) {
            return false;
        }
    }
    applies_findings(context, modules);
    return write_table(context, modules);
}
