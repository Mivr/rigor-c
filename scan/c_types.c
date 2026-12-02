#include "c_types.h"

#include "pytext.h"

#include <stdlib.h>
#include <string.h>

enum { EXPANSION_LIMIT = 200 };

static const struct type_tokens unknown_tokens = {NULL, 0, false};

static struct type_tokens joined_tokens(struct arena *arena, const struct type_tokens *parts, size_t count)
{
    struct type_tokens out = {NULL, 0, true};
    size_t total = 0;
    for (size_t i = 0; i < count; i++) {
        total += parts[i].count;
    }
    out.items = arena_allocate(arena, total * sizeof *out.items);
    for (size_t i = 0; i < count; i++) {
        if (parts[i].count > 0) {
            memcpy(out.items + out.count, parts[i].items, parts[i].count * sizeof *out.items);
        }
        out.count += parts[i].count;
    }
    return out;
}

static struct type_tokens part(const struct type_tokens *tokens, size_t start, size_t end)
{
    struct type_tokens slice = {tokens->items + start, end - start, true};
    return slice;
}

static size_t next_typedef(const struct c_types *types, const struct type_tokens *tokens)
{
    const unsigned *words = types->vocabulary.words;
    for (size_t i = 0; i < tokens->count; i++) {
        unsigned previous = i == 0 ? NAME_NONE : tokens->items[i - 1];
        bool tag = previous == words[WORD_STRUCT] || previous == words[WORD_UNION] || previous == words[WORD_ENUM];
        if (!tag && id_map_has(&types->typedefs, tokens->items[i]) && !is_type_word(&types->vocabulary, tokens->items[i])) {
            return i;
        }
    }
    return tokens->count;
}

struct expansion {
    struct type_tokens before;
    struct type_tokens under;
    struct type_tokens stars;
    struct type_tokens after;
};

static struct type_tokens expand_function(struct c_types *types, struct arena *arena, const struct expansion *expansion)
{
    const struct type_vocabulary *vocabulary = &types->vocabulary;
    const struct type_tokens *under = &expansion->under;
    size_t open = find_mark(vocabulary, under, MARK_OPEN_PARENTHESIS);
    bool starred = open + 1 < under->count && is_mark(vocabulary, under->items[open + 1], MARK_STAR);
    if (starred && open + 2 < under->count && is_mark(vocabulary, under->items[open + 2], MARK_CLOSE_PARENTHESIS)) {
        struct type_tokens parts[] = {expansion->before, part(under, 0, open + 2), expansion->stars,
                                      part(under, open + 2, under->count), expansion->after};
        return joined_tokens(arena, parts, sizeof parts / sizeof parts[0]);
    }
    if (expansion->stars.count == 0 || starred) {
        return unknown_tokens;
    }
    unsigned opening = vocabulary->marks[MARK_OPEN_PARENTHESIS];
    unsigned closing = vocabulary->marks[MARK_CLOSE_PARENTHESIS];
    struct type_tokens parts[] = {expansion->before,
                                  part(under, 0, open),
                                  {&opening, 1, true},
                                  expansion->stars,
                                  {&closing, 1, true},
                                  part(under, open, under->count),
                                  expansion->after};
    return joined_tokens(arena, parts, sizeof parts / sizeof parts[0]);
}

static struct type_tokens expand(struct c_types *types, struct arena *arena, const struct type_tokens *tokens, size_t place)
{
    const struct type_vocabulary *vocabulary = &types->vocabulary;
    unsigned written = *id_map_value(&types->typedefs, tokens->items[place]);
    size_t end = place + 1;
    if (written == NAME_NONE) {
        return unknown_tokens;
    }
    while (end < tokens->count && is_mark(vocabulary, tokens->items[end], MARK_STAR)) {
        end++;
    }
    struct text under = type_without_attributes(arena, names_spelling(types->names, written));
    struct expansion expansion = {part(tokens, 0, place), type_split(vocabulary, arena, under), part(tokens, place + 1, end),
                                  part(tokens, end, tokens->count)};
    if (find_mark(vocabulary, &expansion.under, MARK_OPEN_BRACKET) < expansion.under.count) {
        return unknown_tokens;
    }
    if (find_mark(vocabulary, &expansion.under, MARK_OPEN_PARENTHESIS) < expansion.under.count) {
        return expand_function(types, arena, &expansion);
    }
    struct type_tokens parts[] = {expansion.before, expansion.under, expansion.stars, expansion.after};
    return joined_tokens(arena, parts, sizeof parts / sizeof parts[0]);
}

static struct type_tokens expand_all(struct c_types *types, struct arena *arena, struct text type)
{
    struct text plain = type_without_unnamed(arena, type_without_attributes(arena, type));
    struct type_tokens tokens = type_split(&types->vocabulary, arena, plain);
    for (size_t i = 0; i < EXPANSION_LIMIT; i++) {
        size_t place = next_typedef(types, &tokens);
        if (place == tokens.count) {
            return tokens;
        }
        tokens = expand(types, arena, &tokens, place);
        if (!tokens.known) {
            return tokens;
        }
    }
    return unknown_tokens;
}

static struct type_tokens read_tokens(struct c_types *types, struct text type)
{
    struct arena scratch;
    arena_open(&scratch);
    struct type_tokens tokens = expand_all(types, &scratch, type);
    if (tokens.known) {
        tokens = type_unify(&types->vocabulary, &scratch, &tokens);
        tokens = joined_tokens(types->work.arena, &tokens, 1);
    }
    arena_close(&scratch);
    return tokens;
}

static struct type_facts *facts_of(struct c_types *types, unsigned name)
{
    if (id_map_add(types->work.arena, &types->fact_index, name, (unsigned)types->facts.count)) {
        struct type_facts *fresh = arena_allocate(types->work.arena, sizeof *fresh);
        struct type_facts **slot = list_add(types->work.arena, &types->facts, sizeof *slot);
        memset(fresh, 0, sizeof *fresh);
        *slot = fresh;
        fresh->tokens = read_tokens(types, names_spelling(types->names, name));
    }
    struct type_facts *const *items = types->facts.items;
    return items[*id_map_value(&types->fact_index, name)];
}

struct type_tokens c_type_tokens(struct c_types *types, struct text type)
{
    return facts_of(types, names_add(types->names, type))->tokens;
}

static bool is_balanced(const struct type_vocabulary *vocabulary, const struct type_tokens *tokens)
{
    size_t depth = 0;
    for (size_t i = 0; i < tokens->count; i++) {
        depth += is_mark(vocabulary, tokens->items[i], MARK_OPEN_PARENTHESIS) ? 1 : 0;
        depth -= is_mark(vocabulary, tokens->items[i], MARK_CLOSE_PARENTHESIS) ? 1 : 0;
        if (depth == 0) {
            return i + 1 == tokens->count;
        }
    }
    return false;
}

static bool holds_pointer(const struct type_vocabulary *vocabulary, const struct type_tokens *tokens, size_t open)
{
    static const enum type_mark marks[] = {MARK_OPEN_PARENTHESIS, MARK_STAR, MARK_CLOSE_PARENTHESIS, MARK_OPEN_PARENTHESIS};
    for (size_t i = 0; i < sizeof marks / sizeof marks[0]; i++) {
        if (open + i >= tokens->count || !is_mark(vocabulary, tokens->items[open + i], marks[i])) {
            return false;
        }
    }
    return true;
}

static unsigned read_function(struct c_types *types, const struct type_tokens *tokens, bool pointer)
{
    const struct type_vocabulary *vocabulary = &types->vocabulary;
    size_t open = find_mark(vocabulary, tokens, MARK_OPEN_PARENTHESIS);
    bool readable = tokens->known && open > 0 && open < tokens->count &&
                    find_mark(vocabulary, tokens, MARK_OPEN_BRACKET) == tokens->count &&
                    find_mark(vocabulary, tokens, MARK_UNNAMED) == tokens->count;
    if (!readable) {
        return NAME_NONE;
    }
    bool starred = open + 1 < tokens->count && is_mark(vocabulary, tokens->items[open + 1], MARK_STAR);
    if (pointer ? !holds_pointer(vocabulary, tokens, open) : starred) {
        return NAME_NONE;
    }
    size_t parameters = pointer ? open + 3 : open;
    struct type_tokens parts[] = {part(tokens, 0, open), part(tokens, parameters, tokens->count)};
    if (!is_balanced(vocabulary, &parts[1])) {
        return NAME_NONE;
    }
    struct type_tokens whole = joined_tokens(types->work.arena, parts, 2);
    return names_add(types->names, tokens_joined(vocabulary, types->work.arena, &whole));
}

static unsigned function_of(struct c_types *types, unsigned name, bool pointer)
{
    struct type_facts *facts = facts_of(types, name);
    if (pointer && !facts->has_function_pointer) {
        facts->function_pointer = read_function(types, &facts->tokens, true);
        facts->has_function_pointer = true;
    }
    if (!pointer && !facts->has_function) {
        facts->function = read_function(types, &facts->tokens, false);
        facts->has_function = true;
    }
    return pointer ? facts->function_pointer : facts->function;
}

struct json_value *c_type_function(struct c_types *types, struct text type, bool pointer)
{
    unsigned function = function_of(types, names_add(types->names, type), pointer);
    return function == NAME_NONE ? json_new(types->work.arena, JSON_NULL)
                                 : json_string(types->work.arena, names_spelling(types->names, function));
}

static bool is_array_token(const struct type_vocabulary *vocabulary, unsigned token)
{
    return is_mark(vocabulary, token, MARK_OPEN_BRACKET) || is_mark(vocabulary, token, MARK_CLOSE_BRACKET) ||
           is_number_token(vocabulary, token);
}

static void read_function_shape(struct c_types *types, struct type_facts *facts, size_t open)
{
    const struct type_vocabulary *vocabulary = &types->vocabulary;
    const struct type_tokens *tokens = &facts->tokens;
    size_t end = open + 1;
    facts->shape = SHAPE_UNKNOWN;
    while (end < tokens->count &&
           (is_mark(vocabulary, tokens->items[end], MARK_STAR) || is_array_token(vocabulary, tokens->items[end]))) {
        end++;
    }
    bool pointer = end > open + 1 && end < tokens->count && is_mark(vocabulary, tokens->items[end], MARK_CLOSE_PARENTHESIS) &&
                   is_mark(vocabulary, tokens->items[open + 1], MARK_STAR);
    if (!pointer) {
        return;
    }
    struct type_tokens parts[] = {part(tokens, 0, open + 2), part(tokens, end, tokens->count)};
    struct type_tokens whole = joined_tokens(types->work.arena, parts, 2);
    unsigned name = names_add(types->names, tokens_joined(vocabulary, types->work.arena, &whole));
    facts->shape_name = function_of(types, name, true);
    facts->shape = facts->shape_name == NAME_NONE ? SHAPE_UNKNOWN : SHAPE_FUNCTION;
}

static void read_object_shape(struct c_types *types, struct type_facts *facts)
{
    const struct type_vocabulary *vocabulary = &types->vocabulary;
    struct type_tokens tokens = facts->tokens;
    facts->shape = SHAPE_PLAIN;
    while (tokens.count > 0 && is_array_token(vocabulary, tokens.items[tokens.count - 1])) {
        tokens.count--;
    }
    bool record = tokens.count > 0 && (tokens.items[0] == vocabulary->words[WORD_STRUCT] ||
                                       tokens.items[0] == vocabulary->words[WORD_UNION]);
    if (!record || find_mark(vocabulary, &tokens, MARK_STAR) < tokens.count) {
        return;
    }
    tokens.count = tokens.count > 2 ? 2 : tokens.count;
    struct text name = tokens_joined(vocabulary, types->work.arena, &tokens);
    facts->shape = text_ends(name, text_of("__anon__")) ? SHAPE_UNKNOWN : SHAPE_RECORD;
    facts->shape_name = names_add(types->names, name);
}

const struct type_facts *c_type_shape(struct c_types *types, unsigned name)
{
    struct type_facts *facts = facts_of(types, name);
    if (facts->shape != SHAPE_UNREAD) {
        return facts;
    }
    size_t open = find_mark(&types->vocabulary, &facts->tokens, MARK_OPEN_PARENTHESIS);
    if (!facts->tokens.known) {
        facts->shape = SHAPE_UNKNOWN;
    } else if (open < facts->tokens.count) {
        read_function_shape(types, facts, open);
    } else {
        read_object_shape(types, facts);
    }
    return facts;
}
