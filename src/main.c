#include "commands.h"
#include "grade_command.h"

int main(int argument_count, char **arguments)
{
    return commands_main(argument_count, arguments, &grade_command);
}
