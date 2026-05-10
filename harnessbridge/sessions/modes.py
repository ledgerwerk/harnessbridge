from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from harnessbridge.config.resolution import ResolvedValueSource
from harnessbridge.config.validation import optional_bool as _optional_bool
from harnessbridge.config.validation import (
    optional_session_mode as _optional_session_mode,
)
from harnessbridge.errors import LaunchError
from harnessbridge.models import SessionMode


@dataclass(slots=True, frozen=True)
class ResolvedSessionMode:
    value: SessionMode
    source: ResolvedValueSource


def session_mode_from_codex_ephemeral(ephemeral: bool | None) -> SessionMode | None:
    if ephemeral is None:
        return None
    return "transient" if ephemeral else "persistent"


def session_mode_from_pi_no_session(no_session: bool | None) -> SessionMode | None:
    if no_session is None:
        return None
    return "transient" if no_session else "persistent"


def session_mode_to_codex_ephemeral(mode: SessionMode) -> bool:
    return mode == "transient"


def session_mode_to_pi_no_session(mode: SessionMode) -> bool:
    return mode == "transient"


def resolve_session_mode(
    *,
    selected_harness: str | None,
    config: dict[str, Any],
    selected_harness_config: dict[str, Any],
    source_map: dict[tuple[str, ...], Path],
    explicit_session_mode: SessionMode | None,
    provider_defaults: dict[str, Any] | None = None,
    codex_ephemeral: bool | None = None,
    pi_no_session: bool | None = None,
) -> ResolvedSessionMode:
    explicit_value, explicit_source = _shared_explicit(explicit_session_mode)
    (
        explicit_legacy_value,
        explicit_legacy_source,
        explicit_legacy_label,
        explicit_legacy_raw,
    ) = _legacy_explicit(
        selected_harness=selected_harness,
        codex_ephemeral=codex_ephemeral,
        pi_no_session=pi_no_session,
    )
    resolved = _resolve_layer(
        harness=selected_harness,
        context="explicit arguments",
        shared_value=explicit_value,
        shared_source=explicit_source,
        legacy_value=explicit_legacy_value,
        legacy_source=explicit_legacy_source,
        legacy_label=explicit_legacy_label,
        legacy_raw=explicit_legacy_raw,
    )
    if resolved is not None:
        return resolved

    harness_value = _optional_session_mode(selected_harness_config, "session_mode")
    harness_source = None
    if harness_value is not None and selected_harness is not None:
        harness_source = _config_source(
            source_map.get(("harnesses", selected_harness, "session_mode")),
            section=f"harnesses.{selected_harness}",
        )
    (
        harness_legacy_value,
        harness_legacy_source,
        harness_legacy_label,
        harness_legacy_raw,
    ) = _legacy_harness_config(
        selected_harness=selected_harness,
        selected_harness_config=selected_harness_config,
        source_map=source_map,
    )
    resolved = _resolve_layer(
        harness=selected_harness,
        context=(
            f"[harnesses.{selected_harness}]"
            if selected_harness is not None
            else "harness config"
        ),
        shared_value=harness_value,
        shared_source=harness_source,
        legacy_value=harness_legacy_value,
        legacy_source=harness_legacy_source,
        legacy_label=harness_legacy_label,
        legacy_raw=harness_legacy_raw,
    )
    if resolved is not None:
        return resolved

    top_value = _optional_session_mode(config, "session_mode")
    top_source = (
        _config_source(source_map.get(("session_mode",)), section="top-level")
        if top_value is not None
        else None
    )
    (
        provider_legacy_value,
        provider_legacy_source,
        provider_legacy_label,
        provider_legacy_raw,
    ) = _legacy_provider_config(
        selected_harness=selected_harness,
        provider_defaults=provider_defaults or {},
        source_map=source_map,
    )
    resolved = _resolve_layer(
        harness=selected_harness,
        context="top-level config",
        shared_value=top_value,
        shared_source=top_source,
        legacy_value=provider_legacy_value,
        legacy_source=provider_legacy_source,
        legacy_label=provider_legacy_label,
        legacy_raw=provider_legacy_raw,
    )
    if resolved is not None:
        return resolved

    return ResolvedSessionMode(
        value="transient",
        source=ResolvedValueSource(origin="default"),
    )


def _shared_explicit(
    explicit_session_mode: SessionMode | None,
) -> tuple[SessionMode | None, ResolvedValueSource | None]:
    if explicit_session_mode is None:
        return None, None
    return explicit_session_mode, ResolvedValueSource(origin="cli")


def _legacy_explicit(
    *,
    selected_harness: str | None,
    codex_ephemeral: bool | None,
    pi_no_session: bool | None,
) -> tuple[SessionMode | None, ResolvedValueSource | None, str | None, bool | None]:
    if selected_harness == "codex" and codex_ephemeral is not None:
        return (
            session_mode_from_codex_ephemeral(codex_ephemeral),
            ResolvedValueSource(origin="cli"),
            "codex_ephemeral",
            codex_ephemeral,
        )
    if selected_harness == "pi" and pi_no_session is not None:
        return (
            session_mode_from_pi_no_session(pi_no_session),
            ResolvedValueSource(origin="cli"),
            "pi_no_session",
            pi_no_session,
        )
    return None, None, None, None


def _legacy_harness_config(
    *,
    selected_harness: str | None,
    selected_harness_config: dict[str, Any],
    source_map: dict[tuple[str, ...], Path],
) -> tuple[SessionMode | None, ResolvedValueSource | None, str | None, bool | None]:
    if selected_harness == "codex":
        ephemeral = _optional_bool(selected_harness_config, "ephemeral")
        if ephemeral is not None:
            return (
                session_mode_from_codex_ephemeral(ephemeral),
                _config_source(
                    source_map.get(("harnesses", "codex", "ephemeral")),
                    section="harnesses.codex",
                ),
                "ephemeral",
                ephemeral,
            )
    if selected_harness == "pi":
        no_session = _optional_bool(selected_harness_config, "no_session")
        if no_session is not None:
            return (
                session_mode_from_pi_no_session(no_session),
                _config_source(
                    source_map.get(("harnesses", "pi", "no_session")),
                    section="harnesses.pi",
                ),
                "no_session",
                no_session,
            )
    return None, None, None, None


def _legacy_provider_config(
    *,
    selected_harness: str | None,
    provider_defaults: dict[str, Any],
    source_map: dict[tuple[str, ...], Path],
) -> tuple[SessionMode | None, ResolvedValueSource | None, str | None, bool | None]:
    if selected_harness == "codex":
        ephemeral = _optional_bool(provider_defaults, "ephemeral")
        if ephemeral is not None:
            return (
                session_mode_from_codex_ephemeral(ephemeral),
                _config_source(source_map.get(("codex", "ephemeral")), section="codex"),
                "ephemeral",
                ephemeral,
            )
    if selected_harness == "pi":
        no_session = _optional_bool(provider_defaults, "no_session")
        if no_session is not None:
            return (
                session_mode_from_pi_no_session(no_session),
                _config_source(source_map.get(("pi", "no_session")), section="pi"),
                "no_session",
                no_session,
            )
    return None, None, None, None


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
