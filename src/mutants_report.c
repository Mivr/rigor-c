#include "mutants_report.h"

#include "buffer.h"
#include "directory.h"
#include "file_io.h"
#include "json_read.h"

#include <stdlib.h>
#include <string.h>

static const char *const report_keys[] = {"schema", "label", "tests", "sources", "baseline_runs", "mutants"};

static bool join_message(struct judge_context *context, const char *path, const char *why, struct text detail)
{
    struct buffer message;
    buffer_start(&message, context->arena);
    buffer_add_string(&message, path);
    buffer_add_string(&message, why);
    buffer_add_text(&message, detail);
    return judge_internal_error(context, buffer_text(&message));
}

static bool is_json_file(const char *path, struct text name)
{
    bool suffix = name.length >= 5 && memcmp(name.bytes + name.length - 5, ".json", 5) == 0;
    return suffix && file_is_regular(path) && !path_is_link(path);
}

bool report_open(struct judge_context *context, const struct report_place *place, struct text name, struct report_file *file)
{
    struct text bytes;
    struct failure inner;
    failure_clear(&inner);
    file->path = directory_join(context->arena, place->directory, name);
    if (!is_json_file(file->path, name)) {
        return join_message(context, file->path, place->refusal, text_of(""));
    }
    if (!file_read(context->arena, file->path, &bytes, context->failure)) {
        return false;
    }
    if (json_parse(context->arena, bytes, &file->document, &inner)) {
        return true;
    }
    if (!failure_is_value_error(&inner)) {
        return failure_raise(context->failure, inner.kind, inner.message);
    }
    return join_message(context, file->path, ": not valid JSON: ", inner.message);
}

static bool read_label(const struct report_reader *reader, const struct json_value *document)
{
    const struct json_value *schema = json_get_literal(document, "schema");
    const struct json_value *label = json_get_literal(document, "label");
    if (schema->kind != JSON_INTEGER || !json_number_equals(schema, 1)) {
        return report_refuse(reader, "unsupported schema");
    }
    if (label->kind != JSON_STRING || !regex_fullmatch(&reader->patterns->label, label->string)) {
        return report_refuse_value(reader, "bad label ", label);
    }
    reader->report->label = label->string;
    return true;
}

static bool names_tests(const struct json_value *runs, const struct json_value *tests)
{
    if (runs->kind != JSON_OBJECT || runs->count != tests->count) {
        return false;
    }
    for (size_t i = 0; i < tests->count; i++) {
        if (json_get(runs, tests->items[i]->string) == NULL) {
            return false;
        }
    }
    return true;
}

static bool read_tests(const struct report_reader *reader, const struct json_value *document)
{
    struct text_set names;
    const struct json_value *tests = json_get_literal(document, "tests");
    const struct json_value *runs = json_get_literal(document, "baseline_runs");
    if (pycheck_names(reader->context->arena, tests, &reader->patterns->test_name, &names) != PYCHECK_NAMES_VALID || names.count == 0) {
        return report_refuse(reader, "tests must be a non-empty list of distinct names");
    }
    if (!names_tests(runs, tests)) {
        return report_refuse(reader, "baseline_runs must name exactly the tests");
    }
    reader->report->tests = tests;
    reader->report->baseline_runs = runs;
    for (size_t i = 0; i < runs->count; i++) {
        if (!report_run(reader, runs->members[i].value, report_part_of("baseline run"))) {
            return false;
        }
    }
    return true;
}

static bool read_report(const struct report_reader *reader, const struct json_value *document)
{
    struct name_list keys = {report_keys, sizeof report_keys / sizeof report_keys[0]};
    if (!report_exact(reader, document, keys, report_part_of("report")) || !read_label(reader, document) ||
        !read_tests(reader, document)) {
        return false;
    }
    const struct json_value *sources = json_get_literal(document, "sources");
    const struct json_value *mutants = json_get_literal(document, "mutants");
    if (sources->kind != JSON_ARRAY || mutants->kind != JSON_ARRAY) {
        return report_refuse(reader, "sources and mutants must be lists");
    }
    return report_sources(reader, sources) && report_mutants(reader, mutants);
}

bool report_compile(struct arena *arena, struct report_patterns *patterns)
{
    return regex_compile(arena, "[A-Za-z0-9_.-]*//[A-Za-z0-9_./+-]*:[A-Za-z0-9_.+-]+", &patterns->label) &&
           regex_compile(arena, "[0-9a-f]{64}", &patterns->hash) && regex_compile(arena, "[0-9a-f]{16}", &patterns->ident) &&
           regex_compile(arena, "[a-z0-9_]+", &patterns->test_name);
}

static int compare_reports(const void *left, const void *right)
{
    return text_compare(((const struct mutant_report *)left)->label, ((const struct mutant_report *)right)->label);
}

static bool load_report(struct report_reader *reader, const struct report_place *place, struct text name, struct json_value *labels)
{
    struct report_file file;
    struct arena *arena = reader->context->arena;
    if (!report_open(reader->context, place, name, &file)) {
        return false;
    }
    reader->path = file.path;
    if (!read_report(reader, file.document)) {
        return false;
    }
    if (json_get(labels, reader->report->label) != NULL) {
        return join_message(reader->context, file.path, ": second report for ", reader->report->label);
    }
    json_put(arena, labels, reader->report->label, labels);
    return true;
}

bool mutants_load_reports(struct judge_context *context, const char *directory, struct mutant_reports *reports)
{
    struct report_place place = {directory, ": not a mutation report (only regular *.json files belong here)"};
    struct directory_listing listing;
    struct report_patterns patterns;
    struct report_reader reader = {context, directory, &patterns, NULL};
    struct json_value *labels = json_new(context->arena, JSON_OBJECT);
    if (!directory_exists(directory)) {
        return join_message(context, "results path is not a directory: ", directory, text_of(""));
    }
    if (!report_compile(context->arena, &patterns) || !directory_list(context->arena, directory, &listing, context->failure)) {
        return false;
    }
    reports->items = arena_allocate(context->arena, (listing.count + 1) * sizeof *reports->items);
    for (reports->count = 0; reports->count < listing.count; reports->count++) {
        reader.report = &reports->items[reports->count];
        if (!load_report(&reader, &place, listing.names[reports->count], labels)) {
            return false;
        }
    }
    qsort(reports->items, reports->count, sizeof *reports->items, compare_reports);
    return reports->count > 0 || join_message(context, "no mutation reports in ", directory, text_of(""));
}
