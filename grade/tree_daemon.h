#ifndef RIGOR_TREE_DAEMON_H
#define RIGOR_TREE_DAEMON_H

#include "grading.h"

const char *tree_path(const struct grading *grading, const char *tree, const char *name);
const char *tree_buck(const struct grading *grading, const char *tree);
bool tree_daemon_stop(const struct grading *grading, const char *tree, size_t *left);
bool tree_daemon_require_stopped(const struct grading *grading, const char *tree, size_t left);

#endif
