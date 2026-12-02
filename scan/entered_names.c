#include "entered_names.h"

#include "file_io.h"
#include "header_names.h"
#include "pytext.h"

#include <string.h>

static bool is_catchable(const struct failure *failure)
{
    return !failure_is_value_error(failure);
}

static bool fail_unreadable(struct work work, struct text path)
{
    struct buffer message;
    if (!is_catchable(work.failure)) {
        return false;
    }
    buffer_start(&message, work.arena);
    buffer_add_string(&message, "cscan: header ");
    buffer_add_text(&message, path);
    buffer_add_string(&message, ", entered while a product macro is defined, cannot be read (#332): ");
    buffer_add_text(&message, work.failure->message);
    failure_clear(work.failure);
    return work_fail(work, "SystemExit", &message);
}

static bool read_names(struct entered_names *entered, struct text path, struct id_map *found)
{
    struct work work = entered->work;
    struct text bytes;
    if (memchr(path.bytes, '\0', path.length) != NULL) {
        return work_fail_literal(work, "ValueError", "embedded null byte");
    }
    if (!file_read(work.arena, path.bytes, &bytes, work.failure) ||
        !header_names_of(work, entered->names, pytext_decode(work.arena, bytes), found)) {
        return fail_unreadable(work, path);
    }
    return true;
}

static const struct id_map *names_of_header(struct entered_names *entered, struct text path)
{
    unsigned path_name = names_add(entered->names, path);
    if (!id_map_has(&entered->by_path, path_name)) {
        struct id_map names = {{NULL, 0, 0}, NULL, 0};
        if (!read_names(entered, names_spelling(entered->names, path_name), &names)) {
            return NULL;
        }
        id_map_add(entered->work.arena, &entered->by_path, path_name, (unsigned)entered->headers.count);
        struct id_map *fresh = list_add(entered->work.arena, &entered->headers, sizeof *fresh);
        *fresh = names;
    }
    const struct id_map *headers = entered->headers.items;
    return &headers[*id_map_value(&entered->by_path, path_name)];
}

bool entered_names_have(struct entered_names *entered, struct text path, struct text name, bool *found)
{
    const struct id_map *names = names_of_header(entered, path);
    unsigned path_name = names_find(entered->names, name);
    *found = names != NULL && path_name != NAME_NONE && id_map_has(names, path_name);
    return names != NULL;
}
