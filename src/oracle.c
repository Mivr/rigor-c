#include "oracle.h"

#include "buffer.h"
#include "sha256.h"

#include <stdlib.h>

const char *const oracle_ports[ORACLE_PORT_COUNT] = {"opener.open",   "store.save", "store.load",     "audit.append",
                                                     "codes.role_of", "coils.read", "volume.free_mb", "sync.note"};

bool oracle_fail(struct judge_context *context, struct text where, struct text why)
{
    struct buffer message;
    buffer_start(&message, context->arena);
    buffer_add_string(&message, "oracle: ");
    buffer_add_text(&message, where);
    buffer_add_string(&message, ": ");
    buffer_add_text(&message, why);
    return judge_internal_error(context, buffer_text(&message));
}

struct text oracle_join(struct arena *arena, const char *before, struct text name, const char *after)
{
    struct buffer joined;
    buffer_start(&joined, arena);
    buffer_add_string(&joined, before);
    buffer_add_text(&joined, name);
    buffer_add_string(&joined, after);
    return buffer_text(&joined);
}

struct text oracle_sha(struct arena *arena, struct text data)
{
    struct buffer digest;
    buffer_start(&digest, arena);
    sha256_hex(&digest, data);
    return buffer_text(&digest);
}

static int compare_ident(const void *key, const void *item)
{
    return text_compare(*(const struct text *)key, ((const struct oracle_trace *)item)->ident);
}

const struct oracle_trace *oracle_find(const struct oracle_traces *traces, struct text ident)
{
    return traces->count == 0 ? NULL : bsearch(&ident, traces->items, traces->count, sizeof *traces->items, compare_ident);
}
