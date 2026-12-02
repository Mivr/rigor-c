#include "compile_mutant.h"

#include "json_files.h"
#include "latin1.h"
#include "native_text.h"
#include "output_file.h"
#include "process.h"
#include "pytext.h"
#include "tool_error.h"
#include "utf8.h"

#include <stdio.h>

enum { DETAIL_CHARACTERS = 600 };

struct replaced {
    size_t begin;
    size_t end;
    struct text original;
    struct text replacement;
};

static bool read_offset(struct work work, const struct json_value *spec, const char *key)
{
    struct json_value *value = NULL;
    if (!pyaccess_key(json_access(work), spec, key, &value)) {
        return false;
    }
    bool plain = value->kind == JSON_INTEGER && value->digits.length == 0 && value->integer >= 0;
    return plain || work_fail_literal(work, "TypeError", "the offsets of a mutant are no slice of the source");
}

static size_t offset_at(const struct json_value *spec, const char *key)
{
    return (size_t)json_get_literal(spec, key)->integer;
}

static bool refuse_stale(struct work work, const struct json_value *spec)
{
    struct buffer message;
    buffer_start(&message, work.arena);
    buffer_add_string(&message, "tool.py: the source no longer matches the mutant list at [");
    buffer_add_unsigned(&message, offset_at(spec, "begin"));
    buffer_add_string(&message, ", ");
    buffer_add_unsigned(&message, offset_at(spec, "end"));
    buffer_add_byte(&message, ')');
    return tool_exit(work, &message);
}

static size_t clip(size_t offset, size_t length)
{
    return offset < length ? offset : length;
}

static bool read_replaced(struct work work, const struct json_value *spec, struct text data, struct replaced *replaced)
{
    struct text original;
    struct text replacement;
    if (!read_offset(work, spec, "begin") || !read_offset(work, spec, "end") || !json_text_at(work, spec, "original", &original) ||
        !latin1_encode(work, original, &replaced->original)) {
        return false;
    }
    replaced->begin = clip(offset_at(spec, "begin"), data.length);
    replaced->end = clip(offset_at(spec, "end"), data.length);
    size_t stop = replaced->end > replaced->begin ? replaced->end : replaced->begin;
    if (!text_equal(text_slice(data, replaced->begin, stop), replaced->original)) {
        return refuse_stale(work, spec);
    }
    return json_text_at(work, spec, "replacement", &replacement) && latin1_encode(work, replacement, &replaced->replacement);
}

static bool write_mutated(struct work work, const struct compilation *compilation, const struct replaced *replaced)
{
    struct buffer mutated;
    buffer_start(&mutated, work.arena);
    buffer_add_text(&mutated, text_slice(compilation->data, 0, replaced->begin));
    buffer_add_text(&mutated, replaced->replacement);
    buffer_add_text(&mutated, text_from(compilation->data, replaced->end));
    return output_file_write(work.arena, compilation->mutated_source, buffer_text(&mutated), work.failure);
}

static size_t escape_length(struct text value, size_t offset)
{
    if (!text_starts(text_from(value, offset), text_of("\x1b["))) {
        return 0;
    }
    size_t end = offset + 2;
    while (end < value.length && ((value.bytes[end] >= '0' && value.bytes[end] <= '9') || value.bytes[end] == ';')) {
        end++;
    }
    return end < value.length && value.bytes[end] == 'm' ? end + 1 - offset : 0;
}

static struct text without_escapes(struct arena *arena, struct text value)
{
    struct buffer out;
    buffer_start(&out, arena);
    for (size_t offset = 0; offset < value.length;) {
        size_t next = text_find(value, text_of("\x1b"), offset);
        buffer_add(&out, value.bytes + offset, next - offset);
        size_t skipped = next < value.length ? escape_length(value, next) : 0;
        if (next < value.length && skipped == 0) {
            buffer_add_byte(&out, value.bytes[next]);
            skipped = 1;
        }
        offset = next + skipped;
    }
    return buffer_text(&out);
}

static struct text directory_prefix(struct arena *arena, struct text path)
{
    size_t length = path.length;
    while (length > 0 && path.bytes[length - 1] != '/') {
        length--;
    }
    size_t stripped = length;
    while (stripped > 0 && path.bytes[stripped - 1] == '/') {
        stripped--;
    }
    return text_concat(arena, text_slice(path, 0, stripped > 0 ? stripped : length), text_of("/"));
}

static struct text first_characters(struct text value, size_t count)
{
    size_t end = 0;
    for (size_t i = 0; i < count && end < value.length; i++) {
        size_t length = 1;
        utf8_decode(value, end, &length);
        end += length;
    }
    return text_slice(value, 0, end);
}

static struct json_value *unviable(struct arena *arena, const struct compilation *compilation, struct text errors)
{
    struct text source = native_text_decode(arena, compilation->mutated_source);
    struct text detail = without_escapes(arena, pytext_decode(arena, errors));
    detail = text_replace_all(arena, detail, directory_prefix(arena, source), text_of(""));
    struct json_value *record = json_new(arena, JSON_OBJECT);
    json_put_literal(arena, record, "status", json_literal(arena, "unviable"));
    json_put_literal(arena, record, "hash", json_literal(arena, ""));
    json_put_literal(arena, record, "detail", json_string(arena, first_characters(detail, DETAIL_CHARACTERS)));
    return record;
}

static bool run_compiler(struct work work, const struct compilation *compilation, struct finished_process *finished)
{
    const char *const added[] = {"-c", compilation->mutated_source, "-o", compilation->object};
    struct list command = {NULL, 0, 0};
    for (size_t i = 0; i < compilation->command->count; i++) {
        list_add_text(work.arena, &command, list_text(compilation->command, i));
    }
    for (size_t i = 0; i < sizeof added / sizeof added[0]; i++) {
        list_add_text(work.arena, &command, text_of(added[i]));
    }
    return process_run(work, &command, finished);
}

static bool record_rejection(struct work work, const struct compilation *compilation, const struct finished_process *finished)
{
    if (finished->return_code < 0 || finished->return_code > 1 || compilation->strict) {
        fwrite(finished->errors.bytes, 1, finished->errors.length, stderr);
        return tool_exit_status(work, "tool.py: the compiler failed with status ", finished->return_code);
    }
    return output_file_write(work.arena, compilation->object, text_of(""), work.failure) &&
           json_file_write(work, compilation->record, unviable(work.arena, compilation, finished->errors));
}

bool compile_mutant(struct work work, const struct json_value *spec, const struct compilation *compilation)
{
    struct replaced replaced;
    struct finished_process finished;
    if (!read_replaced(work, spec, compilation->data, &replaced) || !write_mutated(work, compilation, &replaced) ||
        !run_compiler(work, compilation, &finished)) {
        return false;
    }
    if (finished.return_code != 0) {
        return record_rejection(work, compilation, &finished);
    }
    const struct json_value *record = json_file_hash(work, compilation->object);
    return record != NULL && json_file_write(work, compilation->record, record);
}
