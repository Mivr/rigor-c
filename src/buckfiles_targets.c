#include "buckfiles.h"

#include "layout_text.h"

#include <string.h>

struct target_label {
    bool packaged;
    struct text package;
    struct text name;
    struct text here;
};

typedef bool derived_check(const struct buck_walk *walk, struct text name, struct text owner);

static const char *const test_suffixes[] = {"", "_facts", "_facts_san", "_facts_msan", "_facts_tsan", "_results", "_coverage",
                                            "__lib", "__map", "_check"};

void buck_finding(const struct buck_site *site, const char *rule, const char *key, const char *value)
{
    struct arena *arena = site->walk->context->arena;
    struct json_value *finding = judge_finding(site->walk->context, rule, SEVERITY_ERROR);
    json_put_literal(arena, finding, "path", json_string(arena, site->path));
    json_put_literal(arena, finding, "line", json_integer(arena, (long long)site->line));
    if (key != NULL) {
        json_put_literal(arena, finding, key, json_literal(arena, value));
    }
}

void buck_walk_start(struct buck_walk *walk, struct judge_context *context)
{
    struct arena *arena = context->arena;
    walk->context = context;
    regex_compile(arena, "(:[A-Za-z0-9_.+-]+|//[A-Za-z0-9_./+-]*:[A-Za-z0-9_.+-]+)", &walk->patterns.dep_label);
    regex_compile(arena, ":[A-Za-z0-9.+-][A-Za-z0-9_.+-]*", &walk->patterns.so_label);
    regex_compile(arena, "(__bin|__shard[0-9]+|__soak|__facts_unit|_facts|_facts_san|_facts_msan|_facts_tsan)?",
                  &walk->patterns.sim_derived);
    regex_compile(arena, "src/([A-Za-z0-9_+-]+|[A-Za-z0-9_+-]*\\*[A-Za-z0-9_+-]*)\\.[ch]", &walk->patterns.glob);
    struct buffer *lists[] = {&walk->tests, &walk->sims, &walk->sos, &walk->so_references, &walk->calls};
    for (size_t i = 0; i < 5; i++) {
        buffer_start(lists[i], arena);
    }
}

static bool starts_with(struct text value, struct text prefix)
{
    return value.length >= prefix.length && memcmp(value.bytes, prefix.bytes, prefix.length) == 0;
}

static struct target_label split_label(struct text path, struct text label)
{
    struct target_label split = {false, {label.bytes, 0}, {label.bytes, 0}, layout_dirname(path)};
    if (!starts_with(label, text_of("//"))) {
        split.name = (struct text){label.bytes + 1, label.length - 1};
        return split;
    }
    struct text rest = {label.bytes + 2, label.length - 2};
    struct text name = text_after_last(rest, ':');
    size_t colon = rest.length - name.length;
    split.packaged = true;
    split.package = (struct text){rest.bytes, colon == 0 ? 0 : colon - 1};
    split.name = colon == 0 ? rest : name;
    return split;
}

static bool located(const struct target_label *label, struct text directory)
{
    if (!label->packaged) {
        return text_equal(label->here, directory);
    }
    if (text_equal(label->package, directory)) {
        return true;
    }
    struct text package = label->package;
    return directory.length > 0 && package.length > directory.length &&
           package.bytes[package.length - directory.length - 1] == '/' &&
           memcmp(package.bytes + package.length - directory.length, directory.bytes, directory.length) == 0;
}

static bool test_derived(const struct buck_walk *walk, struct text name, struct text owner)
{
    (void)walk;
    if (!starts_with(name, owner)) {
        return false;
    }
    struct text suffix = {name.bytes + owner.length, name.length - owner.length};
    for (size_t i = 0; i < sizeof test_suffixes / sizeof test_suffixes[0]; i++) {
        if (text_is(suffix, test_suffixes[i])) {
            return true;
        }
    }
    return false;
}

static bool sim_derived(const struct buck_walk *walk, struct text name, struct text owner)
{
    if (!starts_with(name, owner)) {
        return false;
    }
    struct text suffix = {name.bytes + owner.length, name.length - owner.length};
    return regex_fullmatch(&walk->patterns.sim_derived, suffix);
}

static bool names_owner(const struct buck_walk *walk, const struct buffer *owners, const struct buck_reference *reference,
                        derived_check *derived)
{
    const struct buck_owner *items = (const struct buck_owner *)(const void *)owners->bytes;
    struct target_label label = split_label(reference->path, reference->label);
    for (size_t i = 0; i < owners->length / sizeof *items; i++) {
        if (derived(walk, label.name, items[i].name) && located(&label, items[i].directory)) {
            return true;
        }
    }
    return false;
}

static void owner_findings(struct buck_walk *walk, const struct buffer *owners, derived_check *derived, const char *why)
{
    const struct buck_reference *calls = (const struct buck_reference *)(const void *)walk->calls.bytes;
    for (size_t i = 0; i < walk->calls.length / sizeof *calls; i++) {
        if (names_owner(walk, owners, &calls[i], derived)) {
            struct buck_site site = {walk, calls[i].path, calls[i].line};
            buck_finding(&site, "bad-argument", "why", why);
        }
    }
}

static bool declared_so(const struct buck_walk *walk, const struct buck_reference *reference)
{
    const struct buck_owner *sos = (const struct buck_owner *)(const void *)walk->sos.bytes;
    struct text label = reference->label;
    struct text name = {label.bytes + (label.length > 0), label.length - (label.length > 0)};
    for (size_t i = 0; i < walk->sos.length / sizeof *sos; i++) {
        if (text_equal(sos[i].directory, reference->path) && text_equal(sos[i].name, name)) {
            return true;
        }
    }
    return false;
}

void buck_target_findings(struct buck_walk *walk)
{
    owner_findings(walk, &walk->tests, test_derived, "test-target");
    owner_findings(walk, &walk->sims, sim_derived, "sim-target");
    const struct buck_reference *references = (const struct buck_reference *)(const void *)walk->so_references.bytes;
    for (size_t i = 0; i < walk->so_references.length / sizeof *references; i++) {
        if (!declared_so(walk, &references[i])) {
            struct buck_site site = {walk, references[i].path, references[i].line};
            buck_finding(&site, "bad-argument", "why", "so");
        }
    }
}
