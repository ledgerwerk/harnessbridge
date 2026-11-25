"""Compatibility facade for the installed OpenCode session plugin."""

from __future__ import annotations

from harnessbridge.errors import LaunchError
from harnessbridge.plugins.registry import get_plugin


def _backend():
    factory = get_plugin("opencode").sessions_factory
    if factory is None:
        raise LaunchError("The OpenCode provider does not expose session support.")
    return factory()


def list_sessions(*, max_count: int | None = None):
    return _backend().list_sessions(max_count=max_count)


def delete_session(session_id: str) -> None:
    _backend().delete_session(session_id)


def session_matches_prefix(session, *, prefix: str, strict: bool) -> bool:
    return _backend().session_matches_prefix(session, prefix=prefix, strict=strict)


def parse_session_list_output(text: str):
    return _backend().parse_session_list_output(text)
