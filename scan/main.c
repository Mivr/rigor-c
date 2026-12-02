#include "tool.h"

#include <stdio.h>
#include <string.h>

struct tool {
    const char *name;
    enum tool_exit (*run)(struct work work, int argument_count, char **arguments);
};

static const struct tool tools[] = {
    {"cscan", cscan_main},
    {"facts_modes", facts_modes_main},
    {"facts_inert", facts_inert_main},
    {"tp_facts", tp_facts_main},
    {"structure_scan", structure_scan_main},
};

static const struct tool *find_tool(const char *name)
{
    for (size_t i = 0; i < sizeof tools / sizeof tools[0]; i++) {
        if (strcmp(tools[i].name, name) == 0) {
            return &tools[i];
        }
    }
    return NULL;
}

int main(int argument_count, char **arguments)
{
    const struct tool *tool = argument_count < 2 ? NULL : find_tool(arguments[1]);
    if (tool == NULL) {
        fputs("usage: rigor-scan (cscan | facts_modes | facts_inert | tp_facts | structure_scan) ARGUMENT...\n", stderr);
        return TOOL_MISUSED;
    }
    struct arena arena;
    struct failure failure;
    arena_open(&arena);
    failure_clear(&failure);
    struct work work = {&arena, &failure};
    int code = (int)tool->run(work, argument_count - 2, arguments + 2);
    arena_close(&arena);
    return code;
}
