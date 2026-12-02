#ifndef RIGOR_ARCHIVE_H
#define RIGOR_ARCHIVE_H

#include "buffer.h"
#include "failure.h"

struct archive {
    struct buffer bytes;
};

void archive_start(struct archive *archive, struct arena *arena);
void archive_add_file(struct archive *archive, struct text path, struct text data);
void archive_add_directory(struct archive *archive, struct text path);
struct text archive_finish(struct archive *archive);
bool archive_add_tree(struct archive *archive, const char *directory, struct failure *failure);

#endif
