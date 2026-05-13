from __future__ import annotations

import os
import shlex
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from harnessbridge.adapters import get_harness
from harnessbridge.adapters.pi import PiHarness
from harnessbridge.config import (
    HarnessExtensions,
    ResolvedRuntimeContext,
    provider_settings_payload,
    resolve_runtime_context,
    value_source_to_dict,
)
from harnessbridge.errors import HarnessNotInstalledError, LaunchError
from harnessbridge.models import SessionMode

_PI_SESSION_KEYS = frozenset({"no_session", "session_dir", "continue_last", "resume"})
_ENV_SECRET_MARKERS = ("KEY", "TOKEN", "SECRET", "PASSWORD")


@dataclass(slots=True, frozen=True)
class PreparedPiUtilityCommand:
    utility_name: str
    argv: list[str]
    command_display: str
    cwd: str | None
    env: dict[str, str]
    env_overlay: dict[str, str]
    runtime_context: ResolvedRuntimeContext


def prepare_pi_interactive_command(
    *,
    messages: Sequence[str],
    config_file: str | None,
    config_profile: str | None,
    cwd: str | None,
    env: dict[str, str] | None,
    model: str | None,
    variant: str | None,
    session_mode: SessionMode | None,
    disable_extensions: bool | None,
    provider: str | None,
    thinking: str | None,
    tools: tuple[str, ...] | None,
    no_tools: bool | None,
    no_session: bool | None,
    session_dir: str | None,
    continue_last: bool | None,
    resume: str | None,
    offline: bool | None,
) -> PreparedPiUtilityCommand:
    runtime_context = resolve_runtime_context(
        harness="pi",
        model=model,
        variant=variant,
        session_mode=session_mode,
        disable_extensions=disable_extensions,
        cwd=cwd,
        env=env,
        pi_provider=provider,
        pi_thinking=thinking,
        pi_tools=tools,
        pi_no_tools=no_tools,
        pi_no_session=no_session,
        pi_session_dir=session_dir,
        pi_continue=continue_last,
        pi_resume=resume,
        pi_offline=offline,
        config_profile=config_profile,
        config_file=config_file,
    )
    harness = _require_pi_harness()
    extensions = _interactive_extensions(
        runtime_context,
        session_mode=session_mode,
        no_session=no_session,
        session_dir=session_dir,
        continue_last=continue_last,
        resume=resume,
    )
    return _prepare_pi_utility_command(
        utility_name="interactive",
        runtime_context=runtime_context,
        harness=harness,
        extensions=extensions,
        argv=harness.build_interactive_command(
            messages,
            model=runtime_context.runtime_config.model,
            variant=runtime_context.runtime_config.variant,
            extensions=extensions,
        ),
    )


def prepare_pi_list_models_command(
    *,
    search: str | None,
    config_file: str | None,
    config_profile: str | None,
    cwd: str | None,
    env: dict[str, str] | None,
    disable_extensions: bool | None,
    provider: str | None,
    offline: bool | None,
) -> PreparedPiUtilityCommand:
    runtime_context = resolve_runtime_context(
        harness="pi",
        disable_extensions=disable_extensions,
        cwd=cwd,
        env=env,
        pi_provider=provider,
        pi_offline=offline,
        config_profile=config_profile,
        config_file=config_file,
    )
    harness = _require_pi_harness()
    return _prepare_pi_utility_command(
        utility_name="list-models",
        runtime_context=runtime_context,
        harness=harness,
        extensions=runtime_context.extensions,
        argv=harness.build_list_models_command(
            search,
            extensions=runtime_context.extensions,
        ),
    )


def prepare_pi_install_command(
    *,
    source: str,
    local: bool,
    config_file: str | None,
    config_profile: str | None,
    cwd: str | None,
    env: dict[str, str] | None,
) -> PreparedPiUtilityCommand:
    runtime_context = resolve_runtime_context(
        harness="pi",
        cwd=cwd,
        env=env,
        config_profile=config_profile,
        config_file=config_file,
    )
    harness = _require_pi_harness()
    return _prepare_pi_utility_command(
        utility_name="install",
        runtime_context=runtime_context,
        harness=harness,
        extensions=runtime_context.extensions,
        argv=harness.build_install_command(
            source,
            local=local,
            extensions=runtime_context.extensions,
        ),
        harness_env=_pi_install_harness_env(runtime_context),
    )


def build_pi_utility_dry_run_payload(
    prepared: PreparedPiUtilityCommand,
) -> dict[str, object]:
    redacted_overlay, redacted_overlay_keys = _redact_env(prepared.env_overlay)
    redacted_env, redacted_env_keys = _redact_env(prepared.env)
    return {
        "kind": "pi_utility_dry_run",
        "version": 1,
        "summary": {
            "harness": "pi",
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
            "pi",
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


def run_pi_utility_command(prepared: PreparedPiUtilityCommand) -> int:
    completed = subprocess.run(
        prepared.argv,
        cwd=prepared.cwd,
        env=prepared.env,
    )
    return int(completed.returncode)


def _prepare_pi_utility_command(
    *,
    utility_name: str,
    runtime_context: ResolvedRuntimeContext,
    harness: PiHarness,
    extensions: HarnessExtensions,
    argv: list[str],
    harness_env: dict[str, str] | None = None,
) -> PreparedPiUtilityCommand:
    resolved_harness_env = (
        harness_env
        if harness_env is not None
        else harness.config_env(primary_config_root=runtime_context.primary_config_root)
    )
    provider_env = harness.runtime_env(extensions=extensions)
    return PreparedPiUtilityCommand(
        utility_name=utility_name,
        argv=argv,
        command_display=shlex.join(argv),
        cwd=runtime_context.runtime_config.cwd,
        env=_build_child_env(runtime_context, resolved_harness_env, provider_env),
        env_overlay=_build_env_overlay(
            runtime_context,
            resolved_harness_env,
            provider_env,
        ),
        runtime_context=runtime_context,
    )


def _pi_install_harness_env(
    runtime_context: ResolvedRuntimeContext,
) -> dict[str, str]:
    if runtime_context.primary_config_root is None:
        return {}
    harness_root = runtime_context.primary_config_root / "harnesses" / "pi"
    return {"PI_CODING_AGENT_DIR": str(harness_root)}


def _require_pi_harness() -> PiHarness:
    harness = get_harness("pi")
    if not isinstance(harness, PiHarness):
        raise LaunchError("Registered 'pi' harness is not PiHarness.")
    if not harness.is_available():
        raise HarnessNotInstalledError(
            "'pi' is not installed or not available on PATH."
        )
    return harness


def _interactive_extensions(
    runtime_context: ResolvedRuntimeContext,
    *,
    session_mode: SessionMode | None,
    no_session: bool | None,
    session_dir: str | None,
    continue_last: bool | None,
    resume: str | None,
) -> HarnessExtensions:
    extensions = runtime_context.extensions
    pi_config = extensions.pi
    if pi_config is None:
        return extensions
    if any(
        value is not None
        for value in (session_mode, no_session, session_dir, continue_last, resume)
    ):
        return extensions
    if _config_has_pi_session_settings(runtime_context):
        return extensions
    session_mode_source = runtime_context.resolved_value_sources.get("session_mode")
    if session_mode_source is not None and session_mode_source.origin == "default":
        return replace(extensions, pi=replace(pi_config, no_session=False))
    return extensions


def _config_has_pi_session_settings(runtime_context: ResolvedRuntimeContext) -> bool:
    harness_block = runtime_context.merged_config.data.get("harness")
    if not isinstance(harness_block, dict):
        return False
    pi_config = harness_block.get("pi")
    if not isinstance(pi_config, dict):
        return False
    return any(key in pi_config for key in _PI_SESSION_KEYS)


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
