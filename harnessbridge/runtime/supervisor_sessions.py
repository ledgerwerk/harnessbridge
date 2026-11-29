from __future__ import annotations

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any, cast

from harnessbridge.models import SessionCleanup, SessionMode
from harnessbridge.plugins.registry import get_plugin


def persist_provider_session_metadata(
    *,
    selected_harness: str,
    resolved_session_id: str | None,
    resolved_session_title: str | None,
    **context: Any,
) -> tuple[str | None, str | None]:
    lifecycle = get_plugin(selected_harness).lifecycle
    persist = cast(
        Callable[..., tuple[str | None, str | None]] | None,
        getattr(lifecycle, "persist_session_metadata", None),
    )
    if persist is None:
        return resolved_session_id, resolved_session_title
    return persist(
        resolved_session_id=resolved_session_id,
        resolved_session_title=resolved_session_title,
        **context,
    )


def cleanup_native_session_for_harnessbridge_mode(
    *,
    selected_harness: str,
    session_mode: SessionMode,
    prepared: Any,
    resolved_session_id: str | None,
) -> SessionCleanup:
    cleanup = SessionCleanup(
        requested=session_mode == "harnessbridge",
        mode=session_mode,
        performed=False,
        deleted=False,
    )
    if session_mode != "harnessbridge":
        return cleanup
    lifecycle = get_plugin(selected_harness).lifecycle
    if lifecycle is None:
        return cleanup
    lifecycle_cleanup = lifecycle.cleanup_after_run(
        prepared=prepared,
        result=SimpleNamespace(
            session_id=resolved_session_id,
            session_mode=session_mode,
        ),
    )
    return (
        lifecycle_cleanup if isinstance(lifecycle_cleanup, SessionCleanup) else cleanup
    )
