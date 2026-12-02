#include "test_run.h"

#include "file_io.h"
#include "normalise.h"
#include "process.h"
#include "pytext.h"
#include "scratch.h"
#include "timed_process.h"
#include "tool_error.h"

#include <stdio.h>

const double test_run_longest = 180;
static const double baseline_factor = 20;
static const double shortest_limit = 5;

struct run_files {
    const char *binary;
    const char *results;
};

double test_run_adaptive_limit(double wall, bool timed_out)
{
    double limit = baseline_factor * wall > shortest_limit ? baseline_factor * wall : shortest_limit;
    return timed_out || limit > test_run_longest ? test_run_longest : limit;
}

static bool link_binary(struct work work, const struct list *command, const char *binary)
{
    struct list words = {NULL, 0, 0};
    for (size_t i = 0; i < command->count; i++) {
        list_add_text(work.arena, &words, list_text(command, i));
    }
    list_add_text(work.arena, &words, text_of("-o"));
    list_add_text(work.arena, &words, text_of(binary));
    struct finished_process finished;
    if (!process_run(work, &words, &finished)) {
        return false;
    }
    if (finished.return_code == 0) {
        return true;
    }
    fwrite(finished.errors.bytes, 1, finished.errors.length, stderr);
    return tool_exit_status(work, "tool.py: linking failed with status ", finished.return_code);
}

static bool read_results(struct work work, const char *path, struct json_value **results)
{
    *results = json_new(work.arena, JSON_NULL);
    struct text contents;
    if (!file_is_regular(path)) {
        return true;
    }
    if (!file_read(work.arena, path, &contents, work.failure)) {
        return false;
    }
    if (!normalise_results(work, pytext_decode(work.arena, contents), &contents)) {
        return false;
    }
    *results = json_string(work.arena, contents);
    return true;
}

static bool run_binary(struct work work, const struct run_files *files, struct test_run *run, struct json_value **record)
{
    const char *const arguments[] = {files->binary, "--seed", "1", "--out", files->results, NULL};
    struct timed_process process = {.limit = run->limit};
    struct json_value *results = NULL;
    if (!timed_process_run(work, arguments, &process) || !read_results(work, files->results, &results)) {
        return false;
    }
    run->wall = process.wall;
    *record = json_new(work.arena, JSON_OBJECT);
    json_put_literal(work.arena, *record, "rc", json_integer(work.arena, normalise_status(process.status, process.timed_out)));
    json_put_literal(work.arena, *record, "results", results);
    json_put_literal(work.arena, *record, "timed_out", json_boolean(work.arena, process.timed_out));
    return true;
}

bool test_run(struct work work, struct test_run *run, struct json_value **record)
{
    struct text scratch;
    if (!scratch_open(work, &scratch)) {
        return false;
    }
    struct run_files files = {scratch_path(work.arena, scratch, "bin"), scratch_path(work.arena, scratch, "results.jsonl")};
    bool done = link_binary(work, run->command, files.binary) && run_binary(work, &files, run, record);
    bool closed = scratch_close(work, scratch);
    return done && closed;
}
