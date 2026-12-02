#include "gate_checkout.h"

#include "directory.h"
#include "gate_files.h"
#include "git_run.h"

static bool read_state(struct grading *grading)
{
    struct git git = grading_git(grading, grading->gate.root);
    struct text words[] = {text_of("status"), text_of("--porcelain=v1"), text_of("-z"), text_of("--untracked-files=no"),
                           text_of("--ignore-submodules=none")};
    struct text changed;
    if (!git_output(&git, (struct git_words){words, sizeof words / sizeof words[0]}, &changed)) {
        return false;
    }
    grading->gate.clean = changed.length == 0;
    if (!grading->gate.clean && !grading->options.allow_dirty) {
        return grading_refuse(grading,
                              "the gate checkout has uncommitted changes to tracked files (--allow-dirty-gate grades anyway, but the verdict can "
                              "never verify)",
                              text_of(""));
    }
    return git_resolve_commit(&git, "HEAD", &grading->gate.commit);
}

bool gate_checkout_find(struct grading *grading)
{
    struct signing signing = {grading->arena, grading->failure};
    const char *order = NULL;
    if (!gate_files_path(signing, "order.txt", &order) || !gate_files_path(signing, "programs", &grading->gate.programs)) {
        return false;
    }
    grading->sources.order_file = order;
    grading->gate.root = path_parent(grading->arena, path_parent(grading->arena, order));
    return read_state(grading);
}
