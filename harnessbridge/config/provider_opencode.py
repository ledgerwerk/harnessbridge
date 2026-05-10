from __future__ import annotations

from harnessbridge.adapters.opencode_support import OpenCodeRuntimeConfig
from harnessbridge.config.provider_shared import resolve_provider_value
from harnessbridge.config.validation import optional_bool as _optional_bool
from harnessbridge.config.validation import optional_string as _optional_string
from harnessbridge.config.validation import (
    require_optional_bool as _require_optional_bool,
)
from harnessbridge.config.validation import (
    require_optional_string as _require_optional_string,
)
from harnessbridge.errors import LaunchError

_OPENCODE_STRING_KEYS = ("title", "title_prefix", "permission_json")
_OPENCODE_BOOL_KEYS = (
    "auto_title",
    "disable_prune",
    "disable_autocompact",
    "disable_claude_code_skills",
    "disable_default_plugins",
)


def validate_opencode_config_section(
    config: object,
    *,
    source: str,
    required: bool,
) -> None:
    del required
    if config is None:
        return
    if not isinstance(config, dict):
        raise LaunchError(f"Config section must be a table in {source}")
    if not config:
        return
    for key in _OPENCODE_STRING_KEYS:
        _require_optional_string(config, key, source=source)
    for key in _OPENCODE_BOOL_KEYS:
        _require_optional_bool(config, key, source=source)


def build_opencode_runtime_config(
    *,
    title: str | None,
    auto_title: bool | None,
    title_prefix: str | None,
    disable_prune: bool | None,
    disable_autocompact: bool | None,
    disable_claude_code_skills: bool | None,
    disable_default_plugins: bool | None,
    permission_json: str | None,
    selected_harness_config: dict[str, object],
    provider_defaults: dict[str, object],
) -> OpenCodeRuntimeConfig:
    return OpenCodeRuntimeConfig(
        title=resolve_provider_value(
            explicit_value=title,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="title",
            getter=_optional_string,
            default=None,
        ),
        auto_title=resolve_provider_value(
            explicit_value=auto_title,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="auto_title",
            getter=_optional_bool,
            default=True,
        ),
        title_prefix=resolve_provider_value(
            explicit_value=title_prefix,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="title_prefix",
            getter=_optional_string,
            default="rtd",
        ),
        disable_prune=resolve_provider_value(
            explicit_value=disable_prune,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="disable_prune",
            getter=_optional_bool,
            default=None,
        ),
        disable_autocompact=resolve_provider_value(
            explicit_value=disable_autocompact,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="disable_autocompact",
            getter=_optional_bool,
            default=True,
        ),
        disable_claude_code_skills=resolve_provider_value(
            explicit_value=disable_claude_code_skills,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="disable_claude_code_skills",
            getter=_optional_bool,
            default=None,
        ),
        disable_default_plugins=resolve_provider_value(
            explicit_value=disable_default_plugins,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="disable_default_plugins",
            getter=_optional_bool,
            default=None,
        ),
        permission_json=resolve_provider_value(
            explicit_value=permission_json,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="permission_json",
            getter=_optional_string,
            default=None,
        ),
    )


def opencode_config_payload(
    config: OpenCodeRuntimeConfig | None,
) -> dict[str, object] | None:
    if config is None:
        return None
    return {
        "title": config.title or ("auto" if config.auto_title else None),
        "auto_title": config.auto_title,
        "title_prefix": config.title_prefix,
        "disable_prune": config.disable_prune,
        "disable_autocompact": config.disable_autocompact,
        "disable_claude_code_skills": config.disable_claude_code_skills,
        "disable_default_plugins": config.disable_default_plugins,
        "permission_json": "<set>" if config.permission_json is not None else None,
    }
