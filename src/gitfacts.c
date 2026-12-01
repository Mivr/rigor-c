#include "gitfacts.h"

#include "buffer.h"
#include "file_io.h"
#include "json_read.h"
#include "pyaccess.h"
#include "utf8.h"

#include <string.h>

static const char *const top_keys[] = {"version", "base", "head", "merge_base", "changed", "tree", "frozen"};
enum { TOP_KEY_COUNT = 7 };

static bool raise_internal(struct failure *failure, const char *message)
{
    return failure_raise(failure, "InternalError", text_of(message));
}

static void add_character_range(struct buffer *message, unsigned long code_point, size_t position, size_t end)
{
    if (end == position + 1) {
        buffer_add_string(message, "'latin-1' codec can't encode character '");
        buffer_add_string(message, code_point <= 0xFFFF ? "\\u" : "\\U");
        buffer_add_hex(message, code_point, code_point <= 0xFFFF ? 4 : 8);
        buffer_add_string(message, "' in position ");
        buffer_add_unsigned(message, position);
        return;
    }
    buffer_add_string(message, "'latin-1' codec can't encode characters in position ");
    buffer_add_unsigned(message, position);
    buffer_add_byte(message, '-');
    buffer_add_unsigned(message, end - 1);
}

static bool refuse_unencodable(struct pyaccess access, struct text text, size_t start)
{
    size_t position = utf8_count_code_points(text, start);
    size_t length = 1;
    unsigned long code_point = utf8_decode(text, start, &length);
    size_t end = position + 1;
    size_t offset = start + length;
    while (offset < text.length && utf8_decode(text, offset, &length) > 0xFF) {
        end++;
        offset += length;
    }
    struct buffer message;
    buffer_start(&message, access.arena);
    add_character_range(&message, code_point, position, end);
    buffer_add_string(&message, ": ordinal not in range(256)");
    return pyaccess_raise(access, "UnicodeEncodeError", buffer_text(&message));
}

static bool raw_bytes(struct pyaccess access, const struct json_value *value, struct text *raw)
{
    if (value->kind != JSON_STRING) {
        return raise_internal(access.failure, "gitfacts.json: a byte string is not text");
    }
    struct buffer out;
    buffer_start(&out, access.arena);
    buffer_add(&out, "", 0);
    size_t offset = 0;
    while (offset < value->string.length) {
        size_t length = 1;
        unsigned long code_point = utf8_decode(value->string, offset, &length);
        if (code_point > 0xFF) {
            return refuse_unencodable(access, value->string, offset);
        }
        buffer_add_byte(&out, (char)(unsigned char)code_point);
        offset += length;
    }
    *raw = buffer_text(&out);
    return true;
}

static bool keyed_raw(struct pyaccess access, const struct json_value *entry, const char *key, struct text *raw)
{
    struct json_value *value = NULL;
    return pyaccess_key(access, entry, key, &value) && raw_bytes(access, value, raw);
}

static bool check_added(struct pyaccess access, const struct json_value *change)
{
    struct json_value *added = NULL;
    const struct json_value *items = NULL;
    if (!pyaccess_key(access, change, "added", &added) || !pyaccess_items(access, added, &items)) {
        return false;
    }
    for (size_t i = 0; i < items->count; i++) {
        struct json_value *number = NULL;
        struct json_value *line = NULL;
        struct text raw;
        if (!pyaccess_pair(access, items->items[i], &number, &line) || !raw_bytes(access, line, &raw)) {
            return false;
        }
    }
    return true;
}

static bool read_change(struct pyaccess access, const struct json_value *entry, struct git_change *change)
{
    struct json_value *ignored = NULL;
    return pyaccess_key(access, entry, "old_mode", &change->old_mode) &&
           pyaccess_key(access, entry, "new_mode", &change->new_mode) &&
           pyaccess_key(access, entry, "status", &change->status) && keyed_raw(access, entry, "path", &change->path) &&
           pyaccess_key(access, entry, "old_blob", &ignored) && pyaccess_key(access, entry, "new_blob", &ignored) &&
           check_added(access, entry) && pyaccess_key(access, entry, "patch_error", &ignored);
}

static bool read_tree_entry(struct pyaccess access, const struct json_value *entry, struct git_tree_entry *tree_entry)
{
    struct json_value *ignored = NULL;
    return pyaccess_key(access, entry, "mode", &tree_entry->mode) && pyaccess_key(access, entry, "kind", &ignored) &&
           pyaccess_key(access, entry, "blob", &ignored) && keyed_raw(access, entry, "path", &tree_entry->path);
}

static bool read_changed(struct pyaccess access, struct gitfacts *facts)
{
    const struct json_value *changed = NULL;
    if (!pyaccess_items(access, json_get_literal(facts->document, "changed"), &changed)) {
        return false;
    }
    facts->changed = arena_allocate(access.arena, (changed->count + 1) * sizeof *facts->changed);
    for (facts->changed_count = 0; facts->changed_count < changed->count; facts->changed_count++) {
        if (!read_change(access, changed->items[facts->changed_count], &facts->changed[facts->changed_count])) {
            return false;
        }
    }
    return true;
}

static bool read_entries(struct pyaccess access, struct gitfacts *facts)
{
    const struct json_value *tree = NULL;
    if (!read_changed(access, facts) || !pyaccess_items(access, json_get_literal(facts->document, "tree"), &tree)) {
        return false;
    }
    facts->tree = arena_allocate(access.arena, (tree->count + 1) * sizeof *facts->tree);
    for (facts->tree_count = 0; facts->tree_count < tree->count; facts->tree_count++) {
        if (!read_tree_entry(access, tree->items[facts->tree_count], &facts->tree[facts->tree_count])) {
            return false;
        }
    }
    return true;
}

static bool is_version_document(const struct json_value *document)
{
    if (document->kind != JSON_OBJECT || document->count != TOP_KEY_COUNT) {
        return false;
    }
    for (size_t i = 0; i < TOP_KEY_COUNT; i++) {
        if (json_get_literal(document, top_keys[i]) == NULL) {
            return false;
        }
    }
    return json_number_equals(json_get_literal(document, "version"), 1);
}

static bool wrap_entry_error(struct arena *arena, const struct failure *inner, struct failure *failure)
{
    if (strcmp(inner->kind, "InternalError") == 0) {
        return failure_raise(failure, inner->kind, inner->message);
    }
    struct buffer message;
    buffer_start(&message, arena);
    buffer_add_string(&message, "gitfacts.json: malformed entry: ");
    buffer_add_text(&message, inner->message);
    return failure_raise(failure, "InternalError", buffer_text(&message));
}

bool gitfacts_load(struct arena *arena, const char *directory, struct gitfacts *facts, struct failure *failure)
{
    struct buffer path;
    buffer_start(&path, arena);
    buffer_add_string(&path, directory);
    buffer_add_string(&path, directory[0] == '\0' || directory[strlen(directory) - 1] == '/' ? "" : "/");
    buffer_add_string(&path, "gitfacts.json");
    struct text bytes;
    if (!file_read(arena, path.bytes, &bytes, failure) || !json_parse(arena, bytes, &facts->document, failure)) {
        return false;
    }
    if (!is_version_document(facts->document)) {
        return raise_internal(failure, "gitfacts.json: not a version 1 document");
    }
    struct failure inner;
    failure_clear(&inner);
    struct pyaccess access = {arena, &inner};
    return read_entries(access, facts) || wrap_entry_error(arena, &inner, failure);
}
