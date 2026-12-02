#ifndef RIGOR_TOML_DOCUMENT_H
#define RIGOR_TOML_DOCUMENT_H

#include "pyaccess.h"

bool toml_document_parse(struct pyaccess access, struct text bytes, struct text where, struct json_value **document);

#endif
