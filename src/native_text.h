#ifndef RIGOR_NATIVE_TEXT_H
#define RIGOR_NATIVE_TEXT_H

#include "buffer.h"

struct text native_text_decode(struct arena *arena, const char *native);
void native_text_print_error(struct arena *arena, struct text line);

#endif
