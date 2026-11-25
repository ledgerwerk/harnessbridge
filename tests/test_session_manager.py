from __future__ import annotations

from harnessbridge_opencode.runtime_config import OpenCodeSession
from harnessbridge_opencode.sessions import OpenCodeSessionBackend

from harnessbridge.sessions.manager import SessionInfo, SessionManager


def test_session_manager_lists_plugin_sessions(monkeypatch) -> None:
    session = OpenCodeSession(
        session_id="ses_123",
        title="Review",
        raw_line="{}",
        created=1,
        updated=2,
        directory="/workspace",
    )
    monkeypatch.setattr(
        OpenCodeSessionBackend, "list_sessions", lambda self: [session]
    )

    assert SessionManager("opencode").list_sessions() == [
        SessionInfo(
            session_id="ses_123",
            title="Review",
            harness="opencode",
            path="/workspace",
            created=1,
            updated=2,
        )
    ]


def test_session_manager_deletes_plugin_session(monkeypatch) -> None:
    deleted: list[str] = []
    monkeypatch.setattr(
        OpenCodeSessionBackend,
        "delete_session",
        lambda self, session_id: deleted.append(session_id),
    )

    SessionManager("opencode").delete("ses_123")

    assert deleted == ["ses_123"]
