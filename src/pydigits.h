#ifndef RIGOR_PYDIGITS_H
#define RIGOR_PYDIGITS_H

#include "pyaccess.h"

bool pydigits_are(struct text value);
bool pydigits_integer(struct pyaccess access, struct text value, struct text *digits);

#endif
