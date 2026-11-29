from __future__ import annotations

from dataclasses import dataclass

from harnessbridge.errors import LaunchError, UnsupportedCapabilityError
from harnessbridge.models import SessionMode
from harnessbridge.plugins.registry import get_plugin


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
    session_mode: SessionMode = "harnessbridge"

    def create(self, *, title: str | None = None) -> SessionInfo:
        del title
        raise UnsupportedCapabilityError(
            "Session creation is not supported directly. Start a run to "
            "create a session."
        )

    def list_sessions(self) -> list[SessionInfo]:
        plugin = get_plugin(self.harness)
        if plugin.sessions_factory is None:
            raise UnsupportedCapabilityError(
                f"Harness {self.harness!r} does not support session operations."
            )
        sessions = plugin.sessions_factory().list_sessions()
        return [
            SessionInfo(
                session_id=session.session_id,
                title=session.title,
                harness=self.harness,
                path=getattr(session, "path", None)
                or getattr(session, "directory", None),
                created=getattr(session, "created", None),
                updated=getattr(session, "updated", None)
                or getattr(session, "modified", None),
            )
            for session in sessions
        ]

    def get(self, session_id: str) -> SessionInfo:
        for session in self.list_sessions():
            if session.session_id == session_id:
                return session
        raise LaunchError(
            f"Unknown session id {session_id!r} for harness {self.harness!r}."
        )

    def delete(self, session_id: str) -> None:
        plugin = get_plugin(self.harness)
        if plugin.sessions_factory is None:
            raise UnsupportedCapabilityError(
                f"Harness {self.harness!r} does not support session deletion."
            )
        plugin.sessions_factory().delete_session(session_id)

    def clear_harnessbridge_owned(self) -> list[str]:
        if self.session_mode == "harnessbridge":
            return []
        return []
