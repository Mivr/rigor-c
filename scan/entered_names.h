#ifndef RIGOR_SCAN_ENTERED_NAMES_H
#define RIGOR_SCAN_ENTERED_NAMES_H

#include "id_map.h"
#include "names.h"

struct entered_names {
    struct work work;
    struct names *names;
    struct id_map by_path;
    struct list headers;
};

bool entered_names_have(struct entered_names *entered, struct text path, struct text name, bool *found);

#endif
