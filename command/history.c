#include "history.h"

#include "git_objects.h"
#include "patch_added.h"
#include "repo_path.h"
#include "utf8.h"

#include <stdlib.h>

struct reader {
    const struct git *git;
    const struct product_config *product;
    struct list wanted;
    struct history *history;
};

struct change {
    const struct git_changed *changed;
    const struct patch_added *added;
};

static void put_text(struct arena *arena, struct json_value *object, const char *key, struct text value)
{
    json_put_literal(arena, object, key, json_string(arena, value));
}

static struct json_value *change_value(struct arena *arena, struct change change)
{
    struct json_value *object = json_new(arena, JSON_OBJECT);
    put_text(arena, object, "old_mode", change.changed->old_mode);
    put_text(arena, object, "new_mode", change.changed->new_mode);
    put_text(arena, object, "status", change.changed->status);
    put_text(arena, object, "path", latin_text(arena, change.changed->path));
    put_text(arena, object, "old_blob", change.changed->old_blob);
    put_text(arena, object, "new_blob", change.changed->new_blob);
    json_put_literal(arena, object, "added", change.added->lines);
    json_put_literal(arena, object, "patch_error", change.added->error);
    return object;
}

static int compare_changes(const void *left, const void *right)
{
    const struct change *first = left;
    const struct change *second = right;
    int order = text_compare(first->changed->path, second->changed->path);
    return order != 0 ? order : (first->changed > second->changed) - (first->changed < second->changed);
}

static struct json_value *changes_value(struct arena *arena, const struct git_changes *changes, const struct patch_added *added)
{
    struct json_value *array = json_new(arena, JSON_ARRAY);
    struct change *sorted = arena_allocate(arena, (changes->count + 1) * sizeof *sorted);
    for (size_t i = 0; i < changes->count; i++) {
        sorted[i] = (struct change){&changes->items[i], &added[i]};
    }
    qsort(sorted, changes->count, sizeof *sorted, compare_changes);
    for (size_t i = 0; i < changes->count; i++) {
        json_append(arena, array, change_value(arena, sorted[i]));
    }
    return array;
}

static void want_changed(struct reader *reader, const struct git_changes *changes)
{
    for (size_t i = 0; i < changes->count; i++) {
        if (!text_is(changes->items[i].status, "D") && !text_is(changes->items[i].new_mode, "160000")) {
            list_add_text(reader->git->arena, &reader->wanted, changes->items[i].new_blob);
        }
    }
}

static bool read_changes(struct reader *reader)
{
    const struct git *git = reader->git;
    struct git_range range = {reader->history->merge_base, reader->history->range.head};
    struct git_changes changes;
    struct text patch;
    struct patch_added *added = NULL;
    if (!git_raw_changes(git, range, &changes) || !git_full_patch(git, range, &patch) || !patch_added_read(git, patch, &changes, &added)) {
        return false;
    }
    want_changed(reader, &changes);
    reader->history->changed = changes_value(git->arena, &changes, added);
    return true;
}

static bool is_copied(struct arena *arena, const struct product_config *product, const struct layout_globs *always, const struct git_entry *entry)
{
    struct utf8_problem problem;
    if (utf8_find_problem(entry->path, &problem) || repo_path_unsafe_reason(entry->path) != NULL) {
        return false;
    }
    return layout_copies(arena, product, always, entry->path) && (text_is(entry->mode, "100644") || text_is(entry->mode, "100755"));
}

static struct json_value *entry_value(struct arena *arena, const struct git_entry *entry)
{
    struct json_value *object = json_new(arena, JSON_OBJECT);
    put_text(arena, object, "mode", entry->mode);
    put_text(arena, object, "kind", entry->kind);
    put_text(arena, object, "blob", entry->blob);
    put_text(arena, object, "path", latin_text(arena, entry->path));
    return object;
}

static bool read_tree(struct reader *reader)
{
    struct arena *arena = reader->git->arena;
    struct git_entries entries;
    struct layout_globs always = layout_always(arena);
    reader->history->tree = json_new(arena, JSON_ARRAY);
    if (!git_list_tree(reader->git, reader->history->range.head, &entries)) {
        return false;
    }
    for (size_t i = 0; i < entries.count; i++) {
        const struct git_entry *entry = &entries.items[i];
        json_append(arena, reader->history->tree, entry_value(arena, entry));
        if (reader->product != NULL && is_copied(arena, reader->product, &always, entry)) {
            list_add_text(arena, &reader->wanted, entry->blob);
        }
    }
    return true;
}

static bool read_blobs(struct reader *reader)
{
    struct arena *arena = reader->git->arena;
    struct text_set *names = &reader->history->blobs.names;
    text_set_build(arena, reader->wanted.items, reader->wanted.count, names);
    reader->history->blobs.contents = arena_allocate(arena, (names->count + 1) * sizeof *reader->history->blobs.contents);
    return names->count == 0 || git_read_blobs(reader->git, names->items, names->count, reader->history->blobs.contents);
}

bool history_read(const struct git *git, struct git_range range, const struct product_config *product, struct history *history)
{
    struct reader reader = {git, product, {NULL, 0, 0}, history};
    history->range = range;
    return git_merge_base(git, range.base, range.head, &history->merge_base) && read_changes(&reader) && read_tree(&reader) && read_blobs(&reader);
}
