from __future__ import annotations

import os
import shlex
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from harnessbridge.adapters import get_harness
from harnessbridge.adapters.base import BaseHarness
from harnessbridge.config import (
    ResolvedRuntimeContext,
    provider_settings_payload,
    resolve_runtime_context,
    value_source_to_dict,
)
from harnessbridge.errors import (
    HarnessNotInstalledError,
    LaunchError,
    UnsupportedCapabilityError,
)
from harnessbridge.models import SessionMode

_ENV_SECRET_MARKERS = ("KEY", "TOKEN", "SECRET", "PASSWORD")


@dataclass(slots=True, frozen=True)
class PreparedNativeCommand:
    utility_name: str
    harness: str
    argv: list[str]
    command_display: str
    cwd: str | None
    env: dict[str, str]
    env_overlay: dict[str, str]
    runtime_context: ResolvedRuntimeContext


def prepare_native_interactive_command(
    *,
    harness: str,
    messages: Sequence[str],
    config_file: str | None,
    config_profile: str | None,
    cwd: str | None,
    env: dict[str, str] | None,
    model: str | None,
    agent_name: str | None,
    variant: str | None,
    session_mode: SessionMode | None,
    disable_extensions: bool | None,
    title: str | None,
    read_roots: tuple[str, ...] | None = None,
    write_roots: tuple[str, ...] | None = None,
    extra_args: tuple[str, ...] = (),
    command_override: tuple[str, ...] = (),
    provider_options: dict[str, object] | None = None,
) -> PreparedNativeCommand:
    runtime_context = resolve_runtime_context(
        harness=harness,
        model=model,
        agent_name=agent_name,
        variant=variant,
        session_mode=session_mode,
        disable_extensions=disable_extensions,
        cwd=cwd,
        env=env,
        title=title,
        read_roots=read_roots,
        write_roots=write_roots,
        config_profile=config_profile,
        config_file=config_file,
        provider_options=provider_options or {},
    )
    adapter = _require_interactive_harness(harness)
    if command_override:
        argv = list(command_override)
    else:
        argv = adapter.build_interactive_command(
            messages,
            model=runtime_context.runtime_config.model,
            agent_name=runtime_context.runtime_config.agent_name,
            variant=runtime_context.runtime_config.variant,
            extensions=runtime_context.extensions,
            cwd=runtime_context.runtime_config.cwd,
        )
        if extra_args:
            argv = argv + list(extra_args)
    harness_env = adapter.config_env(
        primary_config_root=runtime_context.primary_config_root
    )
    provider_env = adapter.runtime_env(extensions=runtime_context.extensions)
    return PreparedNativeCommand(
        utility_name="interactive",
        harness=harness,
        argv=argv,
        command_display=shlex.join(argv),
        cwd=runtime_context.runtime_config.cwd,
        env=_build_child_env(runtime_context, harness_env, provider_env),
        env_overlay=_build_env_overlay(runtime_context, harness_env, provider_env),
        runtime_context=runtime_context,
    )


def run_native_command(prepared: PreparedNativeCommand) -> int:
    completed = subprocess.run(
        prepared.argv,
        check=False,
        cwd=prepared.cwd,
        env=prepared.env,
    )
    return int(completed.returncode)


def build_native_utility_dry_run_payload(
    prepared: PreparedNativeCommand,
) -> dict[str, object]:
    redacted_overlay, redacted_overlay_keys = _redact_env(prepared.env_overlay)
    redacted_env, redacted_env_keys = _redact_env(prepared.env)
    return {
        "kind": "native_utility_dry_run",
        "version": 1,
        "summary": {
            "harness": prepared.harness,
            "utility": prepared.utility_name,
        },
        "command": {
            "argv": list(prepared.argv),
            "display": prepared.command_display,
        },
        "cwd": prepared.cwd,
        "config": {
            "selected_profile": prepared.runtime_context.merged_config.selected_profile,
            "discovered_config_files": [
                str(path) for path in prepared.runtime_context.discovered_config_files
            ],
            "value_sources": {
                key: payload
                for key, source in (
                    prepared.runtime_context.resolved_value_sources.items()
                )
                if (payload := value_source_to_dict(source)) is not None
            },
        },
        "provider_settings": provider_settings_payload(
            prepared.harness,
            extensions=prepared.runtime_context.extensions,
        ),
        "environment": {
            "overlay": redacted_overlay,
            "effective": redacted_env,
            "redacted_keys": sorted(
                set(redacted_overlay_keys) | set(redacted_env_keys)
            ),
        },
    }


def _require_interactive_harness(harness_name: str) -> BaseHarness:
    harness = get_harness(harness_name)
    if not isinstance(harness, BaseHarness):
        raise LaunchError(f"Registered {harness_name!r} harness is invalid.")
    if not harness.is_available():
        raise HarnessNotInstalledError(
            f"{harness_name!r} is not installed or not available on PATH."
        )
    if not harness.supports_interactive():
        raise UnsupportedCapabilityError(
            f"Harness {harness_name!r} does not support interactive launch."
        )
    return harness


def _build_child_env(
    runtime_context: ResolvedRuntimeContext,
    harness_env: dict[str, str],
    provider_env: dict[str, str],
    *,
    inherited_env: Mapping[str, str] | None = None,
) -> dict[str, str]:
    source_env = dict(os.environ if inherited_env is None else inherited_env)
    config = runtime_context.runtime_config
    policy = getattr(config, "env_policy", None) or "inherit"
    pass_env = set(getattr(config, "pass_env", ()) or ())
    if policy == "inherit":
        child_env = dict(source_env)
    elif policy in {"clean", "allowlist"}:
        child_env = {key: source_env[key] for key in pass_env if key in source_env}
    else:
        raise LaunchError(f"Unknown env_policy {policy!r}.")
    child_env.update(harness_env)
    child_env.update(provider_env)
    if config.env:
        child_env.update(config.env)
    for key in getattr(config, "unset_env", ()) or ():
        child_env.pop(key, None)
    return child_env


def _build_env_overlay(
    runtime_context: ResolvedRuntimeContext,
    harness_env: dict[str, str],
    provider_env: dict[str, str],
) -> dict[str, str]:
    overlay: dict[str, str] = {}
    overlay.update(harness_env)
    overlay.update(provider_env)
    if runtime_context.runtime_config.env:
        overlay.update(runtime_context.runtime_config.env)
    for key in getattr(runtime_context.runtime_config, "unset_env", ()) or ():
        overlay.pop(key, None)
    return overlay


def _redact_env(env: Mapping[str, str]) -> tuple[dict[str, str], list[str]]:
    redacted: dict[str, str] = {}
    redacted_keys: list[str] = []
    for key, value in env.items():
        if any(marker in key.upper() for marker in _ENV_SECRET_MARKERS):
            redacted[key] = "***"
            redacted_keys.append(key)
        else:
            redacted[key] = value
    return redacted, redacted_keys
