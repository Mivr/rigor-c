#ifndef RIGOR_SCAN_UNICODE_CLASSES_H
#define RIGOR_SCAN_UNICODE_CLASSES_H

#include <stdbool.h>

bool unicode_is_alphanumeric(unsigned long code_point);
bool unicode_is_alphabetic(unsigned long code_point);
bool unicode_is_lowercase(unsigned long code_point);
bool unicode_is_uppercase(unsigned long code_point);
int unicode_decimal_digit(unsigned long code_point);
bool unicode_is_space(unsigned long code_point);

#endif
