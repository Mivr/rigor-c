#include "rename_map.h"
#include "tool_start.h"

int main(int argument_count, char **arguments)
{
    return tool_start(argument_count, arguments, rename_map_run);
}
