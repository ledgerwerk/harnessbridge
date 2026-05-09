from __future__ import annotations

from collections.abc import Callable
from typing import Any

from harnessbridge.errors import LaunchError

_PROVIDER_LABELS = {
    "codex": "Codex",
    "copilot": "Copilot",
    "opencode": "OpenCode",
    "pi": "PI",
}


def provider_config(config: dict[str, Any], provider: str) -> dict[str, Any]:
    selected = config.get(provider)
    if not isinstance(selected, dict):
        return {}
    return selected


def resolve_provider_value(
    *,
    explicit_value: Any,
    selected_harness_config: dict[str, Any],
    provider_defaults: dict[str, Any],
    key: str,
    getter: Callable[[dict[str, Any], str], Any],
    default: Any,
) -> Any:
    if explicit_value is not None:
        return explicit_value
    harness_value = getter(selected_harness_config, key)
    if harness_value is not None:
        return harness_value
    provider_value = getter(provider_defaults, key)
    if provider_value is not None:
        return provider_value
    return default


def require_provider_harness(
    *,
    provider: str,
    selected_harness: str | None,
    explicit_values: tuple[object, ...],
) -> None:
    if selected_harness == provider:
        return
    if any(provider_option_is_explicit(value) for value in explicit_values):
        provider_label = _PROVIDER_LABELS.get(provider, provider.upper())
        raise LaunchError(
            f"{provider_label}-specific options require --harness {provider}."
        )


def provider_option_is_explicit(value: object) -> bool:
    if value is None:
        return False
    if isinstance(value, tuple | list | dict | set) and not value:
        return False
    if isinstance(value, str) and not value:
        return False
    return True
