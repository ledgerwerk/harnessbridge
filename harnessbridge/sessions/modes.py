from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from harnessbridge.config.resolution import ResolvedValueSource
from harnessbridge.config.validation import (
    optional_session_mode as _optional_session_mode,
)
from harnessbridge.errors import LaunchError
from harnessbridge.models import SessionMode


@dataclass(slots=True, frozen=True)
class ResolvedSessionMode:
    value: SessionMode
    source: ResolvedValueSource


def session_mode_to_codex_ephemeral(mode: SessionMode) -> bool:
    return mode == "harnessbridge"


def session_mode_to_pi_no_session(mode: SessionMode) -> bool:
    return mode == "harnessbridge"


def resolve_session_mode(
    *,
    selected_harness: str | None,
    selected_harness_config: dict[str, Any],
    source_map: dict[tuple[str, ...], Path],
    explicit_session_mode: SessionMode | None,
) -> ResolvedSessionMode:
    explicit_value, explicit_source = _shared_explicit(explicit_session_mode)
    resolved = _resolve_layer(
        harness=selected_harness,
        context="explicit arguments",
        shared_value=explicit_value,
        shared_source=explicit_source,
        legacy_value=None,
        legacy_source=None,
        legacy_label=None,
        legacy_raw=None,
    )
    if resolved is not None:
        return resolved

    harness_value = _optional_session_mode(selected_harness_config, "session_mode")
    harness_source = None
    if harness_value is not None and selected_harness is not None:
        harness_source = _config_source(
            source_map.get(("harness", selected_harness, "session_mode")),
            section=f"harness.{selected_harness}",
        )
    resolved = _resolve_layer(
        harness=selected_harness,
        context=(
            f"[harness.{selected_harness}]"
            if selected_harness is not None
            else "harness config"
        ),
        shared_value=harness_value,
        shared_source=harness_source,
        legacy_value=None,
        legacy_source=None,
        legacy_label=None,
        legacy_raw=None,
    )
    if resolved is not None:
        return resolved

    return ResolvedSessionMode(
        value="harnessbridge",
        source=ResolvedValueSource(origin="default"),
    )


def _shared_explicit(
    explicit_session_mode: SessionMode | None,
) -> tuple[SessionMode | None, ResolvedValueSource | None]:
    if explicit_session_mode is None:
        return None, None
    return explicit_session_mode, ResolvedValueSource(origin="cli")


def _resolve_layer(
    *,
    harness: str | None,
    context: str,
    shared_value: SessionMode | None,
    shared_source: ResolvedValueSource | None,
    legacy_value: SessionMode | None,
    legacy_source: ResolvedValueSource | None,
    legacy_label: str | None,
    legacy_raw: bool | None,
) -> ResolvedSessionMode | None:
    if (
        shared_value is not None
        and legacy_value is not None
        and shared_value != legacy_value
    ):
        target = harness or "selected harness"
        raise LaunchError(
            f"Conflicting session settings for {target} in {context}: "
            f"session_mode={shared_value!r} vs {legacy_label}={legacy_raw!r}."
        )
    if shared_value is not None and shared_source is not None:
        return ResolvedSessionMode(value=shared_value, source=shared_source)
    if legacy_value is not None and legacy_source is not None:
        return ResolvedSessionMode(value=legacy_value, source=legacy_source)
    return None


def _config_source(path: Path | None, *, section: str | None) -> ResolvedValueSource:
    return ResolvedValueSource(origin="config", path=path, section=section)
