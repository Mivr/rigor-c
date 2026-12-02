#include "json_files.h"

#include "file_io.h"
#include "json_read.h"
#include "json_write.h"
#include "output_file.h"
#include "pytext.h"
#include "sha256.h"

#include <string.h>

struct pyaccess json_access(struct work work)
{
    return (struct pyaccess){work.arena, work.failure};
}

bool json_file_parse(struct work work, struct text contents, struct json_value **value)
{
    const struct text mark = {"\xEF\xBB\xBF", 3};
    struct text body = text_starts(contents, mark) ? text_from(contents, mark.length) : contents;
    return json_parse_loose(work.arena, body, value, work.failure);
}

bool json_parse_line(struct work work, struct text line, struct json_value **value)
{
    *value = NULL;
    if (json_parse_loose(work.arena, line, value, work.failure)) {
        return true;
    }
    *value = NULL;
    if (!failure_is_value_error(work.failure)) {
        return false;
    }
    failure_clear(work.failure);
    return true;
}

bool json_file_read(struct work work, const char *path, struct json_value **value)
{
    struct text contents;
    return file_read(work.arena, path, &contents, work.failure) && json_file_parse(work, contents, value);
}

bool json_file_read_at(struct work work, const struct json_value *path, struct json_value **value)
{
    if (path->kind != JSON_STRING) {
        return pyaccess_raise_typed(json_access(work), "expected str, bytes or os.PathLike object, not ", path, "");
    }
    if (memchr(path->string.bytes, '\0', path->string.length) != NULL) {
        return work_fail_literal(work, "ValueError", "embedded null byte");
    }
    return json_file_read(work, arena_copy(work.arena, path->string.bytes, path->string.length), value);
}

bool json_file_write(struct work work, const char *path, const struct json_value *value)
{
    struct text contents;
    return json_canonical_bytes(work.arena, value, &contents, NULL) && output_file_write(work.arena, path, contents, work.failure);
}

bool json_no_attribute(struct work work, const struct json_value *value, const char *attribute)
{
    struct buffer message;
    buffer_start(&message, work.arena);
    buffer_add_byte(&message, '\'');
    buffer_add_string(&message, json_type_name(value));
    buffer_add_string(&message, "' object has no attribute '");
    buffer_add_string(&message, attribute);
    buffer_add_byte(&message, '\'');
    return work_fail(work, "AttributeError", &message);
}

void json_replace(struct arena *arena, struct json_value *object, struct text key, struct json_value *value)
{
    struct json_value *known = json_get(object, key);
    if (known == NULL) {
        json_put(arena, object, key, value);
    } else {
        *known = *value;
    }
}

bool json_text_at(struct work work, const struct json_value *object, const char *key, struct text *value)
{
    struct json_value *found = NULL;
    if (!pyaccess_key(json_access(work), object, key, &found)) {
        return false;
    }
    *value = found->string;
    return found->kind == JSON_STRING || pyaccess_raise_typed(json_access(work), "'", found, "' object is no string");
}

struct json_value *json_file_hash(struct work work, const char *path)
{
    struct text contents;
    if (!file_read(work.arena, path, &contents, work.failure)) {
        return NULL;
    }
    struct buffer hash;
    buffer_start(&hash, work.arena);
    sha256_hex(&hash, contents);
    struct json_value *record = json_new(work.arena, JSON_OBJECT);
    json_put_literal(work.arena, record, "status", json_literal(work.arena, "ok"));
    json_put_literal(work.arena, record, "hash", json_string(work.arena, buffer_text(&hash)));
    return record;
}
