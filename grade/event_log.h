#ifndef RIGOR_EVENT_LOG_H
#define RIGOR_EVENT_LOG_H

#include "arena.h"
#include "failure.h"
#include "json.h"

struct event_summary {
    size_t executed;
    size_t cached;
    struct json_value *platforms;
    struct text farm_failure;
};

bool event_log_read(struct arena *arena, const char *path, struct event_summary *summary, struct failure *failure);

#endif
