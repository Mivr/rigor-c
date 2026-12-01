#include "structure_data.h"

#include "buffer.h"
#include "directory.h"
#include "file_io.h"
#include "pyorder.h"
#include "pyrepr.h"

#include <stdlib.h>
#include <string.h>

static const char *const document_keys[] = {"schema", "label", "kind", "deps", "srcs", "units"};
static const char *const structure_kinds[] = {"c_library", "c_binary", "c_test", "c_fuzz", "c_sim", "c_android_so"};

static bool fail_repr(const struct facts_reader *reader, const char *why, const struct json_value *value)
{
    struct buffer message;
    buffer_start(&message, reader->arena);
    buffer_add_string(&message, why);
    pyrepr_value(&message, value);
    return facts_fail_text(reader, buffer_text(&message));
}

static bool identity(const struct facts_reader *reader, const struct json_value *document, struct structure *parsed)
{
    const struct json_value *schema = json_get_literal(document, "schema");
    const struct json_value *label = json_get_literal(document, "label");
    const struct json_value *kind = json_get_literal(document, "kind");
    struct name_list kinds = {structure_kinds, 6};
    if (schema->kind != JSON_INTEGER || !json_number_equals(schema, 1)) {
        return facts_fail(reader, "unsupported schema");
    }
    if (label->kind != JSON_STRING || !regex_fullmatch(&reader->patterns.label, label->string)) {
        return fail_repr(reader, "bad label ", label);
    }
    if (kind->kind != JSON_STRING || !pycheck_name_in(kind->string, kinds)) {
        return fail_repr(reader, "bad kind ", kind);
    }
    parsed->label = label->string;
    parsed->kind = kind->string;
    return true;
}

static bool parse_deps(const struct facts_reader *reader, const struct json_value *deps, struct structure *parsed)
{
    if (!structure_list(reader, deps, "deps")) {
        return false;
    }
    struct text *labels = arena_allocate(reader->arena, (deps->count + 1) * sizeof *labels);
    for (size_t i = 0; i < deps->count; i++) {
        const struct json_value *dep = deps->items[i];
        if (dep->kind != JSON_STRING || !regex_fullmatch(&reader->patterns.label, dep->string)) {
            return facts_fail(reader, "deps must be distinct labels");
        }
        labels[i] = dep->string;
    }
    return text_set_build(reader->arena, labels, deps->count, &parsed->deps) || facts_fail(reader, "deps must be distinct labels");
}

static bool parse_units(const struct facts_reader *reader, const struct json_value *units, struct structure *parsed)
{
    parsed->unit_count = 0;
    if (!structure_list(reader, units, "units")) {
        return false;
    }
    parsed->units = arena_allocate(reader->arena, (units->count + 1) * sizeof *parsed->units);
    for (size_t i = 0; i < units->count; i++) {
        if (!structure_parse_unit(reader, units->items[i], &parsed->units[i])) {
            return false;
        }
        parsed->unit_count++;
    }
    return true;
}

static bool all_strings(const struct json_value *list)
{
    for (size_t i = 0; i < list->count; i++) {
        if (list->items[i]->kind != JSON_STRING) {
            return false;
        }
    }
    return true;
}

static bool same_sources(struct arena *arena, const struct json_value *srcs, const struct structure *parsed)
{
    struct text *mine = arena_allocate(arena, (srcs->count + 1) * sizeof *mine);
    struct text *theirs = arena_allocate(arena, (parsed->unit_count + 1) * sizeof *theirs);
    for (size_t i = 0; i < srcs->count; i++) {
        mine[i] = srcs->items[i]->string;
    }
    for (size_t i = 0; i < parsed->unit_count; i++) {
        theirs[i] = parsed->units[i].src;
    }
    text_sort(mine, srcs->count);
    text_sort(theirs, parsed->unit_count);
    bool same = srcs->count == parsed->unit_count;
    for (size_t i = 0; same && i < srcs->count; i++) {
        same = text_equal(mine[i], theirs[i]) && (i == 0 || !text_equal(mine[i], mine[i - 1]));
    }
    return same;
}

static bool sortable(const struct facts_reader *reader, const struct json_value *srcs)
{
    const struct json_value **items = arena_allocate(reader->arena, (srcs->count + 1) * sizeof *items);
    for (size_t i = 0; i < srcs->count; i++) {
        items[i] = srcs->items[i];
    }
    struct pyaccess access = {reader->arena, reader->failure};
    return pyorder_sort(access, items, srcs->count);
}

static bool parse_sources(const struct facts_reader *reader, const struct json_value *srcs, struct structure *parsed)
{
    if (parsed->unit_count == 0) {
        return facts_fail(reader, "srcs and units disagree (a source without a unit, or the reverse)");
    }
    if (!all_strings(srcs)) {
        return sortable(reader, srcs) && facts_fail(reader, "srcs and units disagree (a source without a unit, or the reverse)");
    }
    if (!same_sources(reader->arena, srcs, parsed)) {
        return facts_fail(reader, "srcs and units disagree (a source without a unit, or the reverse)");
    }
    parsed->src_count = parsed->unit_count;
    parsed->srcs = arena_allocate(reader->arena, (parsed->src_count + 1) * sizeof *parsed->srcs);
    for (size_t i = 0; i < parsed->src_count; i++) {
        parsed->srcs[i] = srcs->items[i]->string;
    }
    text_sort(parsed->srcs, parsed->src_count);
    return true;
}

static bool parse_structure(const struct facts_reader *reader, struct text bytes, struct structure *parsed)
{
    struct json_value *document = NULL;
    struct name_list keys = {document_keys, 6};
    if (!facts_parse_json(reader, bytes, &document) || !structure_exact(reader, document, keys, "structure file") ||
        !identity(reader, document, parsed) || !parse_deps(reader, json_get_literal(document, "deps"), parsed)) {
        return false;
    }
    const struct json_value *srcs = json_get_literal(document, "srcs");
    return structure_list(reader, srcs, "srcs") && parse_units(reader, json_get_literal(document, "units"), parsed) &&
           parse_sources(reader, srcs, parsed);
}

static bool is_json_name(struct text name)
{
    return name.length >= 5 && memcmp(name.bytes + name.length - 5, ".json", 5) == 0;
}

static bool fail_path(struct facts_reader *reader, const char *before, const char *after)
{
    struct buffer message;
    buffer_start(&message, reader->arena);
    buffer_add_string(&message, before);
    buffer_add_string(&message, reader->path);
    buffer_add_string(&message, after);
    return failure_raise(reader->failure, "InternalError", buffer_text(&message));
}

struct loaded {
    struct structure_set *set;
    const char **paths;
    size_t failed_at;
};

static bool load_entries(struct facts_reader *reader, const char *directory, const struct directory_listing *listing, struct loaded *loaded)
{
    for (size_t i = 0; i < listing->count; i++) {
        struct text bytes;
        reader->path = directory_join(reader->arena, directory, listing->names[i]);
        loaded->paths[i] = reader->path;
        loaded->failed_at = i;
        if (!is_json_name(listing->names[i]) || !file_is_regular(reader->path) || path_is_link(reader->path)) {
            return fail_path(reader, "", ": not a structure file (only regular *.json files belong here)");
        }
        if (!file_read(reader->arena, reader->path, &bytes, reader->failure) ||
            !parse_structure(reader, bytes, &loaded->set->items[i])) {
            return false;
        }
        loaded->set->items[i].position = i;
        loaded->set->count++;
    }
    loaded->failed_at = listing->count;
    return true;
}

struct labelled_index {
    struct text label;
    size_t index;
};

static int compare_indexed(const void *left, const void *right)
{
    const struct labelled_index *first = left;
    const struct labelled_index *second = right;
    int order = text_compare(first->label, second->label);
    return order != 0 ? order : (first->index > second->index) - (first->index < second->index);
}

static size_t first_duplicate(struct arena *arena, const struct structure_set *set)
{
    struct labelled_index *sorted = arena_allocate(arena, (set->count + 1) * sizeof *sorted);
    for (size_t i = 0; i < set->count; i++) {
        sorted[i].label = set->items[i].label;
        sorted[i].index = i;
    }
    qsort(sorted, set->count, sizeof *sorted, compare_indexed);
    size_t first = set->count;
    for (size_t i = 1; i < set->count; i++) {
        if (text_equal(sorted[i].label, sorted[i - 1].label) && sorted[i].index < first) {
            first = sorted[i].index;
        }
    }
    return first;
}

static bool second_file(struct facts_reader *reader, const struct loaded *loaded, size_t index)
{
    failure_clear(reader->failure);
    reader->path = loaded->paths[index];
    struct buffer message;
    buffer_start(&message, reader->arena);
    buffer_add_string(&message, "second structure file for ");
    buffer_add_text(&message, loaded->set->items[index].label);
    return facts_fail_text(reader, buffer_text(&message));
}

static int compare_structures(const void *left, const void *right)
{
    return text_compare(((const struct structure *)left)->label, ((const struct structure *)right)->label);
}

static bool load_all(struct facts_reader *reader, const char *directory, struct structure_set *set)
{
    struct directory_listing listing;
    if (!directory_list(reader->arena, directory, &listing, reader->failure)) {
        return false;
    }
    set->items = arena_allocate(reader->arena, (listing.count + 1) * sizeof *set->items);
    set->count = 0;
    struct loaded loaded = {set, arena_allocate(reader->arena, (listing.count + 1) * sizeof *loaded.paths), 0};
    bool complete = load_entries(reader, directory, &listing, &loaded);
    size_t duplicate = first_duplicate(reader->arena, set);
    if (duplicate < set->count) {
        return second_file(reader, &loaded, duplicate);
    }
    return complete;
}

bool structure_load_directory(struct arena *arena, const char *directory, struct structure_set *set, struct failure *failure)
{
    struct facts_reader reader;
    memset(&reader, 0, sizeof reader);
    reader.arena = arena;
    reader.failure = failure;
    reader.path = directory;
    if (!directory_exists(directory)) {
        return fail_path(&reader, "structure facts path is not a directory: ", "");
    }
    if (!facts_patterns_compile(arena, &reader.patterns) || !load_all(&reader, directory, set)) {
        return false;
    }
    if (set->count == 0) {
        reader.path = directory;
        return fail_path(&reader, "no structure facts in ", "");
    }
    qsort(set->items, set->count, sizeof *set->items, compare_structures);
    return true;
}

const struct structure *structure_find(const struct structure_set *set, struct text label)
{
    struct structure key;
    memset(&key, 0, sizeof key);
    key.label = label;
    return set->count == 0 ? NULL : bsearch(&key, set->items, set->count, sizeof key, compare_structures);
}

bool structure_is_exempt(const struct structure *structure)
{
    return text_is(structure->kind, "c_test") || text_is(structure->kind, "c_fuzz");
}
