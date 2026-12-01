"""`check`: run a built binary with arguments in an action; its stdout is the output, a non-zero exit fails the build."""

def _check_impl(ctx: AnalysisContext) -> list[Provider]:
    log = ctx.actions.declare_output(ctx.label.name + ".log")
    script = ctx.actions.write("run.sh", ['set -eu', 'out="$1"; shift', '"$@" > "$out"'], is_executable = True)
    ctx.actions.run(
        cmd_args("/bin/sh", script, log.as_output(), ctx.attrs.binary[RunInfo], ctx.attrs.args, hidden = ctx.attrs.data),
        category = "check",
        identifier = ctx.label.name,
    )
    return [DefaultInfo(default_output = log)]

check = rule(
    impl = _check_impl,
    attrs = {
        "args": attrs.list(attrs.arg(), default = []),
        "binary": attrs.dep(providers = [RunInfo]),
        "data": attrs.list(attrs.source(), default = []),
    },
)

def _python_check_impl(ctx: AnalysisContext) -> list[Provider]:
    log = ctx.actions.declare_output(ctx.label.name + ".log")
    script = ctx.actions.write("run.sh", ['set -eu', 'out="$1"; shift', '"$@" > "$out"'], is_executable = True)
    ctx.actions.run(
        cmd_args("/bin/sh", script, log.as_output(), "python3", "-I", ctx.attrs.script, ctx.attrs.args, hidden = ctx.attrs.data),
        category = "python_check",
        identifier = ctx.label.name,
    )
    return [DefaultInfo(default_output = log)]

python_check = rule(
    impl = _python_check_impl,
    attrs = {
        "args": attrs.list(attrs.arg(), default = []),
        "data": attrs.list(attrs.source(allow_directory = True), default = []),
        "script": attrs.source(),
    },
)
