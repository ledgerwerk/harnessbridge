from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from harnessbridge.adapters import get_harness, supported_harnesses
from harnessbridge.adapters.copilot_sessions import (
    default_copilot_home,
    session_sidecar_path,
    session_state_root,
)
from harnessbridge.adapters.copilot_sessions import (
    list_sessions as list_copilot_sessions,
)
from harnessbridge.adapters.opencode_sessions import (
    list_sessions as list_opencode_sessions,
)
from harnessbridge.cli.cli_artifacts import (
    artifact_file_check,
    transcript_check,
    transcript_dir_check,
)
from harnessbridge.cli.cli_config import (
    resolved_harness_config_env,
    resolved_provider_env,
)
from harnessbridge.cli.cli_options import CLIOptions
from harnessbridge.config import (
    ResolvedRuntimeContext,
    RuntimeConfig,
    load_merged_config,
    local_config_root,
    provider_settings_payload,
    resolve_runtime_context,
)
from harnessbridge.errors import HarnessError, LaunchError
from harnessbridge.runtime.supervisor_paths import (
    resolve_cwd as _resolve_cwd,
)
from harnessbridge.runtime.supervisor_paths import (
    resolve_done_file as _resolve_done_file,
)
from harnessbridge.runtime.supervisor_paths import (
    resolve_prompt_template_file as _resolve_prompt_template_file,
)
from harnessbridge.runtime.supervisor_paths import (
    validate_done_file_path as _validate_done_file_path,
)
from harnessbridge.utils import apply_prompt_template, read_prompt_template_file


def build_doctor_payload(
    options: CLIOptions,
    *,
    load_merged_config_fn: Callable[[str | None], Any] = load_merged_config,
    local_config_root_fn: Callable[[Path], Path | None] = local_config_root,
    resolve_runtime_context_fn: Callable[..., ResolvedRuntimeContext] = (
        resolve_runtime_context
    ),
    supported_harnesses_fn: Callable[[], tuple[str, ...]] = supported_harnesses,
    get_harness_fn: Callable[[str], Any] = get_harness,
    list_opencode_sessions_fn: Callable[..., Any] = list_opencode_sessions,
    list_copilot_sessions_fn: Callable[..., Any] = list_copilot_sessions,
    resolved_copilot_home_fn: Callable[[CLIOptions], Path] | None = None,
) -> dict[str, object]:
    if resolved_copilot_home_fn is None:
        resolved_copilot_home_fn = resolved_copilot_home
    checks: list[dict[str, object]] = []
    raw_config: dict[str, Any] | None = None

    try:
        merged_config = load_merged_config_fn(
            str(options.config_file) if options.config_file is not None else None
        )
        raw_config = merged_config.data
        if not merged_config.layers:
            checks.append(
                doctor_check("config layers", True, "no config files discovered")
            )
        else:
            for layer in merged_config.layers:
                checks.append(
                    doctor_check(
                        f"config layer:{layer.name}",
                        True,
                        str(layer.config_file),
                    )
                )
        checks.append(
            doctor_check(
                "primary config root",
                True,
                str(merged_config.primary_root)
                if merged_config.primary_root
                else "none",
            )
        )
    except HarnessError as exc:
        checks.append(doctor_check("config layers", False, str(exc)))

    resolved_local_root = local_config_root_fn(Path.cwd().resolve())
    checks.append(
        doctor_check(
            "local config root",
            True,
            str(resolved_local_root)
            if resolved_local_root is not None
            else "not present",
        )
    )

    if raw_config is not None:
        configured_harnesses = raw_config.get("harnesses")
        if isinstance(configured_harnesses, dict):
            supported = set(supported_harnesses_fn())
            for name in sorted(configured_harnesses):
                checks.append(
                    doctor_check(
                        f"config:harnesses.{name}",
                        name in supported,
                        "supported harness section"
                        if name in supported
                        else "unsupported harness section",
                    )
                )

    runtime_context: ResolvedRuntimeContext | None = None
    try:
        runtime_context = resolve_runtime_context_fn(**options.runtime_kwargs())
        checks.append(doctor_check("runtime config", True, "resolved successfully"))
    except HarnessError as exc:
        checks.append(doctor_check("runtime config", False, str(exc)))

    if runtime_context is not None:
        checks.extend(
            doctor_runtime_checks(
                options,
                runtime_context,
                get_harness_fn=get_harness_fn,
                list_opencode_sessions_fn=list_opencode_sessions_fn,
                list_copilot_sessions_fn=list_copilot_sessions_fn,
                resolved_copilot_home_fn=resolved_copilot_home_fn,
            )
        )

    for name in supported_harnesses_fn():
        harness_impl = get_harness_fn(name)
        availability_message = (
            f"{harness_impl.executable} is available"
            if harness_impl.is_available()
            else f"{harness_impl.executable} is not available on PATH"
        )
        checks.append(
            doctor_check(
                f"harness:{name}",
                harness_impl.is_available(),
                availability_message,
            )
        )

    return {"ok": all(bool(check["ok"]) for check in checks), "checks": checks}


def doctor_check(name: str, ok: bool, message: str) -> dict[str, object]:
    return {"name": name, "ok": ok, "message": message}


def doctor_runtime_checks(
    options: CLIOptions,
    runtime_context: ResolvedRuntimeContext,
    *,
    get_harness_fn: Callable[[str], Any] = get_harness,
    list_opencode_sessions_fn: Callable[..., Any] = list_opencode_sessions,
    list_copilot_sessions_fn: Callable[..., Any] = list_copilot_sessions,
    resolved_copilot_home_fn: Callable[[CLIOptions], Path] | None = None,
) -> list[dict[str, object]]:
    if resolved_copilot_home_fn is None:
        resolved_copilot_home_fn = resolved_copilot_home
    runtime_config = runtime_context.runtime_config
    checks: list[dict[str, object]] = []
    try:
        run_cwd = _resolve_cwd(
            runtime_config.cwd,
            declared_from=runtime_context.source_for("cwd"),
        )
        checks.append(doctor_check("cwd", cwd_access_ok(run_cwd), cwd_message(run_cwd)))
    except HarnessError as exc:
        checks.append(doctor_check("cwd", False, str(exc)))
        run_cwd = None

    if runtime_config.timeout is None:
        checks.append(doctor_check("timeout", True, "not configured"))
    elif runtime_config.timeout > 0:
        checks.append(
            doctor_check("timeout", True, f"{runtime_config.timeout} seconds")
        )
    else:
        checks.append(
            doctor_check("timeout", False, "Timeout must be greater than zero.")
        )

    checks.append(
        doctor_check(
            "capture_strategy",
            True,
            runtime_config.capture_strategy or "full",
        )
    )
    checks.append(
        doctor_check(
            "collect_events",
            True,
            "enabled" if runtime_config.collect_events else "disabled",
        )
    )
    checks.append(
        doctor_check(
            "collect_usage",
            True,
            "enabled" if runtime_config.collect_usage else "disabled",
        )
    )

    try:
        resolved_done_file = _resolve_done_file(
            run_cwd,
            runtime_config.done_file,
            declared_from=runtime_context.source_for("done_file"),
        )
        _validate_done_file_path(resolved_done_file)
        done_parent = Path(resolved_done_file).parent if resolved_done_file else None
        checks.append(
            doctor_check(
                "done_file",
                done_parent is None or os.access(done_parent, os.W_OK),
                (
                    resolved_done_file
                    if resolved_done_file is not None
                    else "not configured"
                ),
            )
        )
    except HarnessError as exc:
        checks.append(doctor_check("done_file", False, str(exc)))

    harness_config_env = resolved_harness_config_env(runtime_context)
    checks.append(
        doctor_check("harness config env", True, doctor_env_message(harness_config_env))
    )
    provider_env = resolved_provider_env(runtime_context)
    checks.append(doctor_check("provider env", True, doctor_env_message(provider_env)))
    if harness_config_env:
        checks.append(
            doctor_check(
                "harness isolation note",
                True,
                "isolated harness config may require reauthorization",
            )
        )

    checks.extend(doctor_artifact_checks(options))
    checks.extend(doctor_prompt_template_checks(run_cwd, runtime_context))
    checks.extend(
        doctor_selected_harness_checks(
            runtime_config,
            get_harness_fn=get_harness_fn,
        )
    )
    if runtime_config.harness == "opencode":
        opencode_payload = provider_settings_payload(
            runtime_config.harness,
            extensions=runtime_context.extensions,
        )
        checks.append(
            doctor_check(
                "opencode title prefix",
                True,
                str(opencode_payload.get("title_prefix"))
                if isinstance(opencode_payload, dict)
                else "not configured",
            )
        )
        try:
            list_opencode_sessions_fn(max_count=1)
        except HarnessError as exc:
            checks.append(doctor_check("opencode session cli", False, str(exc)))
        else:
            checks.append(
                doctor_check(
                    "opencode session cli",
                    True,
                    "session list command succeeded",
                )
            )
    if runtime_config.harness == "copilot":
        copilot_payload = provider_settings_payload(
            runtime_config.harness,
            extensions=runtime_context.extensions,
        )
        permission_enabled = False
        permission_message = "default"
        if isinstance(copilot_payload, dict):
            permission_preset = copilot_payload.get("permission_preset")
            allow_tools = copilot_payload.get("allow_tools")
            permission_enabled = bool(
                permission_preset != "default"
                or (isinstance(allow_tools, list) and allow_tools)
            )
            permission_message = (
                str(permission_preset) if permission_preset is not None else "default"
            )
        checks.append(
            doctor_check(
                "copilot permissions",
                permission_enabled,
                permission_message
                if permission_enabled
                else "tool access not enabled; configure a preset or allow list",
            )
        )
        try:
            copilot_home = resolved_copilot_home_fn(options)
            session_root = session_state_root(copilot_home)
            if session_root.exists():
                session_root_ok = session_root.is_dir()
                session_root_message = str(session_root)
            else:
                writable_parent = (
                    copilot_home if copilot_home.exists() else copilot_home.parent
                )
                session_root_ok = os.access(writable_parent, os.W_OK)
                session_root_message = f"{session_root} (can create)"
            checks.append(
                doctor_check(
                    "copilot session-state",
                    session_root_ok,
                    session_root_message,
                )
            )
            try:
                list_copilot_sessions_fn(copilot_home=copilot_home, max_count=1)
            except HarnessError as exc:
                checks.append(doctor_check("copilot session listing", False, str(exc)))
            else:
                checks.append(
                    doctor_check(
                        "copilot session listing",
                        True,
                        "filesystem session listing succeeded",
                    )
                )

            metadata_parent = session_root if session_root.exists() else copilot_home
            metadata_target = session_sidecar_path(metadata_parent / "example-session")
            writable_parent = (
                metadata_target.parent
                if metadata_target.parent.exists()
                else metadata_target.parent.parent
            )
            checks.append(
                doctor_check(
                    "copilot metadata path",
                    os.access(writable_parent, os.W_OK),
                    str(metadata_target),
                )
            )
        except HarnessError as exc:
            checks.append(doctor_check("copilot session-state", False, str(exc)))
    return checks


def doctor_artifact_checks(options: CLIOptions) -> list[dict[str, object]]:
    checks: list[dict[str, object]] = []
    for name, transcript_path in (
        ("transcript_dir", options.transcript_dir),
        ("stdout_transcript", options.stdout_transcript_path),
        ("stderr_transcript", options.stderr_transcript_path),
        ("event_transcript", options.event_transcript_path),
    ):
        if name == "transcript_dir":
            ok, message = transcript_dir_check(transcript_path)
        else:
            ok, message = transcript_check(transcript_path)
        checks.append(doctor_check(name, ok, message))
    for name, file_path in (
        ("result_file", options.result_file),
        ("save_final_message", options.save_final_message_path),
        ("markdown_report", options.markdown_report_path),
    ):
        ok, message = artifact_file_check(file_path)
        checks.append(doctor_check(name, ok, message))
    return checks


def doctor_prompt_template_checks(
    run_cwd: str | None,
    runtime_context: ResolvedRuntimeContext,
) -> list[dict[str, object]]:
    runtime_config = runtime_context.runtime_config
    try:
        resolved_template_file = _resolve_prompt_template_file(
            run_cwd,
            runtime_config.prompt_template_file,
            declared_from=runtime_context.source_for("prompt_template_file"),
        )
        if resolved_template_file is None:
            return [doctor_check("prompt_template_file", True, "not configured")]
        template_text = read_prompt_template_file(resolved_template_file)
        apply_prompt_template("doctor prompt", template_text)
        return [doctor_check("prompt_template_file", True, resolved_template_file)]
    except HarnessError as exc:
        return [doctor_check("prompt_template_file", False, str(exc))]


def doctor_selected_harness_checks(
    runtime_config: RuntimeConfig,
    *,
    get_harness_fn: Callable[[str], Any] = get_harness,
) -> list[dict[str, object]]:
    if runtime_config.harness is None:
        return [
            doctor_check(
                "selected harness",
                False,
                "No harness configured. Pass --harness or set harness in config.",
            )
        ]
    harness_impl = get_harness_fn(runtime_config.harness)
    availability_message = (
        f"{runtime_config.harness} executable is available"
        if harness_impl.is_available()
        else f"{runtime_config.harness} executable is not available on PATH"
    )
    capability_error = validate_harness_configuration(harness_impl, runtime_config)
    return [
        doctor_check(
            "selected harness",
            harness_impl.is_available(),
            availability_message,
        ),
        doctor_check(
            "selected harness config",
            capability_error is None,
            capability_error or "harness configuration is compatible",
        ),
    ]


def doctor_env_message(env_map: dict[str, str]) -> str:
    if not env_map:
        return "not configured"
    return ", ".join(f"{key}={value}" for key, value in sorted(env_map.items()))


def resolved_copilot_home(options: CLIOptions) -> Path:
    runtime_context = resolve_runtime_context(
        **options.runtime_kwargs(harness="copilot")
    )
    copilot_home = default_copilot_home(runtime_context.primary_config_root)
    if copilot_home is None:
        raise LaunchError("No primary config root is available for Copilot.")
    return copilot_home


def cwd_access_ok(run_cwd: str | None) -> bool:
    if run_cwd is None:
        return True
    return os.access(run_cwd, os.R_OK) and os.access(run_cwd, os.W_OK)


def cwd_message(run_cwd: str | None) -> str:
    if run_cwd is None:
        return "not configured"
    if cwd_access_ok(run_cwd):
        return run_cwd
    return f"{run_cwd} is not readable and writable"


def validate_harness_configuration(
    harness: Any, runtime_config: RuntimeConfig
) -> str | None:
    try:
        capabilities = harness.capabilities()
        harness.build_command(
            "doctor prompt",
            model=runtime_config.model,
            agent_name=runtime_config.agent_name,
            variant=runtime_config.variant,
            live_output=False,
            structured_output=capabilities.default_structured_output,
            final_message_path=None,
        )
    except HarnessError as exc:
        return str(exc)
    return None
