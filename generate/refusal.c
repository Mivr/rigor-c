#include "refusal.h"

#include "native_text.h"
#include "report.h"

#include <string.h>

static const char exit_kind[] = "SystemExit";

bool refusal_raise(struct arena *arena, struct failure *failure, struct text before, const char *after)
{
    return failure_raise(failure, exit_kind, buffer_wrapped(arena, "", before, after));
}

int refusal_report(struct arena *arena, const struct failure *failure)
{
    if (!failure->raised || strcmp(failure->kind, exit_kind) != 0) {
        return report_failure(arena, "", failure);
    }
    native_text_print_error(arena, buffer_wrapped(arena, "", failure->message, "\n"));
    return TOOL_FAILED;
}
