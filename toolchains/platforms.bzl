"""Execution and target platforms: linux-x86_64, on the RE farm by default (as in c-rigor-gate).

`[rbe] execution` picks the executor: `remote` (the default: the farm only), `local` (this host only, for a machine
that cannot reach the farm; see .buckconfig.local-exec) or `cache_only` (local actions, looked up in and uploaded to
the farm's action cache). The RE properties, and so the action digests, are the same in every case.
"""

def re_properties(worker_image: str) -> dict[str, str]:
    props = {
        "OSFamily": "linux",
        "cpu_arch": "x86_64",
        "container-image": "",
        "sb-gate": "1",
        "cpu_count": "1",
    }
    if worker_image:
        props["sb.worker_image"] = worker_image
    return props

def _executor(worker_image: str):
    execution = read_root_config("rbe", "execution", "remote")
    if execution not in ("remote", "local", "cache_only"):
        fail("[rbe] execution must be remote, local or cache_only, not " + execution)
    return CommandExecutorConfig(
        local_enabled = execution != "remote",
        remote_enabled = execution == "remote",
        remote_cache_enabled = execution == "cache_only",
        allow_cache_uploads = execution == "cache_only",
        remote_execution_properties = re_properties(worker_image),
        remote_execution_use_case = "buck2-default",
    )

def _exec_platform_impl(ctx: AnalysisContext) -> list[Provider]:
    constraints = {}
    constraints.update(ctx.attrs.cpu_configuration[ConfigurationInfo].constraints)
    constraints.update(ctx.attrs.os_configuration[ConfigurationInfo].constraints)
    platform = ExecutionPlatformInfo(
        label = ctx.label.raw_target(),
        configuration = ConfigurationInfo(constraints = constraints, values = {}),
        executor_config = _executor(ctx.attrs.worker_image),
    )
    return [DefaultInfo(), platform, ExecutionPlatformRegistrationInfo(platforms = [platform])]

exec_platform = rule(
    impl = _exec_platform_impl,
    attrs = {
        "cpu_configuration": attrs.dep(providers = [ConfigurationInfo]),
        "os_configuration": attrs.dep(providers = [ConfigurationInfo]),
        "worker_image": attrs.string(default = ""),
    },
)

def _target_platform_impl(ctx: AnalysisContext) -> list[Provider]:
    constraints = {}
    constraints.update(ctx.attrs.cpu_configuration[ConfigurationInfo].constraints)
    constraints.update(ctx.attrs.os_configuration[ConfigurationInfo].constraints)
    constraints.update(ctx.attrs.mode[ConfigurationInfo].constraints)
    cfg = ConfigurationInfo(constraints = constraints, values = {})
    return [DefaultInfo(), PlatformInfo(label = str(ctx.label.raw_target()), configuration = cfg)]

target_platform = rule(
    impl = _target_platform_impl,
    attrs = {
        "cpu_configuration": attrs.dep(providers = [ConfigurationInfo]),
        "os_configuration": attrs.dep(providers = [ConfigurationInfo]),
        "mode": attrs.dep(providers = [ConfigurationInfo]),
    },
)
