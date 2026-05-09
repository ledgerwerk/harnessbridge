from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from harnessbridge.errors import LaunchError
from harnessbridge.models import RuntimeEventPayload
from harnessbridge.adapters.opencode_support import collapse_title_text, truncate_title

_DEFAULT_TITLE_LIMIT = 80
_ALLOWED_PERMISSION_PRESETS = frozenset({"allow-all-tools", "allow-all"})


@dataclass(slots=True, frozen=True)
class CopilotRuntimeConfig:
    title: str | None = None
    auto_title: bool = True
    title_prefix: str | None = "rtd"
    permission_preset: str | None = "allow-all-tools"
    add_dirs: tuple[str, ...] = ()
    allow_all_paths: bool | None = None
    allow_tools: tuple[str, ...] = ()
    deny_tools: tuple[str, ...] = ()
    allow_urls: tuple[str, ...] = ()
    deny_urls: tuple[str, ...] = ()
    allow_all_urls: bool | None = None
    continue_last: bool | None = None
    resume: str | None = None


def normalize_permission_preset(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    if not normalized or normalized == "default":
        return None
    if normalized not in _ALLOWED_PERMISSION_PRESETS:
        allowed = ", ".join(sorted(_ALLOWED_PERMISSION_PRESETS | {"default"}))
        raise LaunchError("Copilot permission_preset must be one of: " f"{allowed}.")
    return normalized


def resolve_session_title(
    *,
    prompt: str,
    prompt_hash: str,
    config: CopilotRuntimeConfig,
    limit: int = _DEFAULT_TITLE_LIMIT,
) -> str | None:
    explicit_title = truncate_title(collapse_title_text(config.title), limit=limit)
    body = explicit_title
    if body is None and (config.auto_title or config.title_prefix is not None):
        body = collapse_title_text(prompt)

    prefix_parts: list[str] = []
    if config.title_prefix:
        prefix_parts.append(config.title_prefix)
    if config.auto_title:
        prefix_parts.append(prompt_hash[:8])
    prefix = ":".join(prefix_parts)

    if prefix and body:
        return truncate_title(f"{prefix}: {body}", limit=limit)
    if prefix:
        return truncate_title(prefix, limit=limit)
    return truncate_title(body, limit=limit)


def build_command_flags(config: CopilotRuntimeConfig | None) -> list[str]:
    resolved = config or CopilotRuntimeConfig()
    flags: list[str] = []
    permission_preset = normalize_permission_preset(resolved.permission_preset)
    if permission_preset == "allow-all-tools":
        flags.append("--allow-all-tools")
    elif permission_preset == "allow-all":
        flags.append("--allow-all")

    for path in resolved.add_dirs:
        flags.extend(["--add-dir", path])
    if resolved.allow_all_paths:
        flags.append("--allow-all-paths")
    for tool in resolved.allow_tools:
        flags.append(f"--allow-tool={tool}")
    for tool in resolved.deny_tools:
        flags.append(f"--deny-tool={tool}")
    for url in resolved.allow_urls:
        flags.append(f"--allow-url={url}")
    for url in resolved.deny_urls:
        flags.append(f"--deny-url={url}")
    if resolved.allow_all_urls:
        flags.append("--allow-all-urls")

    resume = collapse_title_text(resolved.resume)
    if resolved.continue_last and resume not in {None, "continue"}:
        raise LaunchError(
            "Copilot options --copilot-continue and --copilot-resume=<id> conflict."
        )
    if resume == "continue" or resolved.continue_last:
        flags.append("--continue")
    elif resume == "picker":
        flags.append("--resume")
    elif resume is not None:
        flags.append(f"--resume={resume}")
    return flags


def provider_metadata(config: CopilotRuntimeConfig | None) -> dict[str, Any]:
    resolved = config or CopilotRuntimeConfig()
    permission_preset = normalize_permission_preset(resolved.permission_preset)
    return {
        "provider": "copilot",
        "auto_title": resolved.auto_title,
        "title_prefix": resolved.title_prefix,
        "permission_preset": permission_preset or "default",
        "add_dir_count": len(resolved.add_dirs),
        "allow_all_paths": resolved.allow_all_paths,
        "allow_tool_count": len(resolved.allow_tools),
        "deny_tool_count": len(resolved.deny_tools),
        "allow_url_count": len(resolved.allow_urls),
        "deny_url_count": len(resolved.deny_urls),
        "allow_all_urls": resolved.allow_all_urls,
        "continue_last": resolved.continue_last,
        "resume": collapse_title_text(resolved.resume),
    }


def session_update_from_event(event: RuntimeEventPayload) -> dict[str, str]:
    update: dict[str, str] = {}
    session_id = _find_nested_string(
        event,
        keys=("session_id", "sessionId", "id"),
    )
    if session_id is not None:
        update["session_id"] = session_id
    session_title = collapse_title_text(
        _find_nested_string(event, keys=("session_title", "sessionTitle", "title"))
    )
    if session_title is not None:
        truncated_title = truncate_title(session_title)
        if truncated_title is not None:
            update["session_title"] = truncated_title
    return update


def _find_nested_string(
    value: object,
    *,
    keys: tuple[str, ...],
) -> str | None:
    if isinstance(value, list):
        for item in value:
            found = _find_nested_string(item, keys=keys)
            if found is not None:
                return found
        return None
    if isinstance(value, dict):
        for key in keys:
            candidate = value.get(key)
            if isinstance(candidate, str):
                return candidate
        for nested in value.values():
            found = _find_nested_string(nested, keys=keys)
            if found is not None:
                return found
    return None
