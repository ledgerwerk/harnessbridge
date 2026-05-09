from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from harnessbridge.adapters.copilot_sessions import (
    default_copilot_home,
)
from harnessbridge.errors import LaunchError, UnsupportedCapabilityError
from harnessbridge.models import SessionMode


@dataclass(slots=True, frozen=True)
class SessionInfo:
    session_id: str
    title: str
    harness: str
    path: str | None = None
    created: int | None = None
    updated: int | None = None


@dataclass(slots=True)
class SessionManager:
    harness: str
    session_mode: SessionMode = "transient"

    def create(self, *, title: str | None = None) -> SessionInfo:
        del title
        raise UnsupportedCapabilityError(
            "Session creation is not supported directly. Start a run to create a session."
        )

    def list(self) -> list[SessionInfo]:
        if self.harness == "opencode":
            from harnessbridge.adapters.opencode_sessions import list_sessions

            sessions = list_sessions()
            return [
                SessionInfo(
                    session_id=session.session_id,
                    title=session.title,
                    harness="opencode",
                    path=session.directory,
                    created=session.created,
                    updated=session.updated,
                )
                for session in sessions
            ]

        if self.harness == "copilot":
            from harnessbridge.adapters.copilot_sessions import list_sessions

            copilot_home = _copilot_home()
            if copilot_home is None:
                return []
            sessions = list_sessions(copilot_home=copilot_home)
            return [
                SessionInfo(
                    session_id=session.session_id,
                    title=session.title,
                    harness="copilot",
                    path=session.path,
                    created=session.created,
                    updated=session.modified,
                )
                for session in sessions
            ]

        raise UnsupportedCapabilityError(
            f"Harness {self.harness!r} does not support session operations."
        )

    def get(self, session_id: str) -> SessionInfo:
        for session in self.list():
            if session.session_id == session_id:
                return session
        raise LaunchError(f"Unknown session id {session_id!r} for harness {self.harness!r}.")

    def delete(self, session_id: str) -> None:
        if self.harness == "opencode":
            from harnessbridge.adapters.opencode_sessions import delete_session

            delete_session(session_id)
            return

        if self.harness == "copilot":
            from harnessbridge.adapters.copilot_sessions import delete_session

            copilot_home = _copilot_home()
            if copilot_home is None:
                raise LaunchError("Copilot home is not configured.")
            delete_session(copilot_home=copilot_home, session_id=session_id)
            return

        raise UnsupportedCapabilityError(
            f"Harness {self.harness!r} does not support session deletion."
        )

    def clear_transient(self) -> list[str]:
        if self.session_mode != "transient":
            return []
        return []


def _copilot_home() -> Path | None:
    from harnessbridge.config import DEFAULT_CONFIG_ROOT

    return default_copilot_home(DEFAULT_CONFIG_ROOT)
