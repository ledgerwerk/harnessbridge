from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from harnessbridge.config.validation import optional_string_table


@dataclass(slots=True, frozen=True)
class ResolvedValueSource:
    origin: str
    path: Path | None = None
    section: str | None = None

    @property
    def config_path(self) -> Path | None:
        if self.origin != "config":
            return None
        return self.path


def harness_config(config: dict[str, Any], harness: str) -> dict[str, Any]:
    harnesses = config.get("harnesses")
    if not isinstance(harnesses, dict):
        return {}
    selected_harness = harnesses.get(harness)
    if not isinstance(selected_harness, dict):
        return {}
    return selected_harness


def resolve_env(
    *,
    config: dict[str, Any],
    harness_config: dict[str, Any],
    explicit_env: dict[str, str] | None,
) -> dict[str, str] | None:
    resolved_env = {
        **(optional_string_table(config, "env") or {}),
        **(optional_string_table(harness_config, "env") or {}),
    }
    if explicit_env is not None:
        resolved_env.update(explicit_env)
    return resolved_env or None


def resolve_with_precedence(
    explicit_value: Any,
    selected_harness_config: dict[str, Any],
    config: dict[str, Any],
    key: str,
    getter: Callable[[dict[str, Any], str], Any],
) -> Any:
    if explicit_value is not None:
        return explicit_value
    harness_value = getter(selected_harness_config, key)
    if harness_value is not None:
        return harness_value
    return getter(config, key)


def resolve_with_source(
    *,
    explicit_value: Any,
    selected_harness_config: dict[str, Any],
    config: dict[str, Any],
    harness_name: str | None,
    key: str,
    getter: Callable[[dict[str, Any], str], Any],
    source_map: dict[tuple[str, ...], Path],
) -> tuple[Any, ResolvedValueSource]:
    if explicit_value is not None:
        return explicit_value, ResolvedValueSource(origin="cli")
    harness_value = getter(selected_harness_config, key)
    if harness_value is not None:
        source = (
            source_map.get(("harnesses", harness_name, key))
            if harness_name is not None
            else None
        )
        return harness_value, ResolvedValueSource(
            origin="config",
            path=source,
            section=(f"harnesses.{harness_name}" if harness_name is not None else None),
        )
    config_value = getter(config, key)
    if config_value is not None:
        return config_value, ResolvedValueSource(
            origin="config",
            path=source_map.get((key,)),
            section="top-level",
        )
    return config_value, ResolvedValueSource(origin="default")
