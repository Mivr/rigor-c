#include "toolchain_code.h"

struct code_body {
    struct id_map names;
    bool reached;
    struct list watched;
};

static void report_pending(struct toolchain_code *code)
{
    const struct fact *pending = code->pending.items;
    for (size_t i = 0; i < code->pending.count; i++) {
        fact_add(code->names->arena, &code->direct, pending[i].name, pending[i].place);
    }
}

static void lose(struct toolchain_code *code)
{
    code->lost = true;
    report_pending(code);
}

static struct code_body *find_body(const struct toolchain_code *code, unsigned name)
{
    const unsigned *index = id_map_value(&code->body_index, name);
    struct code_body *bodies = code->bodies.items;
    return index == NULL ? NULL : &bodies[*index];
}

static void add_to_bodies(struct toolchain_code *code, const struct list *owners, const struct id_map *values)
{
    const unsigned *names = owners->items;
    struct arena *arena = code->names->arena;
    for (size_t i = 0; i < owners->count; i++) {
        if (id_map_add(arena, &code->body_index, names[i], (unsigned)code->bodies.count)) {
            list_add(arena, &code->bodies, sizeof(struct code_body));
        }
        id_map_add_all(arena, &find_body(code, names[i])->names, values);
    }
}

static void read_initialiser(struct toolchain_code *code)
{
    struct name_span head = span_of(&code->head);
    size_t equals = top_equals(head);
    if (equals == head.count) {
        return;
    }
    struct id_map values = {{NULL, 0, 0}, NULL, 0};
    for (size_t i = equals; i < head.count; i++) {
        if (names_is(code->names, head.names[i], NAME_IDENTIFIER)) {
            id_map_add(code->names->arena, &values, head.names[i], 0);
        }
    }
    struct list owners = declared_in(code->names, span_part(head, 0, equals));
    add_to_bodies(code, &owners, &values);
}

static bool is_assembly(struct name_span head)
{
    size_t start = 0;
    while (start < head.count && head.names[start] == NAME_EXTENSION_MARK) {
        start++;
    }
    unsigned first = start < head.count ? head.names[start] : NAME_NONE;
    return first == NAME_ASM || first == NAME_ASM_PREFIX || first == NAME_ASM_BOTH;
}

static void clear_declaration(struct toolchain_code *code)
{
    code->head.count = 0;
    code->pending.count = 0;
}

static void end_declaration(struct toolchain_code *code)
{
    read_initialiser(code);
    if (is_assembly(span_of(&code->head))) {
        report_pending(code);
    }
    clear_declaration(code);
}

static void open_body(struct toolchain_code *code)
{
    struct id_map empty = {{NULL, 0, 0}, NULL, 0};
    code->opened = owner_of(code->names, span_of(&code->head));
    if (code->opened.kind == OWNER_UNKNOWN) {
        lose(code);
        return;
    }
    code->depth = 1;
    code->body = empty;
}

static void read_file_scope(struct toolchain_code *code, unsigned name)
{
    if (name == NAME_OPEN_BRACE) {
        open_body(code);
    } else if (name == NAME_CLOSE_BRACE) {
        lose(code);
    } else if (name == NAME_SEMICOLON) {
        end_declaration(code);
    } else {
        head_add(code->names, &code->head, name);
    }
}

static void read_body(struct toolchain_code *code, struct token token)
{
    if (token.kind == TOKEN_IDENTIFIER) {
        id_map_add(code->names->arena, &code->body, token.name, 0);
    }
    code->depth += (token.name == NAME_OPEN_BRACE) - (token.name == NAME_CLOSE_BRACE);
    if (code->depth > 0) {
        return;
    }
    add_to_bodies(code, &code->opened.names, &code->body);
    if (code->opened.kind == OWNER_FUNCTION) {
        clear_declaration(code);
    } else {
        head_add(code->names, &code->head, NAME_BOTH_BRACES);
    }
}

void toolchain_code_feed(struct toolchain_code *code, struct token token, struct place place)
{
    if (token.kind == TOKEN_IDENTIFIER && names_is(code->names, token.name, NAME_WATCHED)) {
        struct list *facts = code->lost ? &code->direct : &code->pending;
        fact_add(code->names->arena, facts, names_spelling(code->names, token.name), place);
    }
    if (code->lost) {
        return;
    }
    if (code->depth == 0) {
        read_file_scope(code, token.name);
    } else {
        read_body(code, token);
    }
}

void toolchain_code_leave(struct toolchain_code *code)
{
    if (code->depth > 0 && !code->lost) {
        lose(code);
    }
}

static void collect_reach(const struct toolchain_code *code, struct id_map *visited, struct list *watched)
{
    for (size_t i = 0; i < visited->pairs.count; i++) {
        const struct code_body *body = find_body(code, id_map_key(visited, i));
        size_t count = body == NULL ? 0 : body->names.pairs.count;
        for (size_t j = 0; j < count; j++) {
            unsigned callee = id_map_key(&body->names, j);
            if (id_map_add(code->names->arena, visited, callee, 0) && names_is(code->names, callee, NAME_WATCHED)) {
                head_add(code->names, watched, callee);
            }
        }
    }
}

const struct list *toolchain_code_reach(struct toolchain_code *code, unsigned name)
{
    struct code_body *body = find_body(code, name);
    if (body != NULL && !body->reached) {
        struct id_map visited = {{NULL, 0, 0}, NULL, 0};
        id_map_add(code->names->arena, &visited, name, 0);
        body->reached = true;
        collect_reach(code, &visited, &body->watched);
    }
    return body == NULL ? NULL : &body->watched;
}
