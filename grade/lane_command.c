#include "lane_command.h"

#include "directory.h"
#include "files.h"
#include "gate_checkout.h"
#include "gate_files.h"
#include "interrupts.h"
#include "lane.h"
#include "native_text.h"
#include "standard_files.h"
#include "tree_daemon.h"
#include "untouched.h"
#include "work_directory.h"

#include <stdlib.h>
#include <string.h>

enum { LANE_MODULES, LANE_PRODUCT, LANE_REPOSITORY, LANE_HEAD, LANE_WORK, LANE_UNCACHED, LANE_APPROVALS, LANE_SIGNERS, LANE_OPTIONS };

static const struct option_spec lane_options[LANE_OPTIONS] = {
    {"MODULE", OPTION_WORDS, 1, true}, {"--product", OPTION_VALUE, 1, true},    {"--repo", OPTION_VALUE, 1, false},
    {"--head", OPTION_VALUE, 1, false}, {"--work", OPTION_VALUE, 1, false},     {"--uncached", OPTION_FLAG, 0, false},
    {"--approvals", OPTION_VALUE, 1, false}, {"--allowed-signers", OPTION_VALUE, 1, false}};

static const struct option_parser lane_parser = {"rigor lane-mutants",
                                                 "usage: rigor lane-mutants [-h] --product PRODUCT [--repo REPO] [--head HEAD]\n"
                                                 "                          [--work WORK] [--uncached] [--approvals APPROVALS]\n"
                                                 "                          [--allowed-signers ALLOWED_SIGNERS]\n"
                                                 "                          MODULE [MODULE ...]\n",
                                                 lane_options, LANE_OPTIONS};

static bool is_label_byte(char byte)
{
    return (byte >= 'a' && byte <= 'z') || (byte >= 'A' && byte <= 'Z') || (byte >= '0' && byte <= '9') || (byte != '\0' && strchr("_.+-", byte) != NULL);
}

static size_t name_length(struct text label, size_t start, bool with_slash)
{
    size_t end = start;
    while (end < label.length && (is_label_byte(label.bytes[end]) || (with_slash && label.bytes[end] == '/'))) {
        end++;
    }
    return end - start;
}

static bool is_root_label(struct text given)
{
    size_t end = 2 + name_length(given, 2, true);
    if (end == given.length) {
        return true;
    }
    size_t name = given.bytes[end] == ':' ? name_length(given, end + 1, false) : 0;
    return name > 0 && end + 1 + name == given.length;
}

static struct text with_name(struct arena *arena, struct text package)
{
    struct buffer full;
    buffer_start(&full, arena);
    buffer_add_text(&full, package);
    buffer_add_byte(&full, ':');
    buffer_add_text(&full, text_after_last(package, '/'));
    return buffer_text(&full);
}

static bool read_label(const struct grading *grading, struct text given, struct text *label)
{
    struct text package = given;
    if (!text_starts_with(given, text_of("//")) || !is_root_label(given)) {
        return grading_refuse(grading, "not a target label of the product: ", given);
    }
    while (package.length > 0 && package.bytes[package.length - 1] == '/') {
        package.length--;
    }
    bool is_named = memchr(given.bytes, ':', given.length) != NULL;
    *label = is_named || package.length == 0 ? given : with_name(grading->arena, package);
    return is_named || package.length > 0 || grading_refuse(grading, "no package in ", given);
}

static bool read_modules(const struct command *command, struct lane *lane)
{
    const struct grading *grading = lane->grade.grading;
    lane->wanted.items = arena_allocate(grading->arena, (command->options.count + 1) * sizeof *lane->wanted.items);
    for (size_t i = 0; i < command->options.count; i++) {
        const struct option_use *use = &command->options.uses[i];
        if (use->option != LANE_MODULES) {
            continue;
        }
        struct text given = native_text_decode(grading->arena, use->values[0]);
        if (!read_label(grading, given, &lane->wanted.items[lane->wanted.count++])) {
            return false;
        }
    }
    return true;
}

static bool read_work(const struct command *command, struct grading *grading)
{
    const char *given = command_option(command, LANE_WORK);
    const char *scratch = getenv("TMPDIR");
    if (given != NULL) {
        return files_absolute(grading->arena, given, &grading->work, grading->failure);
    }
    const char *lanes = directory_join(grading->arena, scratch == NULL ? "/var/tmp" : scratch, text_of("lane-mutants"));
    const char *work = directory_join(grading->arena, lanes, text_after_last(text_of(grading->options.repository), '/'));
    return files_absolute(grading->arena, work, &grading->work, grading->failure);
}

static bool read_places(const struct command *command, struct grading *grading)
{
    const char *repository = command_option(command, LANE_REPOSITORY);
    const char *approvals = command_option(command, LANE_APPROVALS);
    const struct signing signing = {grading->arena, grading->failure};
    grading->sources.allowed_signers = command_option(command, LANE_SIGNERS);
    return files_absolute(grading->arena, repository == NULL ? "." : repository, &grading->options.repository, grading->failure) &&
           files_absolute(grading->arena, command_option(command, LANE_PRODUCT), &grading->sources.product, grading->failure) &&
           (approvals == NULL || files_absolute(grading->arena, approvals, &grading->sources.approvals, grading->failure)) &&
           (grading->sources.allowed_signers != NULL || gate_files_path(signing, "allowed_signers", &grading->sources.allowed_signers)) &&
           gate_files_path(signing, "human_signers", &grading->sources.human_signers) && read_work(command, grading);
}

static bool require_committed(const struct grading *grading)
{
    struct git git = grading_git(grading, grading->options.repository);
    struct text words[] = {text_of("status"), text_of("--porcelain=v1"), text_of("-z"), text_of("--untracked-files=no")};
    struct text changed;
    if (!git_output(&git, (struct git_words){words, sizeof words / sizeof words[0]}, &changed)) {
        return false;
    }
    struct text place = native_text_decode(grading->arena, grading->options.repository);
    return changed.length == 0 ||
           failure_raise(grading->failure, "InternalError",
                         buffer_wrapped(grading->arena, "", place, " has uncommitted changes to tracked files: commit them (the grade grades commits)"));
}

static bool read_options(struct command *command, struct lane *lane)
{
    struct grading *grading = lane->grade.grading;
    const char *head = command_option(command, LANE_HEAD);
    grading->command = command;
    grading->statuses = json_new(grading->arena, JSON_OBJECT);
    grading->options.tier = text_of("nightly");
    grading->options.cell = text_of("product");
    grading->options.allow_dirty = true;
    grading->options.uncached = options_has(&command->options, LANE_UNCACHED);
    grading->options.head = head == NULL ? "HEAD" : head;
    return read_modules(command, lane) && read_places(command, grading) && (head != NULL || require_committed(grading)) &&
           product_load(&command->context, grading->sources.product, &grading->product);
}

static bool start(struct command *command, struct lane *lane)
{
    struct grading *grading = lane->grade.grading;
    interrupts_catch();
    return standard_files_open_missing(grading->arena, grading->failure) && read_options(command, lane) && gate_checkout_find(grading) &&
           work_directory_open(grading) && work_directory_seal(grading) && work_directory_clear(grading);
}

static bool conclude(const struct lane *lane, size_t left, int *exit_code)
{
    const struct grading *grading = lane->grade.grading;
    return tree_daemon_require_stopped(grading, "tree", left) && untouched_require(grading, lane->grade.files[0]) && lane_report(lane, exit_code);
}

static bool run_lane(struct command *command, int *exit_code)
{
    struct arena *arena = command_arena(command);
    struct grading *grading = arena_allocate(arena, sizeof *grading);
    struct lane *lane = arena_allocate(arena, sizeof *lane);
    size_t left = 0;
    memset(grading, 0, sizeof *grading);
    memset(lane, 0, sizeof *lane);
    grading->arena = arena;
    grading->failure = command_failure(command);
    lane->grade.grading = grading;
    if (!start(command, lane)) {
        return false;
    }
    bool is_measured = lane_measure(lane) && lane_judge(lane);
    bool is_interrupted = interrupts_end() && is_measured;
    bool is_quiet = tree_daemon_stop(grading, "tree", &left);
    return is_measured && is_quiet && (is_interrupted ? grading_refuse(grading, "interrupted", text_of("")) : conclude(lane, left, exit_code));
}

const struct command_entry lane_command = {"lane-mutants", NULL, &lane_parser, NULL, run_lane};
