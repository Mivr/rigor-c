#include "pem2c.h"

#include "file_io.h"
#include "native_text.h"
#include "output_file.h"
#include "pyrepr.h"
#include "pytext.h"
#include "refusal.h"
#include "regex.h"

#include <string.h>

static const char begin[] = "-----BEGIN ";
static const char end[] = "-----END ";
static const char dashes[] = "-----\n";

struct pem {
    const char *path;
    struct text name;
};

struct embedding {
    struct arena *arena;
    struct failure *failure;
    struct pem *files;
    size_t count;
};

static bool ends_line(char byte)
{
    return byte != '\0' && strchr("\n\r\v\f\x1c\x1d\x1e", byte) != NULL;
}

static size_t line_end(struct text data, size_t start)
{
    size_t stop = start;
    while (stop < data.length && !ends_line(data.bytes[stop])) {
        stop++;
    }
    if (stop + 1 < data.length && data.bytes[stop] == '\r' && data.bytes[stop + 1] == '\n') {
        stop++;
    }
    return stop < data.length ? stop + 1 : stop;
}

static struct text without_notes(struct arena *arena, struct text data)
{
    struct buffer body;
    buffer_start(&body, arena);
    for (size_t start = 0; start < data.length; start = line_end(data, start)) {
        if (data.bytes[start] != '#') {
            buffer_add_text(&body, text_slice(data, start, line_end(data, start)));
        }
    }
    return buffer_text(&body);
}

static bool pass(struct text *rest, struct text wanted)
{
    bool is_there = text_starts_with(*rest, wanted);
    *rest = is_there ? text_from(*rest, wanted.length) : *rest;
    return is_there;
}

static struct text pass_run(struct text *rest, const char *pattern, struct arena *arena)
{
    struct regex run;
    struct regex_found found = {.start = 0};
    bool is_there = regex_compile(arena, pattern, &run) && regex_search(arena, &run, *rest, &found) && found.start == 0;
    struct text passed = text_slice(*rest, 0, is_there ? found.end : 0);
    *rest = text_from(*rest, passed.length);
    return passed;
}

static bool pass_block(struct text *rest, struct text *label, struct arena *arena)
{
    if (!pass(rest, text_of(begin))) {
        return false;
    }
    *label = pass_run(rest, "[A-Z ]+", arena);
    return label->length > 0 && pass(rest, text_of(dashes)) && pass_run(rest, "(?:[A-Za-z0-9+/=]+\n)+", arena).length > 0 &&
           pass(rest, text_of(end)) && pass(rest, *label) && pass(rest, text_of(dashes));
}

static bool refuse_file(const struct embedding *embedding, const struct pem *file, const char *why)
{
    struct text path = buffer_wrapped(embedding->arena, "embed_pki: ", native_text_decode(embedding->arena, file->path), "");
    return refusal_raise(embedding->arena, embedding->failure, path, why);
}

static bool check_blocks(const struct embedding *embedding, const struct pem *file, struct text body)
{
    struct text rest = body;
    bool known = true;
    while (rest.length > 0) {
        struct text label = text_of("");
        if (!pass_block(&rest, &label, embedding->arena)) {
            return refuse_file(embedding, file, " is not made of whole PEM blocks");
        }
        known = known && (text_is(label, "CERTIFICATE") || text_is(label, "PRIVATE KEY"));
    }
    if (body.length == 0) {
        return refuse_file(embedding, file, " is not made of whole PEM blocks");
    }
    return known || refuse_file(embedding, file, " has an unexpected PEM label");
}

static void add_identifier(struct buffer *out, struct text name)
{
    size_t length = name.length - strlen(".pem");
    for (size_t i = 0; i < length; i++) {
        buffer_add_byte(out, name.bytes[i] == '.' ? '_' : name.bytes[i]);
    }
}

static void add_literal(struct buffer *out, struct text body)
{
    for (size_t start = 0; start < body.length; start = line_end(body, start)) {
        buffer_add_string(out, start == 0 ? "    \"" : "\n    \"");
        buffer_add_text(out, text_slice(body, start, line_end(body, start) - 1));
        buffer_add_string(out, "\\n\"");
    }
    buffer_add_string(out, ";\n");
}

static bool is_ascii(struct text data)
{
    bool plain = true;
    for (size_t i = 0; i < data.length; i++) {
        plain = plain && (data.bytes[i] & 0x80) == 0;
    }
    return plain;
}

static bool check_name(const struct embedding *embedding, const struct pem *file)
{
    struct buffer message;
    if (regex_matches(embedding->arena, "[a-z0-9_]+(?:\\.[a-z0-9_]+)*\\.pem", file->name)) {
        return true;
    }
    buffer_start(&message, embedding->arena);
    buffer_add_string(&message, "embed_pki: unexpected file name ");
    pyrepr_text(&message, file->name);
    return refusal_raise(embedding->arena, embedding->failure, buffer_text(&message), "");
}

static bool add_file(const struct embedding *embedding, const struct pem *file, struct buffer *out)
{
    struct text data;
    if (!check_name(embedding, file) || !file_read(embedding->arena, file->path, &data, embedding->failure)) {
        return false;
    }
    if (!is_ascii(data)) {
        return refuse_file(embedding, file, " is not ASCII");
    }
    struct text body = without_notes(embedding->arena, data);
    if (!check_blocks(embedding, file, body)) {
        return false;
    }
    buffer_add_string(out, "\nstatic const char tls_peer_pem_");
    add_identifier(out, file->name);
    buffer_add_string(out, "[] =\n");
    add_literal(out, body);
    return true;
}

static void sort_files(const struct embedding *embedding)
{
    for (size_t i = 1; i < embedding->count; i++) {
        struct pem moved = embedding->files[i];
        size_t place = i;
        while (place > 0 && text_compare(moved.name, embedding->files[place - 1].name) < 0) {
            embedding->files[place] = embedding->files[place - 1];
            place--;
        }
        embedding->files[place] = moved;
    }
}

static bool embed(const struct embedding *embedding, const char *path)
{
    struct buffer out;
    buffer_start(&out, embedding->arena);
    buffer_add_string(&out, "/* generated by embed_pki.py from the checked-in PEM test data. Throwaway keys. */\n"
                            "#ifndef TLS_PEER_PKI_H\n#define TLS_PEER_PKI_H\n");
    for (size_t i = 0; i < embedding->count; i++) {
        if (!add_file(embedding, &embedding->files[i], &out)) {
            return false;
        }
    }
    buffer_add_string(&out, "\n#endif\n");
    return output_file_write(embedding->arena, path, buffer_text(&out), embedding->failure);
}

int pem2c_run(struct arena *arena, struct arguments arguments)
{
    struct failure failure;
    failure_clear(&failure);
    if (arguments.count < 2) {
        refusal_raise(arena, &failure, text_of("usage: embed_pki.py OUT.h FILE.pem..."), "");
        return refusal_report(arena, &failure);
    }
    struct embedding embedding = {arena, &failure, arena_allocate(arena, arguments.count * sizeof(struct pem)), arguments.count - 1};
    for (size_t i = 0; i < embedding.count; i++) {
        const char *path = arguments.items[i + 1];
        embedding.files[i] = (struct pem){path, text_after_last(native_text_decode(arena, path), '/')};
    }
    sort_files(&embedding);
    embed(&embedding, arguments.items[0]);
    return refusal_report(arena, &failure);
}
