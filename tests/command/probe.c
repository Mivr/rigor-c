#include "baselines_apply.h"
#include "baselines_snapshot.h"
#include "child.h"
#include "command.h"
#include "cli.h"
#include "native_text.h"

#include <stdio.h>
#include <string.h>

static const struct option_spec probe_options[] = {{"--request", OPTION_VALUE, 1, true}};
static const struct option_parser probe_parser = {"probe", "usage: probe NAME --request REQUEST\n", probe_options, 1};

static bool read_request(struct command *command, struct json_value **request)
{
    return judge_read_json(&command->context, command_option(command, 0), request);
}

static const char *path_of(struct command *command, const struct json_value *request, const char *key)
{
    const struct json_value *value = json_get_literal(request, key);
    bool absent = value == NULL || value->kind != JSON_STRING;
    return absent ? NULL : arena_copy(command_arena(command), value->string.bytes, value->string.length);
}

static struct text text_member(const struct json_value *request, const char *key)
{
    const struct json_value *value = json_get_literal(request, key);
    return value == NULL ? text_of("") : value->string;
}

static bool print_bytes(struct command *command, struct text bytes)
{
    buffer_add_text(&command->out, bytes);
    return true;
}

static bool run_snapshot(struct command *command, int *exit_code)
{
    struct json_value *request = NULL;
    struct text digest;
    struct pyaccess access = {command_arena(command), command_failure(command)};
    *exit_code = EXIT_PASS;
    return read_request(command, &request) &&
           baselines_snapshot(access, path_of(command, request, "product"), path_of(command, request, "destination"), &digest) &&
           print_bytes(command, digest);
}

static bool run_apply(struct command *command, int *exit_code)
{
    struct json_value *request = NULL;
    struct text bytes;
    *exit_code = EXIT_PASS;
    if (!read_request(command, &request)) {
        return false;
    }
    const struct json_value *given = json_get_literal(request, "result");
    struct gate_result result = {text_member(given, "gate"), json_get_literal(given, "findings"), json_get_literal(given, "metadata")};
    struct baseline_grade grade = {path_of(command, request, "baselines"), path_of(command, request, "approvals"),
                                   path_of(command, request, "resolved"), text_member(request, "product"), text_member(request, "head")};
    return baselines_apply(&command->context, &grade, &result) &&
           result_bytes(command_arena(command), &result, &bytes, command_failure(command)) && print_bytes(command, bytes);
}

static const struct command_entry probes[] = {{"baselines-snapshot", NULL, &probe_parser, NULL, run_snapshot},
                                              {"baselines-apply", NULL, &probe_parser, NULL, run_apply}};

int main(int argument_count, char **arguments)
{
    const struct options_parent parent = {"probe", "usage: probe NAME\n", NULL};
    child_seal_descriptors();
    for (size_t i = 0; argument_count > 1 && i < sizeof probes / sizeof probes[0]; i++) {
        if (strcmp(arguments[1], probes[i].name) == 0) {
            return command_execute(&probes[i], &parent, (struct arguments){arguments + 2, (size_t)argument_count - 2});
        }
    }
    fputs("probe: no such probe\n", stderr);
    return EXIT_ERROR;
}
