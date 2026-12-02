#include "structure.h"

#include "tool.h"

#include <string.h>

static bool fail_mode(struct work work, const char *mode)
{
    struct buffer message;
    buffer_start(&message, work.arena);
    buffer_add_string(&message, "structure_scan.py: error: ");
    if (mode == NULL) {
        buffer_add_string(&message, "the following arguments are required: mode");
    } else {
        buffer_add_string(&message, "argument mode: invalid choice: '");
        buffer_add_string(&message, mode);
        buffer_add_string(&message, "' (choose from 'unit', 'combine')");
    }
    return work_fail(work, "UsageError", &message);
}

static bool is_caught(const struct failure *failure)
{
    static const char *const kinds[] = {"ScanError",         "KeyError",           "FileNotFoundError", "PermissionError",
                                        "IsADirectoryError", "NotADirectoryError", "FileExistsError",   "OSError"};
    for (size_t i = 0; i < sizeof kinds / sizeof kinds[0]; i++) {
        if (strcmp(failure->kind, kinds[i]) == 0) {
            return true;
        }
    }
    return tool_is_value_error(failure);
}

static void explain(struct work work)
{
    struct buffer message;
    struct failure problem = *work.failure;
    if (!is_caught(&problem)) {
        return;
    }
    buffer_start(&message, work.arena);
    buffer_add_string(&message, "structure_scan: ");
    buffer_add_string(&message, problem.kind);
    buffer_add_string(&message, ": ");
    buffer_add_text(&message, problem.message);
    failure_clear(work.failure);
    work_fail(work, "SystemExit", &message);
}

enum tool_exit structure_scan_main(struct work work, int argument_count, char **arguments)
{
    const char *mode = argument_count < 1 ? NULL : arguments[0];
    bool done = false;
    if (mode != NULL && strcmp(mode, "unit") == 0) {
        done = structure_unit(work, argument_count - 1, arguments + 1);
    } else if (mode != NULL && strcmp(mode, "combine") == 0) {
        done = structure_combine(work, argument_count - 1, arguments + 1);
    } else {
        fail_mode(work, mode);
    }
    if (done) {
        return TOOL_DONE;
    }
    explain(work);
    tool_report(work.failure);
    return TOOL_FAILED;
}
