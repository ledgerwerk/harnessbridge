from __future__ import annotations

from harnessbridge.adapters.copilot_support import (
    CopilotRuntimeConfig,
    normalize_permission_preset,
)
from harnessbridge.config.provider_shared import resolve_provider_value
from harnessbridge.config.validation import optional_bool as _optional_bool
from harnessbridge.config.validation import optional_string as _optional_string
from harnessbridge.config.validation import (
    optional_string_list as _optional_string_list,
)
from harnessbridge.config.validation import (
    require_optional_bool as _require_optional_bool,
)
from harnessbridge.config.validation import (
    require_optional_string as _require_optional_string,
)
from harnessbridge.config.validation import (
    require_optional_string_list as _require_optional_string_list,
)
from harnessbridge.errors import LaunchError

_COPILOT_STRING_KEYS = ("title", "title_prefix", "permission_preset", "resume")
_COPILOT_BOOL_KEYS = (
    "auto_title",
    "allow_all_paths",
    "allow_all_urls",
    "continue_last",
)
_COPILOT_STRING_LIST_KEYS = (
    "add_dirs",
    "allow_tools",
    "deny_tools",
    "allow_urls",
    "deny_urls",
)


def validate_copilot_config_section(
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
    for key in _COPILOT_STRING_KEYS:
        _require_optional_string(config, key, source=source)
    for key in _COPILOT_BOOL_KEYS:
        _require_optional_bool(config, key, source=source)
    for key in _COPILOT_STRING_LIST_KEYS:
        _require_optional_string_list(config, key, source=source)
    normalize_permission_preset(_optional_string(config, "permission_preset"))


def build_copilot_runtime_config(
    *,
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
    resume: str | None,
    selected_harness_config: dict[str, object],
    provider_defaults: dict[str, object],
) -> CopilotRuntimeConfig:
    return CopilotRuntimeConfig(
        title=resolve_provider_value(
            explicit_value=title,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="title",
            getter=_optional_string,
            default=None,
        ),
        auto_title=resolve_provider_value(
            explicit_value=None,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="auto_title",
            getter=_optional_bool,
            default=True,
        ),
        title_prefix=resolve_provider_value(
            explicit_value=None,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="title_prefix",
            getter=_optional_string,
            default="rtd",
        ),
        permission_preset=normalize_permission_preset(
            resolve_provider_value(
                explicit_value=permission_preset,
                selected_harness_config=selected_harness_config,
                provider_defaults=provider_defaults,
                key="permission_preset",
                getter=_optional_string,
                default="allow-all-tools",
            )
        ),
        add_dirs=resolve_provider_value(
            explicit_value=add_dirs,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="add_dirs",
            getter=_optional_string_list,
            default=(),
        ),
        allow_all_paths=resolve_provider_value(
            explicit_value=allow_all_paths,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="allow_all_paths",
            getter=_optional_bool,
            default=None,
        ),
        allow_tools=resolve_provider_value(
            explicit_value=allow_tools,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="allow_tools",
            getter=_optional_string_list,
            default=(),
        ),
        deny_tools=resolve_provider_value(
            explicit_value=deny_tools,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="deny_tools",
            getter=_optional_string_list,
            default=(),
        ),
        allow_urls=resolve_provider_value(
            explicit_value=allow_urls,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="allow_urls",
            getter=_optional_string_list,
            default=(),
        ),
        deny_urls=resolve_provider_value(
            explicit_value=deny_urls,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="deny_urls",
            getter=_optional_string_list,
            default=(),
        ),
        allow_all_urls=resolve_provider_value(
            explicit_value=allow_all_urls,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="allow_all_urls",
            getter=_optional_bool,
            default=None,
        ),
        continue_last=resolve_provider_value(
            explicit_value=continue_last,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="continue_last",
            getter=_optional_bool,
            default=None,
        ),
        resume=resolve_provider_value(
            explicit_value=resume,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="resume",
            getter=_optional_string,
            default=None,
        ),
    )


def copilot_config_payload(
    config: CopilotRuntimeConfig | None,
) -> dict[str, object] | None:
    if config is None:
        return None
    return {
        "title": config.title or ("auto" if config.auto_title else None),
        "auto_title": config.auto_title,
        "title_prefix": config.title_prefix,
        "permission_preset": config.permission_preset or "default",
        "add_dirs": list(config.add_dirs),
        "allow_all_paths": config.allow_all_paths,
        "allow_tools": list(config.allow_tools),
        "deny_tools": list(config.deny_tools),
        "allow_urls": list(config.allow_urls),
        "deny_urls": list(config.deny_urls),
        "allow_all_urls": config.allow_all_urls,
        "continue_last": config.continue_last,
        "resume": config.resume,
    }
