from __future__ import annotations

from typing import Any

__all__ = ["SessionInfo", "SessionManager"]


def __getattr__(name: str) -> Any:
    if name in {"SessionInfo", "SessionManager"}:
        from harnessbridge.sessions.manager import SessionInfo, SessionManager

        return {"SessionInfo": SessionInfo, "SessionManager": SessionManager}[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
