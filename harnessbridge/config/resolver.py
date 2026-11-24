from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from harnessbridge.config.models import (
    MergedConfig,
    ResolvedProvider,
    ResolvedRuntimeContext,
    RuntimeConfig,
    SessionLedgerConfig,
)
from harnessbridge.config.resolution import ResolvedValueSource
from harnessbridge.config.resolution import harness_config as _harness_config
from harnessbridge.config.resolution import resolve_env as _resolve_env
from harnessbridge.config.resolution import resolve_with_source as _resolve_with_source
from harnessbridge.config.validation import optional_bool as _optional_bool
from harnessbridge.config.validation import (
    optional_capture_strategy as _optional_capture_strategy,
)
from harnessbridge.config.validation import optional_int as _optional_int
from harnessbridge.config.validation import optional_number as _optional_number
from harnessbridge.config.validation import optional_string as _optional_string
from harnessbridge.config.validation import (
    optional_string_list as _optional_string_list,
)
from harnessbridge.config.validation import (
    optional_string_table as _optional_string_table,
)
from harnessbridge.errors import LaunchError
from harnessbridge.models import CaptureStrategy, SessionMode
from harnessbridge.paths import HARNESSBRIDGE_SESSION_LEDGER_ENV
from harnessbridge.plugins.registry import get_plugin, iter_plugins
from harnessbridge.sessions.modes import (
    resolve_session_mode as _resolve_session_mode,
)
from harnessbridge.sessions.modes import (
    session_mode_to_codex_ephemeral as _session_mode_to_codex_ephemeral,
)
from harnessbridge.sessions.modes import (
    session_mode_to_pi_no_session as _session_mode_to_pi_no_session,
)

_NATIVE_SESSION_OPTION_ERROR = (
    'Native session options require session_mode = "native". '
    "Remove the resume/session option or set --session-mode native."
)


def _load_merged_config(
    config_file: str | None,
    *,
    config_profile: str | None = None,
    harness: str | None = None,
) -> MergedConfig:
    from harnessbridge import config as config_module

    return config_module.load_merged_config(
        config_file,
        config_profile=config_profile,
        harness=harness,
    )


@dataclass(slots=True, frozen=True)
class RuntimeField:
    runtime_key: str
    config_key: str
    getter: Callable[[dict[str, Any], Any], Any]


def _optional_env_policy(data: dict[str, Any], key: str) -> str | None:
    value = _optional_string(data, key)
    if value is None:
        return None
    if value in {"inherit", "clean", "allowlist"}:
        return value
    from harnessbridge.errors import LaunchError

    raise LaunchError(f"Config key {key!r} must be one of: inherit, clean, allowlist.")


_RUNTIME_FIELDS: tuple[RuntimeField, ...] = (
    RuntimeField("model", "model", _optional_string),
    RuntimeField("agent_name", "agent_name", _optional_string),
    RuntimeField("variant", "variant", _optional_string),
    RuntimeField("cwd", "cwd", _optional_string),
    RuntimeField("timeout", "timeout", _optional_number),
    RuntimeField("done_file", "done_file", _optional_string),
    RuntimeField("prompt_template_file", "prompt_template_file", _optional_string),
    RuntimeField("poll_interval_seconds", "poll_interval_seconds", _optional_number),
    RuntimeField(
        "terminate_grace_seconds", "terminate_grace_seconds", _optional_number
    ),
    RuntimeField("kill_grace_seconds", "kill_grace_seconds", _optional_number),
    RuntimeField(
        "thread_join_timeout_seconds",
        "thread_join_timeout_seconds",
        _optional_number,
    ),
    RuntimeField("capture_strategy", "capture_strategy", _optional_capture_strategy),
    RuntimeField("max_stdout_bytes", "max_stdout_bytes", _optional_int),
    RuntimeField("max_stderr_bytes", "max_stderr_bytes", _optional_int),
    RuntimeField(
        "max_combined_output_bytes", "max_combined_output_bytes", _optional_int
    ),
    RuntimeField("collect_events", "collect_events", _optional_bool),
    RuntimeField("disable_extensions", "disable_extensions", _optional_bool),
    RuntimeField("json_output", "json", _optional_bool),
    RuntimeField("env_policy", "env_policy", _optional_env_policy),
    RuntimeField("pass_env", "pass_env", _optional_string_list),
    RuntimeField("unset_env", "unset_env", _optional_string_list),
)


def _with_common_extensions(
    extensions: ResolvedProvider,
    *,
    runtime_config: RuntimeConfig,
) -> ResolvedProvider:
    return replace(extensions, disable_extensions=runtime_config.disable_extensions)


def _resolve_codex_extensions(
    *,
    selected_harness_config: dict[str, Any],
    runtime_config: RuntimeConfig,
    codex_sandbox: str | None = None,
    codex_profile: str | None = None,
    codex_add_dirs: tuple[str, ...] | None = None,
    codex_config_overrides: dict[str, str] | None = None,
    codex_dangerously_bypass_approvals_and_sandbox: bool | None = None,
    **_: Any,
) -> tuple[ResolvedProvider, RuntimeConfig]:
    from harnessbridge.config.provider_codex import (
        build_codex_runtime_config as _build_codex_runtime_config,
    )

    return (
        ResolvedProvider(
            name="codex",
            config=_build_codex_runtime_config(
                ephemeral=_session_mode_to_codex_ephemeral(runtime_config.session_mode),
                sandbox=codex_sandbox,
                profile=codex_profile,
                add_dirs=codex_add_dirs,
                config_overrides=codex_config_overrides,
                dangerously_bypass_approvals_and_sandbox=codex_dangerously_bypass_approvals_and_sandbox,
                selected_harness_config=selected_harness_config,
            ),
        ),
        runtime_config,
    )


def _resolve_copilot_extensions(
    *,
    selected_harness_config: dict[str, Any],
    runtime_config: RuntimeConfig,
    title: str | None,
    permission_preset: str | None,
    add_dirs: tuple[str, ...] | None,
    allow_all_paths: bool | None,
    allow_tools: tuple[str, ...] | None,
    deny_tools: tuple[str, ...] | None,
    allow_urls: tuple[str, ...] | None,
    deny_urls: tuple[str, ...] | None,
    allow_all_urls: bool | None,
    continue_last: bool | None,
    copilot_resume: str | None,
    **_: Any,
) -> tuple[ResolvedProvider, RuntimeConfig]:
    from harnessbridge.config.provider_copilot import (
        build_copilot_runtime_config as _build_copilot_runtime_config,
    )

    return (
        ResolvedProvider(
            name="copilot",
            config=_build_copilot_runtime_config(
                title=title,
                permission_preset=permission_preset,
                add_dirs=add_dirs,
                allow_all_paths=allow_all_paths,
                allow_tools=allow_tools,
                deny_tools=deny_tools,
                allow_urls=allow_urls,
                deny_urls=deny_urls,
                allow_all_urls=allow_all_urls,
                continue_last=continue_last,
                resume=copilot_resume,
                selected_harness_config=selected_harness_config,
            ),
        ),
        runtime_config,
    )


def _resolve_opencode_extensions(
    *,
    selected_harness_config: dict[str, Any],
    runtime_config: RuntimeConfig,
    title: str | None,
    auto_title: bool | None,
    title_prefix: str | None,
    disable_prune: bool | None,
    disable_autocompact: bool | None,
    disable_claude_code_skills: bool | None,
    disable_default_plugins: bool | None,
    permission_json: str | None,
    **_: Any,
) -> tuple[ResolvedProvider, RuntimeConfig]:
    from harnessbridge.config.provider_opencode import (
        build_opencode_runtime_config as _build_opencode_runtime_config,
    )

    return (
        ResolvedProvider(
            name="opencode",
            config=_build_opencode_runtime_config(
                title=title,
                auto_title=auto_title,
                title_prefix=title_prefix,
                disable_prune=disable_prune,
                disable_autocompact=disable_autocompact,
                disable_claude_code_skills=disable_claude_code_skills,
                disable_default_plugins=disable_default_plugins,
                permission_json=permission_json,
                selected_harness_config=selected_harness_config,
            ),
        ),
        runtime_config,
    )


def _resolve_pi_extensions(
    *,
    selected_harness: str | None,
    selected_harness_config: dict[str, Any],
    runtime_config: RuntimeConfig,
    resolved_value_sources: dict[str, ResolvedValueSource],
    variant: str | None,
    provider: str | None,
    thinking: str | None,
    tools: tuple[str, ...] | None,
    no_tools: bool | None,
    session_dir: str | None,
    continue_last: bool | None,
    pi_resume: str | None,
    offline: bool | None,
    **_: Any,
) -> tuple[ResolvedProvider, RuntimeConfig]:
    from harnessbridge.config.provider_pi import (
        build_pi_runtime_config as _build_pi_runtime_config,
    )

    session_mode_source = resolved_value_sources.get("session_mode")
    session_mode_is_explicit = (
        session_mode_source is not None and session_mode_source.origin != "default"
    )
    extensions = ResolvedProvider(
        name="pi",
        config=_build_pi_runtime_config(
            model=runtime_config.model,
            variant=variant,
            resolved_variant=runtime_config.variant,
            provider=provider,
            thinking=thinking,
            tools=tools,
            no_tools=no_tools,
            no_session=(
                _session_mode_to_pi_no_session(runtime_config.session_mode)
                if session_mode_is_explicit
                else None
            ),
            session_dir=session_dir,
            continue_last=continue_last,
            resume=pi_resume,
            offline=offline,
            selected_harness_config=selected_harness_config,
        ),
    )
    if extensions.config is not None:
        runtime_config = replace(
            runtime_config,
            session_mode=(
                "harnessbridge" if extensions.config.no_session else "native"
            ),
        )
    if extensions.config is not None and extensions.config.variant is not None:
        if extensions.config.model_thinking is not None:
            model_source = resolved_value_sources.get("model")
            if model_source is not None:
                resolved_value_sources["variant"] = model_source
        elif selected_harness is not None:
            resolved_value_sources["variant"] = _config_source(
                None, section=f"harness.{selected_harness}"
            )
        runtime_config = replace(runtime_config, variant=extensions.config.variant)
    if extensions.config is not None and extensions.config.resolved_model is not None:
        runtime_config = replace(runtime_config, model=extensions.config.resolved_model)
    return extensions, runtime_config


def _resolve_custom_extensions(
    *,
    selected_harness_config: dict[str, Any],
    runtime_config: RuntimeConfig,
    custom_profile: str | None = None,
    **_: Any,
) -> tuple[ResolvedProvider, RuntimeConfig]:
    from harnessbridge.config.provider_custom import (
        build_custom_runtime_config as _build_custom_runtime_config,
    )

    custom = _build_custom_runtime_config(
        profile=custom_profile,
        selected_harness_config=selected_harness_config,
    )
    if runtime_config.model is None and custom.model is not None:
        runtime_config = replace(runtime_config, model=custom.model)
    return ResolvedProvider(name="custom", config=custom), runtime_config


def _resolved_bool(section: dict[str, Any], key: str, default: bool) -> bool:
    value = _optional_bool(section, key)
    return default if value is None else value


def _resolve_session_ledger_config(config: dict[str, Any]) -> SessionLedgerConfig:
    section = config.get("session_ledger")
    if not isinstance(section, dict):
        section = {}
    enabled = _resolved_bool(section, "enabled", True)
    env_override = os.environ.get(HARNESSBRIDGE_SESSION_LEDGER_ENV)
    if env_override is not None:
        normalized = env_override.strip()
        if normalized not in {"0", "1"}:
            raise LaunchError(
                "Environment variable HARNESSBRIDGE_SESSION_LEDGER must be 0 or 1."
            )
        enabled = normalized == "1"
    return SessionLedgerConfig(
        enabled=enabled,
        store_prompts=_resolved_bool(section, "store_prompts", True),
        store_assistant_text=_resolved_bool(section, "store_assistant_text", True),
    )


def resolve_runtime_config(
    *,
    harness: str | None = None,
    model: str | None = None,
    agent_name: str | None = None,
    variant: str | None = None,
    session_mode: SessionMode | None = None,
    cwd: str | None = None,
    read_roots: tuple[str, ...] | None = None,
    write_roots: tuple[str, ...] | None = None,
    timeout: float | None = None,
    done_file: str | None = None,
    prompt_template_file: str | None = None,
    thread_file: str | None = None,
    thread_max_chars: int | None = None,
    poll_interval_seconds: float | None = None,
    terminate_grace_seconds: float | None = None,
    kill_grace_seconds: float | None = None,
    thread_join_timeout_seconds: float | None = None,
    capture_strategy: CaptureStrategy | None = None,
    max_stdout_bytes: int | None = None,
    max_stderr_bytes: int | None = None,
    max_combined_output_bytes: int | None = None,
    collect_events: bool | None = None,
    disable_extensions: bool | None = None,
    env: dict[str, str] | None = None,
    json_output: bool | None = None,
    title: str | None = None,
    codex_sandbox: str | None = None,
    codex_profile: str | None = None,
    codex_add_dirs: tuple[str, ...] | None = None,
    codex_config_overrides: dict[str, str] | None = None,
    codex_dangerously_bypass_approvals_and_sandbox: bool | None = None,
    copilot_permission_preset: str | None = None,
    copilot_add_dirs: tuple[str, ...] | None = None,
    copilot_allow_all_paths: bool | None = None,
    copilot_allow_tools: tuple[str, ...] | None = None,
    copilot_deny_tools: tuple[str, ...] | None = None,
    copilot_allow_urls: tuple[str, ...] | None = None,
    copilot_deny_urls: tuple[str, ...] | None = None,
    copilot_allow_all_urls: bool | None = None,
    copilot_continue: bool | None = None,
    copilot_resume: str | None = None,
    opencode_auto_title: bool | None = None,
    opencode_title_prefix: str | None = None,
    opencode_disable_prune: bool | None = None,
    opencode_disable_autocompact: bool | None = None,
    opencode_disable_claude_code_skills: bool | None = None,
    opencode_disable_default_plugins: bool | None = None,
    opencode_permission_json: str | None = None,
    pi_provider: str | None = None,
    pi_thinking: str | None = None,
    pi_tools: tuple[str, ...] | None = None,
    pi_no_tools: bool | None = None,
    pi_session_dir: str | None = None,
    pi_continue: bool | None = None,
    pi_resume: str | None = None,
    pi_offline: bool | None = None,
    custom_profile: str | None = None,
    config_profile: str | None = None,
    config_file: str | None = None,
) -> RuntimeConfig:
    del read_roots, write_roots
    return resolve_runtime_context(
        harness=harness,
        model=model,
        agent_name=agent_name,
        variant=variant,
        session_mode=session_mode,
        cwd=cwd,
        timeout=timeout,
        done_file=done_file,
        prompt_template_file=prompt_template_file,
        poll_interval_seconds=poll_interval_seconds,
        terminate_grace_seconds=terminate_grace_seconds,
        kill_grace_seconds=kill_grace_seconds,
        thread_join_timeout_seconds=thread_join_timeout_seconds,
        capture_strategy=capture_strategy,
        max_stdout_bytes=max_stdout_bytes,
        max_stderr_bytes=max_stderr_bytes,
        max_combined_output_bytes=max_combined_output_bytes,
        collect_events=collect_events,
        disable_extensions=disable_extensions,
        env=env,
        json_output=json_output,
        title=title,
        codex_sandbox=codex_sandbox,
        codex_profile=codex_profile,
        codex_add_dirs=codex_add_dirs,
        codex_config_overrides=codex_config_overrides,
        codex_dangerously_bypass_approvals_and_sandbox=codex_dangerously_bypass_approvals_and_sandbox,
        copilot_permission_preset=copilot_permission_preset,
        copilot_add_dirs=copilot_add_dirs,
        copilot_allow_all_paths=copilot_allow_all_paths,
        copilot_allow_tools=copilot_allow_tools,
        copilot_deny_tools=copilot_deny_tools,
        copilot_allow_urls=copilot_allow_urls,
        copilot_deny_urls=copilot_deny_urls,
        copilot_allow_all_urls=copilot_allow_all_urls,
        copilot_continue=copilot_continue,
        copilot_resume=copilot_resume,
        opencode_auto_title=opencode_auto_title,
        opencode_title_prefix=opencode_title_prefix,
        opencode_disable_prune=opencode_disable_prune,
        opencode_disable_autocompact=opencode_disable_autocompact,
        opencode_disable_claude_code_skills=opencode_disable_claude_code_skills,
        opencode_disable_default_plugins=opencode_disable_default_plugins,
        opencode_permission_json=opencode_permission_json,
        pi_provider=pi_provider,
        pi_thinking=pi_thinking,
        pi_tools=pi_tools,
        pi_no_tools=pi_no_tools,
        pi_session_dir=pi_session_dir,
        pi_continue=pi_continue,
        pi_resume=pi_resume,
        pi_offline=pi_offline,
        custom_profile=custom_profile,
        config_profile=config_profile,
        config_file=config_file,
    ).runtime_config


def resolve_runtime_context(
    *,
    harness: str | None = None,
    model: str | None = None,
    agent_name: str | None = None,
    variant: str | None = None,
    session_mode: SessionMode | None = None,
    cwd: str | None = None,
    read_roots: tuple[str, ...] | None = None,
    write_roots: tuple[str, ...] | None = None,
    timeout: float | None = None,
    done_file: str | None = None,
    prompt_template_file: str | None = None,
    thread_file: str | None = None,
    thread_max_chars: int | None = None,
    poll_interval_seconds: float | None = None,
    terminate_grace_seconds: float | None = None,
    kill_grace_seconds: float | None = None,
    thread_join_timeout_seconds: float | None = None,
    capture_strategy: CaptureStrategy | None = None,
    max_stdout_bytes: int | None = None,
    max_stderr_bytes: int | None = None,
    max_combined_output_bytes: int | None = None,
    collect_events: bool | None = None,
    disable_extensions: bool | None = None,
    env: dict[str, str] | None = None,
    json_output: bool | None = None,
    title: str | None = None,
    codex_sandbox: str | None = None,
    codex_profile: str | None = None,
    codex_add_dirs: tuple[str, ...] | None = None,
    codex_config_overrides: dict[str, str] | None = None,
    codex_dangerously_bypass_approvals_and_sandbox: bool | None = None,
    copilot_permission_preset: str | None = None,
    copilot_add_dirs: tuple[str, ...] | None = None,
    copilot_allow_all_paths: bool | None = None,
    copilot_allow_tools: tuple[str, ...] | None = None,
    copilot_deny_tools: tuple[str, ...] | None = None,
    copilot_allow_urls: tuple[str, ...] | None = None,
    copilot_deny_urls: tuple[str, ...] | None = None,
    copilot_allow_all_urls: bool | None = None,
    copilot_continue: bool | None = None,
    copilot_resume: str | None = None,
    opencode_auto_title: bool | None = None,
    opencode_title_prefix: str | None = None,
    opencode_disable_prune: bool | None = None,
    opencode_disable_autocompact: bool | None = None,
    opencode_disable_claude_code_skills: bool | None = None,
    opencode_disable_default_plugins: bool | None = None,
    opencode_permission_json: str | None = None,
    pi_provider: str | None = None,
    pi_thinking: str | None = None,
    pi_tools: tuple[str, ...] | None = None,
    pi_no_tools: bool | None = None,
    pi_session_dir: str | None = None,
    pi_continue: bool | None = None,
    pi_resume: str | None = None,
    pi_offline: bool | None = None,
    custom_profile: str | None = None,
    config_profile: str | None = None,
    config_file: str | None = None,
) -> ResolvedRuntimeContext:
    del read_roots, write_roots, thread_file, thread_max_chars
    merged_config = _load_merged_config(
        config_file,
        config_profile=config_profile,
        harness=harness,
    )
    config = merged_config.data
    selected_harness = harness or _optional_string(config, "default_harness")
    selected_harness_config = (
        _harness_config(config, selected_harness) if selected_harness else {}
    )
    resolved_env = _resolve_env(
        config=config,
        harness_config=selected_harness_config,
        explicit_env=env,
    )
    resolved_value_sources: dict[str, ResolvedValueSource] = {
        "harness": _resolved_harness_source(
            explicit_harness=harness,
            selected_harness=selected_harness,
            source_map=merged_config.source_map,
        ),
        "config_profile": _resolved_profile_source(
            explicit_profile=config_profile,
            selected_profile=merged_config.selected_profile,
            selected_harness=selected_harness,
            source_map=merged_config.source_map,
        ),
    }

    def resolve_value(
        runtime_key: str,
        config_key: str,
        explicit_value: Any,
        getter: Any,
    ) -> Any:
        value, source = _resolve_with_source(
            explicit_value=explicit_value,
            selected_harness_config=selected_harness_config,
            harness_name=selected_harness,
            key=config_key,
            getter=getter,
            source_map=merged_config.source_map,
        )
        resolved_value_sources[runtime_key] = source
        return value

    explicit_runtime_values: dict[str, Any] = {
        "model": model,
        "agent_name": agent_name,
        "variant": variant,
        "cwd": cwd,
        "timeout": timeout,
        "done_file": done_file,
        "prompt_template_file": prompt_template_file,
        "poll_interval_seconds": poll_interval_seconds,
        "terminate_grace_seconds": terminate_grace_seconds,
        "kill_grace_seconds": kill_grace_seconds,
        "thread_join_timeout_seconds": thread_join_timeout_seconds,
        "capture_strategy": capture_strategy,
        "max_stdout_bytes": max_stdout_bytes,
        "max_stderr_bytes": max_stderr_bytes,
        "max_combined_output_bytes": max_combined_output_bytes,
        "collect_events": collect_events,
        "disable_extensions": disable_extensions,
        "json_output": json_output,
        "env_policy": None,
        "pass_env": None,
        "unset_env": None,
    }
    resolved_runtime_values: dict[str, Any] = {}
    for field in _RUNTIME_FIELDS:
        resolved_runtime_values[field.runtime_key] = resolve_value(
            field.runtime_key,
            field.config_key,
            explicit_runtime_values[field.runtime_key],
            field.getter,
        )
    if resolved_runtime_values.get("env_policy") is None:
        resolved_runtime_values["env_policy"] = "inherit"
    if resolved_runtime_values.get("pass_env") is None:
        resolved_runtime_values["pass_env"] = ()
    if resolved_runtime_values.get("unset_env") is None:
        resolved_runtime_values["unset_env"] = ()

    runtime_config = RuntimeConfig(
        harness=selected_harness,
        session_mode="harnessbridge",
        env=resolved_env or None,
        **resolved_runtime_values,
    )
    resolved_value_sources["env"] = _resolved_env_source(
        harness_name=selected_harness,
        harness_config=selected_harness_config,
        explicit_env=env,
        source_map=merged_config.source_map,
    )
    session_mode_resolution = _resolve_session_mode(
        selected_harness=selected_harness,
        selected_harness_config=selected_harness_config,
        source_map=merged_config.source_map,
        explicit_session_mode=session_mode,
    )
    runtime_config = replace(runtime_config, session_mode=session_mode_resolution.value)
    resolved_value_sources["session_mode"] = session_mode_resolution.source
    native_selector_source = _native_session_selector_source(
        selected_harness=selected_harness,
        selected_harness_config=selected_harness_config,
        source_map=merged_config.source_map,
        continue_last=(pi_continue if selected_harness == "pi" else copilot_continue),
        resume=pi_resume if selected_harness == "pi" else copilot_resume,
        session_dir=pi_session_dir if selected_harness == "pi" else None,
    )
    runtime_config, resolved_value_sources["session_mode"] = (
        _apply_native_session_selector_mode(
            runtime_config=runtime_config,
            session_mode_source=resolved_value_sources["session_mode"],
            selector_source=native_selector_source,
        )
    )

    provider_options = {
        "codex_sandbox": codex_sandbox,
        "codex_profile": codex_profile,
        "codex_add_dirs": codex_add_dirs,
        "codex_config_overrides": codex_config_overrides,
        "codex_dangerously_bypass_approvals_and_sandbox": (
            codex_dangerously_bypass_approvals_and_sandbox
        ),
        "copilot_permission_preset": copilot_permission_preset,
        "copilot_add_dirs": copilot_add_dirs,
        "copilot_allow_all_paths": copilot_allow_all_paths,
        "copilot_allow_tools": copilot_allow_tools,
        "copilot_deny_tools": copilot_deny_tools,
        "copilot_allow_urls": copilot_allow_urls,
        "copilot_deny_urls": copilot_deny_urls,
        "copilot_allow_all_urls": copilot_allow_all_urls,
        "copilot_continue": copilot_continue,
        "copilot_resume": copilot_resume,
        "opencode_auto_title": opencode_auto_title,
        "opencode_title_prefix": opencode_title_prefix,
        "opencode_disable_prune": opencode_disable_prune,
        "opencode_disable_autocompact": opencode_disable_autocompact,
        "opencode_disable_claude_code_skills": opencode_disable_claude_code_skills,
        "opencode_disable_default_plugins": opencode_disable_default_plugins,
        "opencode_permission_json": opencode_permission_json,
        "pi_provider": pi_provider,
        "pi_thinking": pi_thinking,
        "pi_tools": pi_tools,
        "pi_no_tools": pi_no_tools,
        "pi_session_dir": pi_session_dir,
        "pi_continue": pi_continue,
        "pi_resume": pi_resume,
        "pi_offline": pi_offline,
        "custom_profile": custom_profile,
    }
    for installed_plugin in iter_plugins():
        if installed_plugin.config is not None:
            installed_plugin.config.validate_options(
                provider_options,
                selected_harness=selected_harness,
            )

    extensions = ResolvedProvider(
        name=selected_harness,
        disable_extensions=runtime_config.disable_extensions,
    )
    if selected_harness is not None:
        plugin = get_plugin(selected_harness)
        if plugin.config is not None:
            provider_result = plugin.config.resolve(
                section=selected_harness_config,
                explicit=provider_options,
                runtime_config=runtime_config,
                context={
                    "selected_harness": selected_harness,
                    "resolved_value_sources": resolved_value_sources,
                    "title": title,
                    "codex_sandbox": codex_sandbox,
                    "codex_profile": codex_profile,
                    "codex_add_dirs": codex_add_dirs,
                    "codex_config_overrides": codex_config_overrides,
                    "codex_dangerously_bypass_approvals_and_sandbox": (
                        codex_dangerously_bypass_approvals_and_sandbox
                    ),
                    "permission_preset": copilot_permission_preset,
                    "add_dirs": copilot_add_dirs,
                    "allow_all_paths": copilot_allow_all_paths,
                    "allow_tools": copilot_allow_tools,
                    "deny_tools": copilot_deny_tools,
                    "allow_urls": copilot_allow_urls,
                    "deny_urls": copilot_deny_urls,
                    "allow_all_urls": copilot_allow_all_urls,
                    "continue_last": pi_continue
                    if selected_harness == "pi"
                    else copilot_continue,
                    "copilot_resume": copilot_resume,
                    "auto_title": opencode_auto_title,
                    "title_prefix": opencode_title_prefix,
                    "disable_prune": opencode_disable_prune,
                    "disable_autocompact": opencode_disable_autocompact,
                    "disable_claude_code_skills": opencode_disable_claude_code_skills,
                    "disable_default_plugins": opencode_disable_default_plugins,
                    "permission_json": opencode_permission_json,
                    "variant": variant,
                    "provider": pi_provider,
                    "thinking": pi_thinking,
                    "tools": pi_tools,
                    "no_tools": pi_no_tools,
                    "session_dir": pi_session_dir,
                    "pi_resume": pi_resume,
                    "offline": pi_offline,
                    "custom_profile": custom_profile,
                },
            )
            if provider_result is not None:
                extensions, runtime_config = provider_result
        extensions = _with_common_extensions(
            extensions,
            runtime_config=runtime_config,
        )
    return ResolvedRuntimeContext(
        runtime_config=runtime_config,
        merged_config=merged_config,
        resolved_value_sources=resolved_value_sources,
        provider=extensions,
        session_ledger=_resolve_session_ledger_config(config),
    )


def value_source_to_dict(
    source: ResolvedValueSource | None,
) -> dict[str, str | None] | None:
    if source is None:
        return None
    return {
        "origin": source.origin,
        "path": str(source.path) if source.path is not None else None,
        "section": source.section,
    }


def provider_settings_payload(
    harness_name: str | None,
    *,
    extensions: ResolvedProvider,
) -> dict[str, object] | None:
    if harness_name is None:
        return None
    plugin = get_plugin(harness_name)
    if plugin.config is None:
        return None
    payload = plugin.config.payload(extensions.config)
    return dict(payload) if payload is not None else None


def _config_source(path: Path | None, *, section: str | None) -> ResolvedValueSource:
    return ResolvedValueSource(origin="config", path=path, section=section)


def _native_session_selector_source(
    *,
    selected_harness: str | None,
    selected_harness_config: dict[str, Any],
    source_map: dict[tuple[str, ...], Path],
    continue_last: bool | None,
    resume: str | None,
    session_dir: str | None = None,
) -> ResolvedValueSource | None:
    if selected_harness not in {"copilot", "pi"}:
        return None
    if session_dir is not None:
        return ResolvedValueSource(origin="cli")
    if continue_last:
        return ResolvedValueSource(origin="cli")
    if resume is not None:
        return ResolvedValueSource(origin="cli")

    if (
        selected_harness == "pi"
        and _optional_string(selected_harness_config, "session_dir") is not None
    ):
        return _config_source(
            source_map.get(("harness", selected_harness, "session_dir")),
            section=f"harness.{selected_harness}",
        )
    if _optional_bool(selected_harness_config, "continue_last") is True:
        return _config_source(
            source_map.get(("harness", selected_harness, "continue_last")),
            section=f"harness.{selected_harness}",
        )
    if _optional_string(selected_harness_config, "resume") is not None:
        return _config_source(
            source_map.get(("harness", selected_harness, "resume")),
            section=f"harness.{selected_harness}",
        )
    return None


def _apply_native_session_selector_mode(
    *,
    runtime_config: RuntimeConfig,
    session_mode_source: ResolvedValueSource,
    selector_source: ResolvedValueSource | None,
) -> tuple[RuntimeConfig, ResolvedValueSource]:
    if selector_source is None:
        return runtime_config, session_mode_source
    if (
        runtime_config.session_mode == "harnessbridge"
        and session_mode_source.origin != "default"
    ):
        raise LaunchError(_NATIVE_SESSION_OPTION_ERROR)
    if runtime_config.session_mode == "native":
        return runtime_config, session_mode_source
    return replace(runtime_config, session_mode="native"), selector_source


def _resolved_harness_source(
    *,
    explicit_harness: str | None,
    selected_harness: str | None,
    source_map: dict[tuple[str, ...], Path],
) -> ResolvedValueSource:
    if explicit_harness is not None:
        return ResolvedValueSource(origin="cli")
    if selected_harness is not None:
        return _config_source(source_map.get(("default_harness",)), section="top-level")
    return ResolvedValueSource(origin="default")


def _resolved_profile_source(
    *,
    explicit_profile: str | None,
    selected_profile: str | None,
    selected_harness: str | None,
    source_map: dict[tuple[str, ...], Path],
) -> ResolvedValueSource:
    if explicit_profile is not None:
        return ResolvedValueSource(origin="cli")
    if selected_profile is not None and selected_harness is not None:
        return _config_source(
            source_map.get(("default_profile", selected_harness)),
            section="default_profile",
        )
    return ResolvedValueSource(origin="default")


def _resolved_env_source(
    *,
    harness_name: str | None,
    harness_config: dict[str, Any],
    explicit_env: dict[str, str] | None,
    source_map: dict[tuple[str, ...], Path],
) -> ResolvedValueSource:
    if explicit_env is not None:
        return ResolvedValueSource(origin="cli")
    harness_env = _optional_string_table(harness_config, "env")
    if harness_env is not None and harness_name is not None:
        return _config_source(
            source_map.get(("harness", harness_name, "env")),
            section=f"harness.{harness_name}",
        )
    return ResolvedValueSource(origin="default")
