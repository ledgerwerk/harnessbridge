from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from harnessbridge.adapters.copilot_sessions import (
    default_copilot_home,
)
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
            "Session creation is not supported directly."
            " Start a run to create a session."
        )

    def list_sessions(self) -> list[SessionInfo]:
        plugin = get_plugin(self.harness)
        if plugin.sessions_factory is not None:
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
        if self.harness == "copilot":
            from harnessbridge.adapters.copilot_sessions import (
                list_sessions as list_copilot_sessions,
            )

            copilot_home = _copilot_home()
            if copilot_home is None:
                return []
            copilot_sessions = list_copilot_sessions(copilot_home=copilot_home)
            return [
                SessionInfo(
                    session_id=session.session_id,
                    title=session.title,
                    harness="copilot",
                    path=session.path,
                    created=session.created,
                    updated=session.modified,
                )
                for session in copilot_sessions
            ]

        raise UnsupportedCapabilityError(
            f"Harness {self.harness!r} does not support session operations."
        )

    def get(self, session_id: str) -> SessionInfo:
        for session in self.list_sessions():
            if session.session_id == session_id:
                return session
        raise LaunchError(
            f"Unknown session id {session_id!r} for harness {self.harness!r}."
        )

    def delete(self, session_id: str) -> None:
        plugin = get_plugin(self.harness)
        if plugin.sessions_factory is not None:
            plugin.sessions_factory().delete_session(session_id)
            return


        if self.harness == "copilot":
            from harnessbridge.adapters.copilot_sessions import (
                delete_session as delete_copilot_session,
            )

            copilot_home = _copilot_home()
            if copilot_home is None:
                raise LaunchError("Copilot home is not configured.")
            delete_copilot_session(copilot_home=copilot_home, session_id=session_id)
            return

        raise UnsupportedCapabilityError(
            f"Harness {self.harness!r} does not support session deletion."
        )

    def clear_harnessbridge_owned(self) -> list[str]:
        if self.session_mode != "harnessbridge":
            return []
        return []


def _copilot_home() -> Path | None:
    from harnessbridge.config import default_global_config_root

    return default_copilot_home(default_global_config_root())
