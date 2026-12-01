#include "failure.h"

void failure_clear(struct failure *failure)
{
    failure->raised = false;
    failure->kind = "";
    failure->message = text_of("");
}

bool failure_raise(struct failure *failure, const char *kind, struct text message)
{
    if (!failure->raised) {
        failure->raised = true;
        failure->kind = kind;
        failure->message = message;
    }
    return false;
}
