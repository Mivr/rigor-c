#include "pem2c.h"
#include "tool_start.h"

int main(int argument_count, char **arguments)
{
    return tool_start(argument_count, arguments, pem2c_run);
}
