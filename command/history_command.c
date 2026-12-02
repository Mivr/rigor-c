#include "history_command.h"

#include "cli.h"
#include "directory.h"
#include "file_io.h"
#include "history.h"

enum { REPOSITORY, BASE, HEAD, PRODUCT, DIRECTORY, OPTIONS };

static const struct option_spec options[] = {{"--repo", OPTION_VALUE, 1, true},
                                             {"--base", OPTION_VALUE, 1, true},
                                             {"--head", OPTION_VALUE, 1, true},
                                             {"--product", OPTION_VALUE, 1, false},
                                             {"--dir", OPTION_VALUE, 1, true}};

static const struct option_parser parser = {"rigor gitfacts",
                                            "usage: rigor gitfacts [-h] --repo REPO --base BASE --head HEAD\n"
                                            "                      [--product PRODUCT] --dir DIR\n",
                                            options, OPTIONS};

static bool refuse_interfaces(struct command *command, const char *product)
{
    struct arena *arena = command_arena(command);
    const char *path = directory_join(arena, path_parent(arena, product), text_of("decoupling.toml"));
    if (!file_is_regular(path)) {
        return true;
    }
    return failure_raise(command_failure(command), "NotImplementedError", text_of("decoupling.toml: frozen interfaces are not read yet"));
}

static bool read_product(struct command *command, struct product_config *config, const struct product_config **product)
{
    const char *path = command_option(command, PRODUCT);
    *product = NULL;
    if (path == NULL || path[0] == '\0') {
        return true;
    }
    *product = config;
    return product_load(&command->context, path, config) && refuse_interfaces(command, path);
}

static bool report(struct command *command, const struct history *history)
{
    struct buffer line;
    command_message(command, &line);
    buffer_add_string(&line, "gitfacts: ");
    buffer_add_unsigned(&line, history->changed->count);
    buffer_add_string(&line, " changed paths, ");
    buffer_add_unsigned(&line, history->blobs.names.count);
    buffer_add_string(&line, " blobs in ");
    buffer_add_text(&line, command_option_text(command, DIRECTORY));
    return command_print(command, &line);
}

static bool run(struct command *command, int *exit_code)
{
    struct git git = {command_arena(command), command_failure(command), command_option(command, REPOSITORY)};
    struct product_config config;
    const struct product_config *product = NULL;
    struct git_range range;
    struct history history;
    *exit_code = EXIT_PASS;
    return read_product(command, &config, &product) && git_resolve_commit(&git, command_option(command, HEAD), &range.head) &&
           git_resolve_commit(&git, command_option(command, BASE), &range.base) && history_read(&git, range, product, &history) &&
           history_write(judge_access(&command->context), command_option(command, DIRECTORY), &history) && report(command, &history);
}

const struct command_entry gitfacts_command = {"gitfacts", NULL, &parser, NULL, run};
