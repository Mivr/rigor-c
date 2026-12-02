#ifndef RIGOR_PO_READ_H
#define RIGOR_PO_READ_H

#include "json.h"
#include "work.h"

struct po_file {
    struct text name;
    struct text data;
};

struct po_entry {
    struct text msgid;
    struct text msgstr;
    size_t line;
};

struct po_entries {
    struct po_entry *items;
    size_t count;
    struct json_value *positions;
};

bool po_read(struct work work, const struct po_file *file, struct po_entries *entries);
const struct po_entry *po_find(const struct po_entries *entries, struct text msgid);

#endif
