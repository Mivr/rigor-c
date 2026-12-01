"""`oracle_report`: oracle/run.py over the golden cases, as one action (on the RE farm by default)."""

def _oracle_report_impl(ctx: AnalysisContext) -> list[Provider]:
    report = ctx.actions.declare_output("oracle-report.txt")
    work = ctx.actions.declare_output("work", dir = True)
    ctx.actions.run(
        cmd_args(
            "python3",
            "-I",
            ctx.attrs.runner,
            "--rigor",
            ctx.attrs.rigor[RunInfo],
            "--cases",
            ctx.attrs.cases,
            "--implemented",
            ctx.attrs.implemented,
            "--work",
            work.as_output(),
            "--report",
            report.as_output(),
            hidden = [ctx.attrs.commit],
        ),
        category = "oracle",
    )
    return [DefaultInfo(default_output = report, other_outputs = [work])]

oracle_report = rule(
    impl = _oracle_report_impl,
    attrs = {
        "cases": attrs.source(allow_directory = True),
        "commit": attrs.source(),
        "implemented": attrs.source(),
        "rigor": attrs.dep(providers = [RunInfo]),
        "runner": attrs.source(),
    },
)
