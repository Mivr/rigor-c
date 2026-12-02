#ifndef RIGOR_WORK_DIRECTORY_H
#define RIGOR_WORK_DIRECTORY_H

#include "grading.h"

bool work_directory_prepare(const struct grading *grading);
bool work_directory_seal(const struct grading *grading);

#endif
