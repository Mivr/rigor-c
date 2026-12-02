#include "inputs.h"

#include "archive.h"
#include "directory.h"
#include "file_io.h"
#include "json_write.h"
#include "tree_daemon.h"
#include "tree_files.h"

static const char *const beside_product[] = {"product.toml",         "policy.toml",           "ram-budget.toml",
                                             "expected-tests.json",  "expected-tests.previous.json", "architecture.toml",
                                             "decoupling.toml",      "decoupling-baseline.toml", "fuzz-regressions.json",
                                             "sim.toml",             "sim-regressions.json",  "oracle-policy.toml",
                                             "oracle-normalise.toml", "oracle-excluded.toml"};

enum { BESIDE_COUNT = sizeof beside_product / sizeof beside_product[0] };

static struct tree_writer writer_of(const struct grading *grading, const char *tree, const char *package)
{
    return (struct tree_writer){grading, tree_path(grading, tree, package), json_new(grading->arena, JSON_OBJECT)};
}

static bool add_to(const struct tree_writer *writer, const char *name, struct text data)
{
    const struct tree_file file = {text_of(name), data, false};
    return tree_write(writer, &file);
}

bool inputs_add(const struct grading *grading, const char *tree, const struct input_file *file)
{
    const struct tree_writer writer = writer_of(grading, tree, "grade/inputs");
    return add_to(&writer, file->name, file->data);
}

bool inputs_replace(const struct grading *grading, const char *tree, const struct input_file *file)
{
    const char *path = directory_join(grading->arena, tree_path(grading, tree, "grade/inputs"), text_of(file->name));
    return file_remove_if_present(grading->arena, path, grading->failure) && inputs_add(grading, tree, file);
}

static bool copy_given(const struct tree_writer *writer, const char *name, const char *source)
{
    struct text data;
    if (!file_is_regular(source)) {
        return true;
    }
    return file_read(writer->grading->arena, source, &data, writer->grading->failure) && add_to(writer, name, data);
}

static bool copy_files(const struct tree_writer *writer)
{
    const struct grading *grading = writer->grading;
    bool copied = copy_given(writer, "TASK.toml", grading->sources.task) &&
                  copy_given(writer, "approvals.resolved.json", grading_path(grading, "approvals.resolved.json")) &&
                  copy_given(writer, "sim-salt", grading_path(grading, "inputs/sim-salt"));
    for (size_t i = 0; copied && i < BESIDE_COUNT; i++) {
        copied = copy_given(writer, beside_product[i], grading_beside_product(grading, beside_product[i]));
    }
    return copied;
}

static bool pack(const struct tree_writer *writer, const char *name, const char *directory)
{
    struct archive archive;
    if (directory == NULL) {
        return true;
    }
    archive_start(&archive, writer->grading->arena);
    return archive_add_tree(&archive, directory, writer->grading->failure) && add_to(writer, name, archive_finish(&archive));
}

static bool pack_directories(const struct tree_writer *writer)
{
    const struct grading *grading = writer->grading;
    return pack(writer, "gitfacts.tar", grading_path(grading, "gitfacts")) && pack(writer, "witness.tar", grading->options.witness) &&
           pack(writer, "oracle.tar", grading->options.oracle) && pack(writer, "perf.tar", grading->options.perf);
}

static bool add_paths(const struct tree_writer *writer, const struct json_value *product)
{
    struct arena *arena = writer->grading->arena;
    const struct json_member *members = json_sorted_members(arena, product);
    struct json_value *paths = json_new(arena, JSON_ARRAY);
    struct json_value *document = json_new(arena, JSON_OBJECT);
    struct buffer text;
    for (size_t i = 0; i < product->count; i++) {
        json_append(arena, paths, json_string(arena, members[i].key));
    }
    json_put_literal(arena, document, "product_paths", paths);
    buffer_start(&text, arena);
    return json_write_canonical(&text, document, writer->grading->failure) && add_to(writer, "product-paths.json", buffer_text(&text));
}

static bool add_program(const struct tree_writer *writer, struct text name)
{
    const struct grading *grading = writer->grading;
    struct tree_file file = {name, text_of(""), true};
    return file_read(grading->arena, directory_join(grading->arena, grading->gate.programs, name), &file.data, grading->failure) &&
           tree_write(writer, &file);
}

static bool add_tools(const struct tree_writer *tools, const struct directory_listing *programs)
{
    struct buffer build_file;
    buffer_start(&build_file, tools->grading->arena);
    for (size_t i = 0; i < programs->count; i++) {
        if (text_is(programs->names[i], "rigor")) {
            continue;
        }
        if (!add_program(tools, programs->names[i])) {
            return false;
        }
        buffer_add_string(&build_file, "export_file(name = \"");
        buffer_add_text(&build_file, programs->names[i]);
        buffer_add_string(&build_file, "\", visibility = [\"PUBLIC\"])\n");
    }
    return add_to(tools, "BUCK", buffer_text(&build_file));
}

static bool add_programs(const struct tree_writer *inputs, const char *tree)
{
    const struct grading *grading = inputs->grading;
    const struct tree_writer tools = writer_of(grading, tree, "grade/tools");
    struct directory_listing programs;
    if (!add_program(inputs, text_of("rigor")) || !directory_list(grading->arena, grading->gate.programs, &programs, grading->failure)) {
        return false;
    }
    text_sort(programs.names, programs.count);
    return add_tools(&tools, &programs);
}

bool inputs_write(const struct grading *grading, const struct assembled_tree *tree)
{
    const struct tree_writer writer = writer_of(grading, tree->name, "grade/inputs");
    return add_to(&writer, "BUCK", text_of("")) && copy_files(&writer) && pack_directories(&writer) &&
           add_to(&writer, "product.tar", tree->archive) && add_paths(&writer, tree->product) && add_programs(&writer, tree->name);
}

bool inputs_write_programs(const struct grading *grading, const char *tree)
{
    const struct tree_writer writer = writer_of(grading, tree, "grade/inputs");
    return add_to(&writer, "BUCK", text_of("")) && copy_given(&writer, "policy.toml", grading_beside_product(grading, "policy.toml")) &&
           add_programs(&writer, tree);
}
