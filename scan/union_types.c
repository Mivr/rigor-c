#include "union_types.h"

#include "pytext.h"

static bool is_unread(const struct type_tokens *tokens, const struct type_vocabulary *vocabulary)
{
    bool question = tokens->count == 1 && text_is(names_spelling(vocabulary->names, tokens->items[0]), "?");
    return !tokens->known || tokens->count == 0 || question;
}

static bool is_same_shape(struct c_types *types, const struct type_member *left, const struct type_member *right)
{
    if (left->is_record || right->is_record) {
        return left == right;
    }
    struct type_tokens first = c_type_tokens(types, names_spelling(types->names, left->type));
    struct type_tokens second = c_type_tokens(types, names_spelling(types->names, right->type));
    bool unread = is_unread(&first, &types->vocabulary);
    return unread == is_unread(&second, &types->vocabulary) && (unread || type_tokens_equal(&first, &second));
}

bool union_functions(struct c_types *types, const struct node *node, struct type_set *held)
{
    struct list members = c_type_members(types, node);
    const struct type_member *items = members.items;
    bool several = false;
    bool known = true;
    for (size_t i = 0; i < members.count; i++) {
        struct type_set functions = c_type_member_functions(types, &items[i]);
        known = known && functions.known;
        if (functions.known && functions.count > 0) {
            *held = type_set_join(types, held, &functions);
        }
        several = several || !is_same_shape(types, &items[0], &items[i]);
    }
    held->count = several ? held->count : 0;
    return known;
}

void tag_unions(struct node *record)
{
    const struct node *previous = NULL;
    struct node *pending = NULL;
    for (size_t i = 0; i < record->inner_count; i++) {
        struct node *child = record->inner[i];
        if (child == NULL) {
            continue;
        }
        if (child->kind == KIND_RECORD && node_is(child, NODE_UNION) && node_is(child, NODE_COMPLETE)) {
            pending = child;
        } else if (child->kind == KIND_FIELD) {
            bool holds_union = pending != NULL && text_starts(node_type(child), text_of("union"));
            bool after_enum = previous != NULL && text_starts(node_type(previous), text_of("enum "));
            if (holds_union && after_enum) {
                pending->flags |= NODE_TAGGED;
            }
            pending = NULL;
            previous = child;
        }
    }
}
