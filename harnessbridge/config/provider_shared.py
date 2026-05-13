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
_PROVIDER_HARNESS_ALIASES = {
    "codex": ("code",),
}


def resolve_provider_value(
    *,
    explicit_value: Any,
    selected_harness_config: dict[str, Any],
    key: str,
    getter: Callable[[dict[str, Any], str], Any],
    default: Any,
) -> Any:
    if explicit_value is not None:
        return explicit_value
    harness_value = getter(selected_harness_config, key)
    if harness_value is not None:
        return harness_value
    return default


def require_provider_harness(
    *,
    provider: str,
    selected_harness: str | None,
    explicit_values: tuple[object, ...],
) -> None:
    allowed_harnesses = (provider, *_PROVIDER_HARNESS_ALIASES.get(provider, ()))
    if selected_harness in allowed_harnesses:
        return
    if any(provider_option_is_explicit(value) for value in explicit_values):
        provider_label = _PROVIDER_LABELS.get(provider, provider.upper())
        if len(allowed_harnesses) == 1:
            target = f"--harness {provider}"
        else:
            target = " or ".join(f"--harness {name}" for name in allowed_harnesses)
        raise LaunchError(f"{provider_label}-specific options require {target}.")


def provider_option_is_explicit(value: object) -> bool:
    if value is None:
        return False
    if isinstance(value, tuple | list | dict | set) and not value:
        return False
    if isinstance(value, str) and not value:
        return False
    return True
