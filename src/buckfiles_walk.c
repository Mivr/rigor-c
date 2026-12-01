#include "buckfiles.h"

#include "directory.h"
#include "file_io.h"
#include "layout_text.h"
#include "utf8.h"

#include <dirent.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

struct walk_entry {
    struct text raw;
    struct text name;
    const char *full;
    bool directory;
};

struct walk_entries {
    struct walk_entry *items;
    size_t count;
};

static const char *const forbidden_names[] = {"TARGETS", "PACKAGE", ".buckconfig", ".buckconfig.local", ".buckroot",
                                              ".buckjavaversion", ".buckignore"};
static const char *const forbidden_prefixes[] = {"BUCK.", "TARGETS.", "PACKAGE.", ".buckconfig"};
static const char *const forbidden_suffixes[] = {".bzl", ".bxl"};

static bool starts_with(struct text value, const char *prefix)
{
    size_t length = strlen(prefix);
    return value.length >= length && memcmp(value.bytes, prefix, length) == 0;
}

static bool ends_with(struct text value, const char *suffix)
{
    size_t length = strlen(suffix);
    return value.length >= length && memcmp(value.bytes + value.length - length, suffix, length) == 0;
}

static bool lowers_to(unsigned long code_point, char letter)
{
    bool upper = code_point == (unsigned long)(letter - 'a' + 'A');
    return code_point == (unsigned long)letter || upper || (letter == 'k' && code_point == 0x212A);
}

static bool spelled_buck(struct text name)
{
    static const char letters[] = "buck";
    size_t offset = 0;
    for (size_t i = 0; i < 4; i++) {
        size_t length = 1;
        if (offset >= name.length || !lowers_to(utf8_decode(name, offset, &length), letters[i])) {
            return false;
        }
        offset += length;
    }
    return offset == name.length && !text_is(name, "BUCK");
}

static bool forbidden_name(struct text name)
{
    bool found = spelled_buck(name);
    for (size_t i = 0; i < sizeof forbidden_names / sizeof forbidden_names[0]; i++) {
        found = found || text_is(name, forbidden_names[i]);
    }
    for (size_t i = 0; i < sizeof forbidden_prefixes / sizeof forbidden_prefixes[0]; i++) {
        found = found || starts_with(name, forbidden_prefixes[i]);
    }
    for (size_t i = 0; i < sizeof forbidden_suffixes / sizeof forbidden_suffixes[0]; i++) {
        found = found || ends_with(name, forbidden_suffixes[i]);
    }
    return found;
}

static bool forbidden_path(struct text shown)
{
    size_t start = 0;
    for (size_t i = 0; i < shown.length; i++) {
        if (shown.bytes[i] != '/') {
            continue;
        }
        if (starts_with((struct text){shown.bytes + start, i - start}, ".buckconfig")) {
            return true;
        }
        start = i + 1;
    }
    return forbidden_name((struct text){shown.bytes + start, shown.length - start});
}

static void path_finding(struct buck_walk *walk, const char *rule, struct text shown)
{
    struct json_value *finding = judge_finding(walk->context, rule, SEVERITY_ERROR);
    json_put_literal(walk->context->arena, finding, "path", json_string(walk->context->arena, shown));
}

static struct text shown_path(struct arena *arena, struct text prefix, struct text name)
{
    struct buffer out;
    buffer_start(&out, arena);
    buffer_add_text(&out, prefix);
    buffer_add(&out, "/", prefix.length > 0);
    buffer_add_text(&out, name);
    buffer_add(&out, "", 0);
    return buffer_text(&out);
}

static bool undecided(struct buck_walk *walk, struct text shown)
{
    struct buffer message;
    buffer_start(&message, walk->context->arena);
    buffer_add_string(&message, "buckfiles: cannot decide whether a \\N{...} name in ");
    buffer_add_text(&message, shown);
    buffer_add_string(&message, " is known to Python");
    return judge_internal_error(walk->context, buffer_text(&message));
}

static bool parse_buck(struct buck_walk *walk, const char *full, struct text shown)
{
    struct arena *arena = walk->context->arena;
    struct text bytes;
    if (!file_read(arena, full, &bytes, walk->context->failure)) {
        return false;
    }
    struct py_node *module = NULL;
    enum py_parse_result parsed = py_parse(arena, bytes, PY_AST_LIMIT - 1, &module);
    if (parsed == PY_PARSE_UNDECIDED) {
        return undecided(walk, shown);
    }
    if (parsed == PY_PARSE_ERROR) {
        path_finding(walk, "parse-error", shown);
        return true;
    }
    buck_statements(walk, shown, module);
    return true;
}

static bool walk_file(struct buck_walk *walk, const struct walk_entry *entry, struct text shown)
{
    if (path_is_link(entry->full)) {
        path_finding(walk, "symlink", shown);
        return true;
    }
    if (forbidden_path(shown)) {
        path_finding(walk, "forbidden-file", shown);
        return true;
    }
    return !text_is(entry->raw, "BUCK") || parse_buck(walk, entry->full, shown);
}

static int compare_entries(const void *left, const void *right)
{
    const struct walk_entry *first = left;
    const struct walk_entry *second = right;
    return text_compare(first->name, second->name);
}

static struct walk_entries list_entries(struct buck_walk *walk, const char *directory, DIR *stream)
{
    struct arena *arena = walk->context->arena;
    struct buffer entries;
    buffer_start(&entries, arena);
    for (struct dirent *found = readdir(stream); found != NULL; found = readdir(stream)) {
        if (strcmp(found->d_name, ".") == 0 || strcmp(found->d_name, "..") == 0) {
            continue;
        }
        struct text raw = text_of(arena_copy(arena, found->d_name, strlen(found->d_name)));
        struct walk_entry entry = {raw, layout_escaped(arena, raw), directory_join(arena, directory, raw), false};
        struct stat status;
        entry.directory = stat(entry.full, &status) == 0 && S_ISDIR(status.st_mode);
        buffer_add(&entries, (const char *)&entry, sizeof entry);
    }
    struct walk_entries listed = {(struct walk_entry *)(void *)entries.bytes, entries.length / sizeof(struct walk_entry)};
    if (listed.count > 0) {
        qsort(listed.items, listed.count, sizeof *listed.items, compare_entries);
    }
    return listed;
}

static bool walk_directory(struct buck_walk *walk, const char *directory, struct text prefix);

static bool walk_subdirectories(struct buck_walk *walk, const struct walk_entries *entries, struct text prefix)
{
    struct arena *arena = walk->context->arena;
    for (size_t i = 0; i < entries->count; i++) {
        if (entries->items[i].directory && path_is_link(entries->items[i].full)) {
            path_finding(walk, "symlink", shown_path(arena, prefix, entries->items[i].name));
        }
    }
    for (size_t i = 0; i < entries->count; i++) {
        const struct walk_entry *entry = &entries->items[i];
        if (entry->directory && !path_is_link(entry->full) &&
            !walk_directory(walk, entry->full, shown_path(arena, prefix, entry->name))) {
            return false;
        }
    }
    return true;
}

static bool walk_directory(struct buck_walk *walk, const char *directory, struct text prefix)
{
    DIR *stream = opendir(directory);
    if (stream == NULL) {
        return true;
    }
    struct walk_entries entries = list_entries(walk, directory, stream);
    closedir(stream);
    for (size_t i = 0; i < entries.count; i++) {
        const struct walk_entry *entry = &entries.items[i];
        if (!entry->directory && !walk_file(walk, entry, shown_path(walk->context->arena, prefix, entry->name))) {
            return false;
        }
    }
    return walk_subdirectories(walk, &entries, prefix);
}

bool buck_walk_root(struct buck_walk *walk, const char *root)
{
    if (!walk_directory(walk, root, text_of(""))) {
        return false;
    }
    buck_target_findings(walk);
    return true;
}
