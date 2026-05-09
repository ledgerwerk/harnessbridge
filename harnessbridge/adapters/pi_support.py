from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from harnessbridge.errors import LaunchError
from harnessbridge.model_refs import parse_model_ref

_VALID_THINKING_LEVELS = frozenset({"off", "minimal", "low", "medium", "high", "xhigh"})


@dataclass(slots=True, frozen=True)
class PiRuntimeConfig:
    provider: str | None = None
    resolved_model: str | None = None
    model_name: str | None = None
    model_thinking: str | None = None
    variant: str | None = None
    thinking: str | None = None
    tools: tuple[str, ...] = ()
    no_tools: bool | None = None
    no_session: bool = True
    session_dir: str | None = None
    continue_last: bool | None = None
    resume: str | None = None
    offline: bool | None = None


def normalize_thinking_level(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip().lower()
    if not normalized:
        return None
    if normalized not in _VALID_THINKING_LEVELS:
        allowed = ", ".join(sorted(_VALID_THINKING_LEVELS))
        raise LaunchError(f"PI thinking level must be one of: {allowed}.")
    return normalized


def normalize_resume_target(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def effective_thinking_level(config: PiRuntimeConfig | None) -> str | None:
    if config is None:
        return None
    return config.thinking or config.variant


def build_command_flags(
    config: PiRuntimeConfig | None,
    *,
    model: str | None = None,
) -> list[str]:
    resolved = config or PiRuntimeConfig()
    flags: list[str] = []
    if resolved.continue_last and resolved.resume is not None:
        raise LaunchError("PI options --pi-continue and --pi-resume conflict.")
    if resolved.no_tools and resolved.tools:
        raise LaunchError("PI options --pi-no-tools and --pi-tool conflict.")
    parsed_model = parse_model_ref(model) if model is not None else None
    if resolved.provider is not None and (
        parsed_model is None or parsed_model.provider is None
    ):
        flags.extend(["--provider", resolved.provider])
    thinking_level = effective_thinking_level(resolved)
    if thinking_level is not None:
        flags.extend(["--thinking", thinking_level])
    if resolved.continue_last:
        flags.append("--continue")
    if resolved.resume is not None:
        flags.extend(["--resume", resolved.resume])
    if resolved.session_dir is not None:
        flags.extend(["--session-dir", resolved.session_dir])
    if resolved.no_tools:
        flags.append("--no-tools")
    elif resolved.tools:
        flags.extend(["--tools", ",".join(resolved.tools)])
    if resolved.no_session:
        flags.append("--no-session")
    if resolved.offline:
        flags.append("--offline")
    return flags


def provider_metadata(config: PiRuntimeConfig | None) -> dict[str, Any] | None:
    if config is None:
        return None
    return {
        "provider": "pi",
        "selected_provider": config.provider,
        "resolved_provider": config.provider,
        "resolved_model": config.resolved_model,
        "model_name": config.model_name,
        "model_thinking": config.model_thinking,
        "variant": config.variant,
        "thinking": config.thinking,
        "effective_thinking": effective_thinking_level(config),
        "tool_count": len(config.tools),
        "no_tools": config.no_tools,
        "no_session": config.no_session,
        "session_dir": config.session_dir,
        "continue_last": config.continue_last,
        "resume": config.resume,
        "offline": config.offline,
    }
