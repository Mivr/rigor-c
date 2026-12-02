#include "rename_map.h"

#include "file_io.h"
#include "json_read.h"
#include "output_file.h"
#include "refusal.h"
#include "text_set.h"

enum { SYMBOLS_FILE, MAP_FILE, HEADER_FILE, FILE_COUNT };

static const char *const no_facts = "rename: not a c_third_party facts file";

struct renaming {
    struct arena *arena;
    struct failure *failure;
    struct text_set defined;
};

static bool refuse(const struct renaming *renaming, const char *why)
{
    return refusal_raise(renaming->arena, renaming->failure, text_of(why), "");
}

static bool count_symbols(const struct renaming *renaming, const struct json_value *units, size_t *count)
{
    *count = 0;
    if (units == NULL || units->kind != JSON_ARRAY) {
        return refuse(renaming, no_facts);
    }
    for (size_t i = 0; i < units->count; i++) {
        const struct json_value *unit = units->items[i];
        const struct json_value *defined = unit->kind == JSON_OBJECT ? json_get_literal(unit, "defined") : NULL;
        if (defined == NULL || !json_is_string_list(defined)) {
            return refuse(renaming, no_facts);
        }
        *count += defined->count;
    }
    return *count > 0 || refuse(renaming, "rename: no exported symbols");
}

static void collect(struct renaming *renaming, const struct json_value *units, size_t count)
{
    struct text *names = arena_allocate(renaming->arena, count * sizeof *names);
    size_t next = 0;
    for (size_t i = 0; i < units->count; i++) {
        const struct json_value *defined = json_get_literal(units->items[i], "defined");
        for (size_t j = 0; j < defined->count; j++) {
            names[next++] = defined->items[j]->string;
        }
    }
    text_set_build(renaming->arena, names, count, &renaming->defined);
}

static bool read_symbols(struct renaming *renaming, const char *path)
{
    struct text data;
    struct json_value *document = NULL;
    size_t count = 0;
    if (!file_read(renaming->arena, path, &data, renaming->failure) || !json_parse(renaming->arena, data, &document, renaming->failure)) {
        return false;
    }
    const struct json_value *kind = document->kind == JSON_OBJECT ? json_get_literal(document, "kind") : NULL;
    if (kind == NULL || !json_is_string(kind, "c_third_party")) {
        return refuse(renaming, no_facts);
    }
    const struct json_value *units = json_get_literal(document, "units");
    if (!count_symbols(renaming, units, &count)) {
        return false;
    }
    collect(renaming, units, count);
    return true;
}

static void add_lines(const struct renaming *renaming, struct buffer *out, const char *before)
{
    for (size_t i = 0; i < renaming->defined.count; i++) {
        buffer_add_string(out, before);
        buffer_add_text(out, renaming->defined.items[i]);
        buffer_add_string(out, " srv_");
        buffer_add_text(out, renaming->defined.items[i]);
        buffer_add_byte(out, '\n');
    }
}

static bool write_files(const struct renaming *renaming, const struct arguments *arguments)
{
    struct buffer map;
    struct buffer header;
    buffer_start(&map, renaming->arena);
    buffer_start(&header, renaming->arena);
    add_lines(renaming, &map, "");
    buffer_add_string(&header, "/* generated: the private namespace of the self-test server library */\n"
                               "#ifndef SRV_RENAME_H\n#define SRV_RENAME_H\n");
    add_lines(renaming, &header, "#define ");
    buffer_add_string(&header, "#endif\n");
    return output_file_write_ascii(renaming->arena, arguments->items[MAP_FILE], buffer_text(&map), renaming->failure) &&
           output_file_write_ascii(renaming->arena, arguments->items[HEADER_FILE], buffer_text(&header), renaming->failure);
}

int rename_map_run(struct arena *arena, struct arguments arguments)
{
    struct failure failure;
    struct renaming renaming = {.arena = arena, .failure = &failure};
    failure_clear(&failure);
    if (arguments.count != FILE_COUNT) {
        refuse(&renaming, "usage: rename_map SYMBOLS.json OUT.map OUT.h");
    } else if (read_symbols(&renaming, arguments.items[SYMBOLS_FILE])) {
        write_files(&renaming, &arguments);
    }
    return refusal_report(arena, &failure);
}
