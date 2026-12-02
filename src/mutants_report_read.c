#include "mutants_report.h"

#include "buffer.h"
#include "pyrepr.h"

static const char *const run_keys[] = {"rc", "timed_out", "results"};

struct report_part report_part_of(const char *name)
{
    struct report_part part = {name, {"", 0}, ""};
    return part;
}

static void start_message(const struct report_reader *reader, struct report_part part, struct buffer *message)
{
    buffer_start(message, reader->context->arena);
    buffer_add_string(message, reader->path);
    buffer_add_string(message, ": ");
    buffer_add_string(message, part.before);
    buffer_add_text(message, part.ident);
    buffer_add_string(message, part.after);
}

bool report_fail(const struct report_reader *reader, struct report_part part, const char *why)
{
    struct buffer message;
    start_message(reader, part, &message);
    buffer_add_string(&message, why);
    return judge_internal_error(reader->context, buffer_text(&message));
}

bool report_bad(const struct report_reader *reader, struct report_part part, const char *why, const struct json_value *value)
{
    struct buffer message;
    start_message(reader, part, &message);
    buffer_add_string(&message, why);
    pyrepr_value(&message, value);
    return judge_internal_error(reader->context, buffer_text(&message));
}

bool report_exact(const struct report_reader *reader, const struct json_value *value, struct name_list keys, struct report_part part)
{
    if (pycheck_exact_keys(value, keys)) {
        return true;
    }
    struct buffer message;
    start_message(reader, part, &message);
    buffer_add_string(&message, " must be an object with exactly the keys ");
    pycheck_sorted_names(&message, keys);
    return judge_internal_error(reader->context, buffer_text(&message));
}

bool report_text(const struct report_reader *reader, const struct json_value *value, struct report_part part, struct text *text)
{
    if (value->kind != JSON_STRING) {
        return report_fail(reader, part, " must be a string");
    }
    *text = value->string;
    return true;
}

bool report_field(const struct report_reader *reader, const struct json_value *entry, const char *key)
{
    struct text ignored;
    return report_text(reader, json_get_literal(entry, key), report_part_of(key), &ignored);
}

bool report_refuse(const struct report_reader *reader, const char *why)
{
    return report_fail(reader, report_part_of(why), "");
}

bool report_refuse_value(const struct report_reader *reader, const char *why, const struct json_value *value)
{
    return report_bad(reader, report_part_of(why), "", value);
}

bool report_integer(const struct report_reader *reader, const struct json_value *value, struct report_part part)
{
    return value->kind == JSON_INTEGER || report_fail(reader, part, " must be an integer");
}

bool report_digest(const struct report_reader *reader, const struct json_value *info, struct report_part part, struct object_digest *digest)
{
    const struct json_value *status = json_get_literal(info, "status");
    digest->compiled = json_is_string(status, "ok");
    if (!digest->compiled && !json_is_string(status, "unviable")) {
        return report_bad(reader, part, ": bad compile status ", status);
    }
    if (!report_text(reader, json_get_literal(info, "hash"), part, &digest->hash)) {
        return false;
    }
    if (digest->compiled != regex_fullmatch(&reader->patterns->hash, digest->hash)) {
        return report_fail(reader, part, ": hash does not match status");
    }
    return true;
}

bool report_run(const struct report_reader *reader, const struct json_value *run, struct report_part part)
{
    struct text ignored;
    struct name_list keys = {run_keys, sizeof run_keys / sizeof run_keys[0]};
    if (run->kind == JSON_OBJECT && run->count == 1 && json_get_literal(run, "killed_by") != NULL) {
        return report_text(reader, json_get_literal(run, "killed_by"), part, &ignored);
    }
    if (!report_exact(reader, run, keys, part)) {
        return false;
    }
    const struct json_value *timed_out = json_get_literal(run, "timed_out");
    const struct json_value *results = json_get_literal(run, "results");
    if (timed_out->kind != JSON_TRUE && timed_out->kind != JSON_FALSE) {
        return report_fail(reader, part, ": timed_out must be a boolean");
    }
    if (results->kind != JSON_NULL && !report_text(reader, results, part, &ignored)) {
        return false;
    }
    return report_integer(reader, json_get_literal(run, "rc"), part);
}
