#include "signatures.h"

#include "buffer.h"
#include "child.h"
#include "layout_text.h"
#include "pylines.h"

#include <string.h>

enum { SSH_TIMEOUT_SECONDS = 60, SSH_WORD_CAPACITY = 12 };

const char signatures_approval_namespace[] = "c-rigor-gate";
const char signatures_human_namespace[] = "c-rigor-gate-human";

struct ssh_words {
    const char *items[SSH_WORD_CAPACITY];
};

static bool call_ssh_keygen(struct signing signing, const struct ssh_words *words, struct text input, struct child_result *result)
{
    struct text arguments[SSH_WORD_CAPACITY + 1] = {text_of("ssh-keygen")};
    size_t count = 1;
    while (count <= SSH_WORD_CAPACITY && words->items[count - 1] != NULL) {
        arguments[count] = text_of(words->items[count - 1]);
        count++;
    }
    const char *environment[] = {NULL, "LC_ALL=C", NULL};
    child_path_setting(signing.arena, &environment[0]);
    struct child_call call = {arguments, count, 1, environment, &input, SSH_TIMEOUT_SECONDS};
    return child_run_or_refuse(signing.arena, &call, result, signing.failure);
}

static bool find_principals(struct signing signing, const struct signature_check *check, struct line_list *principals)
{
    struct ssh_words words = {{"-Y", "find-principals", "-f", check->signers_path, "-s", check->signature_path}};
    struct child_result result;
    if (!call_ssh_keygen(signing, &words, text_of(""), &result)) {
        return false;
    }
    struct text output = result.code == 0 ? layout_replaced(signing.arena, result.output) : text_of("");
    *principals = pylines_split(signing.arena, output);
    return true;
}

static bool verify(struct signing signing, const struct signature_check *check, struct text principal, bool *valid)
{
    if (memchr(principal.bytes, '\0', principal.length) != NULL) {
        return failure_raise(signing.failure, "ValueError", text_of("embedded null byte"));
    }
    const char *name = arena_copy(signing.arena, principal.bytes, principal.length);
    struct ssh_words words = {{"-Y", "verify", "-f", check->signers_path, "-I", name, "-n", check->signature_namespace, "-s",
                               check->signature_path}};
    struct child_result result;
    if (!call_ssh_keygen(signing, &words, check->data, &result)) {
        return false;
    }
    *valid = *valid || result.code == 0;
    return true;
}

bool signatures_have_signer(struct signing signing, const struct signature_check *check, bool *valid)
{
    struct line_list principals;
    *valid = false;
    if (!find_principals(signing, check, &principals)) {
        return false;
    }
    for (size_t i = 0; i < principals.count; i++) {
        if (!pylines_is_blank(principals.items[i]) && !verify(signing, check, principals.items[i], valid)) {
            *valid = false;
            return false;
        }
    }
    return true;
}

static bool has_text(const struct line_list *lines)
{
    for (size_t i = 0; i < lines->count; i++) {
        if (!pylines_is_blank(lines->items[i])) {
            return true;
        }
    }
    return false;
}

bool signatures_made_by_listed_key(struct signing signing, const struct signature_check *check, bool *made)
{
    struct line_list principals;
    *made = false;
    if (!find_principals(signing, check, &principals)) {
        return false;
    }
    if (!has_text(&principals)) {
        return true;
    }
    struct ssh_words words = {{"-Y", "check-novalidate", "-n", check->signature_namespace, "-s", check->signature_path}};
    struct child_result result;
    if (!call_ssh_keygen(signing, &words, check->data, &result)) {
        return false;
    }
    *made = result.code == 0;
    return true;
}

bool signatures_sign_text(struct signing signing, const char *key, const struct signature_check *wanted, struct text *signature)
{
    struct ssh_words words = {{"-Y", "sign", "-n", wanted->signature_namespace, "-f", key}};
    struct child_result result;
    if (!call_ssh_keygen(signing, &words, wanted->data, &result)) {
        return false;
    }
    *signature = result.output;
    return (result.code == 0 && result.output.length > 0) ||
           failure_raise(signing.failure, "InternalError", text_of("ssh-keygen could not countersign the approval"));
}

bool signatures_sign_file(struct signing signing, const char *key, const char *path, bool *signed_file)
{
    struct ssh_words words = {{"-Y", "sign", "-n", signatures_approval_namespace, "-f", key, path}};
    struct child_result result;
    *signed_file = false;
    if (!call_ssh_keygen(signing, &words, text_of(""), &result)) {
        return false;
    }
    *signed_file = result.code == 0;
    return true;
}
