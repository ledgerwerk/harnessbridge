from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

from harnessbridge.config.models import (
    HarnessExtensions,
    MergedConfig,
    ResolvedRuntimeContext,
    RuntimeConfig,
)
from harnessbridge.config.providers import (
    build_codex_runtime_config as _build_codex_runtime_config,
)
from harnessbridge.config.providers import (
    build_copilot_runtime_config as _build_copilot_runtime_config,
)
from harnessbridge.config.providers import (
    build_opencode_runtime_config as _build_opencode_runtime_config,
)
from harnessbridge.config.providers import (
    build_pi_runtime_config as _build_pi_runtime_config,
)
from harnessbridge.config.providers import (
    codex_config_payload as _codex_config_payload,
)
from harnessbridge.config.providers import (
    copilot_config_payload as _copilot_config_payload,
)
from harnessbridge.config.providers import (
    opencode_config_payload as _opencode_config_payload,
)
from harnessbridge.config.providers import pi_config_payload as _pi_config_payload
from harnessbridge.config.providers import provider_config as _provider_config
from harnessbridge.config.providers import (
    require_provider_harness as _require_provider_harness,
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
from harnessbridge.config.validation import optional_string_table as _optional_string_table
from harnessbridge.models import CaptureStrategy, SessionMode
from harnessbridge.sessions.modes import (
    resolve_session_mode as _resolve_session_mode,
)
from harnessbridge.sessions.modes import (
    session_mode_to_codex_ephemeral as _session_mode_to_codex_ephemeral,
)
from harnessbridge.sessions.modes import (
    session_mode_to_pi_no_session as _session_mode_to_pi_no_session,
)


def _load_merged_config(config_file: str | None) -> MergedConfig:
    from harnessbridge import config as config_module

    return config_module.load_merged_config(config_file)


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
    poll_interval_seconds: float | None = None,
    terminate_grace_seconds: float | None = None,
    kill_grace_seconds: float | None = None,
    thread_join_timeout_seconds: float | None = None,
    capture_strategy: CaptureStrategy | None = None,
    max_stdout_bytes: int | None = None,
    max_stderr_bytes: int | None = None,
    max_combined_output_bytes: int | None = None,
    collect_events: bool | None = None,
    collect_usage: bool | None = None,
    env: dict[str, str] | None = None,
    json_output: bool | None = None,
    title: str | None = None,
    codex_ephemeral: bool | None = None,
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
    pi_no_session: bool | None = None,
    pi_session_dir: str | None = None,
    pi_continue: bool | None = None,
    pi_resume: str | None = None,
    pi_offline: bool | None = None,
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
        collect_usage=collect_usage,
        env=env,
        json_output=json_output,
        title=title,
        codex_ephemeral=codex_ephemeral,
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
        pi_no_session=pi_no_session,
        pi_session_dir=pi_session_dir,
        pi_continue=pi_continue,
        pi_resume=pi_resume,
        pi_offline=pi_offline,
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
    poll_interval_seconds: float | None = None,
    terminate_grace_seconds: float | None = None,
    kill_grace_seconds: float | None = None,
    thread_join_timeout_seconds: float | None = None,
    capture_strategy: CaptureStrategy | None = None,
    max_stdout_bytes: int | None = None,
    max_stderr_bytes: int | None = None,
    max_combined_output_bytes: int | None = None,
    collect_events: bool | None = None,
    collect_usage: bool | None = None,
    env: dict[str, str] | None = None,
    json_output: bool | None = None,
    title: str | None = None,
    codex_ephemeral: bool | None = None,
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
    pi_no_session: bool | None = None,
    pi_session_dir: str | None = None,
    pi_continue: bool | None = None,
    pi_resume: str | None = None,
    pi_offline: bool | None = None,
    config_file: str | None = None,
) -> ResolvedRuntimeContext:
    del read_roots, write_roots
    merged_config = _load_merged_config(config_file)
    config = merged_config.data
    selected_harness = harness or _optional_string(config, "harness")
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
        )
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
            config=config,
            harness_name=selected_harness,
            key=config_key,
            getter=getter,
            source_map=merged_config.source_map,
        )
        resolved_value_sources[runtime_key] = source
        return value

    runtime_config = RuntimeConfig(
        harness=selected_harness,
        model=resolve_value("model", "model", model, _optional_string),
        agent_name=resolve_value(
            "agent_name",
            "agent_name",
            agent_name,
            _optional_string,
        ),
        variant=resolve_value("variant", "variant", variant, _optional_string),
        session_mode="transient",
        cwd=resolve_value("cwd", "cwd", cwd, _optional_string),
        timeout=resolve_value("timeout", "timeout", timeout, _optional_number),
        done_file=resolve_value("done_file", "done_file", done_file, _optional_string),
        prompt_template_file=resolve_value(
            "prompt_template_file",
            "prompt_template_file",
            prompt_template_file,
            _optional_string,
        ),
        poll_interval_seconds=resolve_value(
            "poll_interval_seconds",
            "poll_interval_seconds",
            poll_interval_seconds,
            _optional_number,
        ),
        terminate_grace_seconds=resolve_value(
            "terminate_grace_seconds",
            "terminate_grace_seconds",
            terminate_grace_seconds,
            _optional_number,
        ),
        kill_grace_seconds=resolve_value(
            "kill_grace_seconds",
            "kill_grace_seconds",
            kill_grace_seconds,
            _optional_number,
        ),
        thread_join_timeout_seconds=resolve_value(
            "thread_join_timeout_seconds",
            "thread_join_timeout_seconds",
            thread_join_timeout_seconds,
            _optional_number,
        ),
        capture_strategy=resolve_value(
            "capture_strategy",
            "capture_strategy",
            capture_strategy,
            _optional_capture_strategy,
        ),
        max_stdout_bytes=resolve_value(
            "max_stdout_bytes",
            "max_stdout_bytes",
            max_stdout_bytes,
            _optional_int,
        ),
        max_stderr_bytes=resolve_value(
            "max_stderr_bytes",
            "max_stderr_bytes",
            max_stderr_bytes,
            _optional_int,
        ),
        max_combined_output_bytes=resolve_value(
            "max_combined_output_bytes",
            "max_combined_output_bytes",
            max_combined_output_bytes,
            _optional_int,
        ),
        collect_events=resolve_value(
            "collect_events",
            "collect_events",
            collect_events,
            _optional_bool,
        ),
        collect_usage=resolve_value(
            "collect_usage",
            "collect_usage",
            collect_usage,
            _optional_bool,
        ),
        env=resolved_env or None,
        json_output=resolve_value(
            "json_output",
            "json",
            json_output,
            _optional_bool,
        ),
    )
    resolved_value_sources["env"] = _resolved_env_source(
        config=config,
        harness_name=selected_harness,
        harness_config=selected_harness_config,
        explicit_env=env,
        source_map=merged_config.source_map,
    )
    session_mode_resolution = _resolve_session_mode(
        selected_harness=selected_harness,
        config=config,
        selected_harness_config=selected_harness_config,
        source_map=merged_config.source_map,
        explicit_session_mode=session_mode,
        provider_defaults=(
            _provider_config(config, selected_harness)
            if selected_harness in {"codex", "pi"}
            else {}
        ),
        codex_ephemeral=codex_ephemeral,
        pi_no_session=pi_no_session,
    )
    runtime_config = replace(runtime_config, session_mode=session_mode_resolution.value)
    resolved_value_sources["session_mode"] = session_mode_resolution.source

    explicit_codex_values = (codex_ephemeral,)
    _require_provider_harness(
        provider="codex",
        selected_harness=selected_harness,
        explicit_values=explicit_codex_values,
    )

    explicit_copilot_values = (
        copilot_permission_preset,
        copilot_add_dirs,
        copilot_allow_all_paths,
        copilot_allow_tools,
        copilot_deny_tools,
        copilot_allow_urls,
        copilot_deny_urls,
        copilot_allow_all_urls,
        copilot_continue,
        copilot_resume,
    )
    _require_provider_harness(
        provider="copilot",
        selected_harness=selected_harness,
        explicit_values=explicit_copilot_values,
    )

    explicit_opencode_values = (
        opencode_auto_title,
        opencode_title_prefix,
        opencode_disable_prune,
        opencode_disable_autocompact,
        opencode_disable_claude_code_skills,
        opencode_disable_default_plugins,
        opencode_permission_json,
    )
    _require_provider_harness(
        provider="opencode",
        selected_harness=selected_harness,
        explicit_values=explicit_opencode_values,
    )
    explicit_pi_values = (
        pi_provider,
        pi_thinking,
        pi_tools,
        pi_no_tools,
        pi_no_session,
        pi_session_dir,
        pi_continue,
        pi_resume,
        pi_offline,
    )
    _require_provider_harness(
        provider="pi",
        selected_harness=selected_harness,
        explicit_values=explicit_pi_values,
    )

    extensions = HarnessExtensions()
    if selected_harness == "codex":
        provider_defaults = _provider_config(config, "codex")
        extensions = HarnessExtensions(
            codex=_build_codex_runtime_config(
                ephemeral=_session_mode_to_codex_ephemeral(runtime_config.session_mode),
                selected_harness_config=selected_harness_config,
                provider_defaults=provider_defaults,
            )
        )
    if selected_harness == "copilot":
        provider_defaults = _provider_config(config, "copilot")
        extensions = HarnessExtensions(
            copilot=_build_copilot_runtime_config(
                title=title,
                permission_preset=copilot_permission_preset,
                add_dirs=copilot_add_dirs,
                allow_all_paths=copilot_allow_all_paths,
                allow_tools=copilot_allow_tools,
                deny_tools=copilot_deny_tools,
                allow_urls=copilot_allow_urls,
                deny_urls=copilot_deny_urls,
                allow_all_urls=copilot_allow_all_urls,
                continue_last=copilot_continue,
                resume=copilot_resume,
                selected_harness_config=selected_harness_config,
                provider_defaults=provider_defaults,
            )
        )
    if selected_harness == "opencode":
        provider_defaults = _provider_config(config, "opencode")
        extensions = HarnessExtensions(
            opencode=_build_opencode_runtime_config(
                title=title,
                auto_title=opencode_auto_title,
                title_prefix=opencode_title_prefix,
                disable_prune=opencode_disable_prune,
                disable_autocompact=opencode_disable_autocompact,
                disable_claude_code_skills=opencode_disable_claude_code_skills,
                disable_default_plugins=opencode_disable_default_plugins,
                permission_json=opencode_permission_json,
                selected_harness_config=selected_harness_config,
                provider_defaults=provider_defaults,
            )
        )
    if selected_harness == "pi":
        provider_defaults = _provider_config(config, "pi")
        extensions = HarnessExtensions(
            pi=_build_pi_runtime_config(
                model=runtime_config.model,
                variant=variant,
                resolved_variant=runtime_config.variant,
                provider=pi_provider,
                thinking=pi_thinking,
                tools=pi_tools,
                no_tools=pi_no_tools,
                no_session=_session_mode_to_pi_no_session(runtime_config.session_mode),
                session_dir=pi_session_dir,
                continue_last=pi_continue,
                resume=pi_resume,
                offline=pi_offline,
                selected_harness_config=selected_harness_config,
                provider_defaults=provider_defaults,
            )
        )
        if extensions.pi is not None and extensions.pi.variant is not None:
            runtime_config = replace(runtime_config, variant=extensions.pi.variant)
        if extensions.pi is not None and extensions.pi.resolved_model is not None:
            runtime_config = replace(runtime_config, model=extensions.pi.resolved_model)
    return ResolvedRuntimeContext(
        runtime_config=runtime_config,
        merged_config=merged_config,
        resolved_value_sources=resolved_value_sources,
        extensions=extensions,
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
    extensions: HarnessExtensions,
) -> dict[str, object] | None:
    if harness_name == "codex":
        return _codex_config_payload(extensions.codex)
    if harness_name == "opencode":
        return _opencode_config_payload(extensions.opencode)
    if harness_name == "copilot":
        return _copilot_config_payload(extensions.copilot)
    if harness_name == "pi":
        return _pi_config_payload(extensions.pi)
    return None


def _config_source(path: Path | None, *, section: str | None) -> ResolvedValueSource:
    return ResolvedValueSource(origin="config", path=path, section=section)


def _resolved_harness_source(
    *,
    explicit_harness: str | None,
    selected_harness: str | None,
    source_map: dict[tuple[str, ...], Path],
) -> ResolvedValueSource:
    if explicit_harness is not None:
        return ResolvedValueSource(origin="cli")
    if selected_harness is not None:
        return _config_source(source_map.get(("harness",)), section="top-level")
    return ResolvedValueSource(origin="default")


def _resolved_env_source(
    *,
    config: dict[str, Any],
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
            source_map.get(("harnesses", harness_name, "env")),
            section=f"harnesses.{harness_name}",
        )
    if _optional_string_table(config, "env") is not None:
        return _config_source(source_map.get(("env",)), section="top-level")
    return ResolvedValueSource(origin="default")
