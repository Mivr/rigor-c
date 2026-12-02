#include "mutants_findings.h"

#include "layout_text.h"

#include <string.h>

static const char header_dir[] = "buck-headers/";
static const char package_dir[] = "gate-mutants";

struct output_path {
    bool inside;
    struct text cell;
    struct text tail;
};

static bool starts_with(struct text value, const char *prefix)
{
    size_t length = strlen(prefix);
    return value.length >= length && memcmp(value.bytes, prefix, length) == 0;
}

static struct text after(struct text value, size_t offset)
{
    struct text rest = {value.bytes + offset, value.length - offset};
    return rest;
}

static struct output_path output_path_of(struct arena *arena, struct text file)
{
    static const char root[] = "buck-out/v2/gen/";
    struct output_path path = {false, {"", 0}, {"", 0}};
    struct text normal = layout_normpath(arena, file);
    if (!starts_with(normal, root) && !starts_with(normal, "buck-out/v2/art/")) {
        return path;
    }
    struct text rest = after(normal, sizeof root - 1);
    const char *slash = memchr(rest.bytes, '/', rest.length);
    if (slash != NULL) {
        path.inside = true;
        path.cell = (struct text){rest.bytes, (size_t)(slash - rest.bytes)};
        path.tail = after(rest, path.cell.length + 1);
    }
    return path;
}

static bool in_package(struct text path)
{
    size_t length = sizeof package_dir - 1;
    return starts_with(path, package_dir) && (path.length == length || path.bytes[length] == '/');
}

static bool next_reading(struct text *rest, struct text *reading)
{
    while (rest->length > 0) {
        bool found = starts_with(*rest, header_dir);
        const char *slash = memchr(rest->bytes, '/', rest->length);
        *rest = slash != NULL ? after(*rest, (size_t)(slash - rest->bytes) + 1) : after(*rest, rest->length);
        if (found) {
            *reading = *rest;
            return true;
        }
    }
    return false;
}

struct header_readings {
    bool any;
    bool owned;
    struct text best;
};

static struct header_readings readings_of(const struct output_path *path)
{
    struct header_readings readings = {false, false, {"", 0}};
    struct text rest = path->tail;
    struct text reading;
    while (!readings.owned && next_reading(&rest, &reading)) {
        readings.owned = in_package(reading);
        readings.best = readings.owned || !readings.any ? reading : readings.best;
        readings.any = true;
    }
    return readings;
}

static bool outside_product(struct text file, const struct output_path *path, const struct json_value *product_cell)
{
    if (starts_with(file, "/")) {
        return starts_with(file, "/usr/");
    }
    if (!path->inside) {
        return false;
    }
    if (product_cell->kind != JSON_STRING || !text_equal(path->cell, product_cell->string)) {
        return true;
    }
    struct header_readings readings = readings_of(path);
    return readings.any && !readings.owned;
}

static void skipped_finding(struct module_run *run, const struct json_value *entry, struct text source, const struct json_value *product_cell)
{
    struct arena *arena = run->context->arena;
    struct text file = json_get_literal(entry, "file")->string;
    struct json_value *reason = json_get_literal(entry, "reason");
    struct output_path path = output_path_of(arena, file);
    if (json_is_string(reason, "header") && outside_product(file, &path, product_cell)) {
        return;
    }
    struct header_readings readings = readings_of(&path);
    struct json_value *finding = module_file_finding(run, "unmutated-function", readings.any ? readings.best : file);
    json_put_literal(arena, finding, "source", json_string(arena, source));
    json_put_literal(arena, finding, "function", json_get_literal(entry, "name"));
    json_put_literal(arena, finding, "reason", reason);
}

void module_skipped(struct module_run *run, const struct json_value *product_cell)
{
    for (size_t i = 0; i < run->report->source_count; i++) {
        const struct mutant_source *source = &run->report->sources[i];
        for (size_t j = 0; j < source->skipped->count; j++) {
            skipped_finding(run, source->skipped->items[j], source->file, product_cell);
        }
    }
}
