from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from harnessbridge.models import RuntimeEventPayload

_DEFAULT_TITLE_LIMIT = 80
_SESSION_ID_PREFIX = "ses_"


@dataclass(slots=True, frozen=True)
class OpenCodeRuntimeConfig:
    title: str | None = None
    auto_title: bool = True
    title_prefix: str | None = "rtd"
    disable_prune: bool | None = None
    disable_autocompact: bool | None = True
    disable_claude_code_skills: bool | None = None
    disable_default_plugins: bool | None = None
    permission_json: str | None = None


@dataclass(slots=True, frozen=True)
class OpenCodeSession:
    session_id: str
    title: str
    raw_line: str
    created: int | None = None
    updated: int | None = None
    directory: str | None = None


def collapse_title_text(text: str | None) -> str | None:
    if text is None:
        return None
    collapsed = " ".join(text.split())
    return collapsed or None


def truncate_title(
    text: str | None, *, limit: int = _DEFAULT_TITLE_LIMIT
) -> str | None:
    if text is None:
        return None
    stripped = text.strip()
    if not stripped:
        return None
    if len(stripped) <= limit:
        return stripped
    return stripped[: limit - 3].rstrip() + "..."


def resolve_session_title(
    *,
    prompt: str,
    prompt_hash: str,
    config: OpenCodeRuntimeConfig,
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


def runtime_env(config: OpenCodeRuntimeConfig | None) -> dict[str, str]:
    if config is None:
        return {}

    env: dict[str, str] = {}
    for key, value in (
        ("OPENCODE_DISABLE_PRUNE", config.disable_prune),
        ("OPENCODE_DISABLE_AUTOCOMPACT", config.disable_autocompact),
        (
            "OPENCODE_DISABLE_CLAUDE_CODE_SKILLS",
            config.disable_claude_code_skills,
        ),
        ("OPENCODE_DISABLE_DEFAULT_PLUGINS", config.disable_default_plugins),
    ):
        if value is not None:
            env[key] = "true" if value else "false"
    if config.permission_json is not None:
        env["OPENCODE_PERMISSION"] = config.permission_json
    return env


def provider_metadata(config: OpenCodeRuntimeConfig | None) -> dict[str, Any] | None:
    if config is None:
        return None
    return {
        "provider": "opencode",
        "auto_title": config.auto_title,
        "title_prefix": config.title_prefix,
        "disable_prune": config.disable_prune,
        "disable_autocompact": config.disable_autocompact,
        "disable_claude_code_skills": config.disable_claude_code_skills,
        "disable_default_plugins": config.disable_default_plugins,
        "permission_json_set": config.permission_json is not None,
    }


def session_update_from_event(
    event: RuntimeEventPayload,
) -> dict[str, str]:
    event_name = event.get("type") or event.get("event") or event.get("hookEventName")
    if not isinstance(event_name, str) or not event_name.startswith("session."):
        return {}

    update: dict[str, str] = {}
    session_id = _find_session_id(event)
    if session_id is not None:
        update["session_id"] = session_id
    session_title = truncate_title(_find_session_title(event))
    if session_title is not None:
        update["session_title"] = session_title
    return update


def _find_session_id(value: object) -> str | None:
    return _find_nested_string(
        value,
        keys=("session_id", "sessionId", "id"),
        predicate=lambda candidate: candidate.startswith(_SESSION_ID_PREFIX),
    )


def _find_session_title(value: object) -> str | None:
    return collapse_title_text(
        _find_nested_string(
            value,
            keys=("session_title", "sessionTitle", "title"),
        )
    )


def _find_nested_string(
    value: object,
    *,
    keys: tuple[str, ...],
    predicate: Callable[[str], bool] | None = None,
) -> str | None:
    if isinstance(value, list):
        for item in value:
            found = _find_nested_string(item, keys=keys, predicate=predicate)
            if found is not None:
                return found
        return None
    if isinstance(value, dict):
        for key in keys:
            candidate = value.get(key)
            if isinstance(candidate, str) and (
                predicate is None or predicate(candidate)
            ):
                return candidate
        for nested in value.values():
            found = _find_nested_string(nested, keys=keys, predicate=predicate)
            if found is not None:
                return found
    return None
