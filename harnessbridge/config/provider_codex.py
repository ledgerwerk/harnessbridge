from __future__ import annotations

from harnessbridge.adapters.codex_support import CodexRuntimeConfig
from harnessbridge.config.provider_shared import resolve_provider_value
from harnessbridge.config.validation import optional_bool as _optional_bool
from harnessbridge.config.validation import (
    require_optional_bool as _require_optional_bool,
)
from harnessbridge.errors import LaunchError

_CODEX_BOOL_KEYS = ("ephemeral",)


def validate_codex_config_section(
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
    for key in _CODEX_BOOL_KEYS:
        _require_optional_bool(config, key, source=source)


def build_codex_runtime_config(
    *,
    ephemeral: bool | None,
    selected_harness_config: dict[str, object],
    provider_defaults: dict[str, object],
) -> CodexRuntimeConfig:
    return CodexRuntimeConfig(
        ephemeral=resolve_provider_value(
            explicit_value=ephemeral,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="ephemeral",
            getter=_optional_bool,
            default=None,
        )
    )


def codex_config_payload(
    config: CodexRuntimeConfig | None,
) -> dict[str, object] | None:
    if config is None:
        return None
    if config.ephemeral is None:
        return None
    return {"ephemeral": config.ephemeral}
