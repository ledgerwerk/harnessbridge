from __future__ import annotations

import json
from pathlib import Path

import pytest

from harnessbridge.adapters.copilot_sessions import (
    CopilotSession,
    delete_session,
    list_sessions,
    session_matches_prefix,
    session_sidecar_path,
    session_state_root,
    write_session_metadata,
)
from harnessbridge.errors import LaunchError


def test_list_sessions_returns_empty_for_missing_root(tmp_path: Path) -> None:
    assert list_sessions(copilot_home=tmp_path / "copilot") == []


def test_list_sessions_reads_metadata_and_sorts_newest_first(tmp_path: Path) -> None:
    copilot_home = tmp_path / "copilot"
    root = session_state_root(copilot_home)
    first = root / "session-1"
    second = root / "session-2"
    first.mkdir(parents=True)
    second.mkdir(parents=True)
    write_session_metadata(first, {"title": "older title"})
    write_session_metadata(second, {"title": "newer title"})
    first.touch()
    second.touch()

    sessions = list_sessions(copilot_home=copilot_home)

    assert [session.session_id for session in sessions] == ["session-2", "session-1"]
    assert sessions[0].title == "newer title"
    assert json.loads(sessions[0].raw_line)["path"] == str(second)


def test_list_sessions_falls_back_to_session_id_without_metadata(
    tmp_path: Path,
) -> None:
    copilot_home = tmp_path / "copilot"
    session_dir = session_state_root(copilot_home) / "session-1"
    session_dir.mkdir(parents=True)

    sessions = list_sessions(copilot_home=copilot_home)

    assert sessions == [
        CopilotSession(
            session_id="session-1",
            title="session-1",
            raw_line=json.dumps(
                {
                    "session_id": "session-1",
                    "title": "session-1",
                    "path": str(session_dir),
                    "metadata": None,
                },
                sort_keys=True,
            ),
            path=str(session_dir),
            modified=int(session_dir.stat().st_mtime),
            created=int(session_dir.stat().st_ctime),
        )
    ]


def test_delete_session_removes_direct_child_only(tmp_path: Path) -> None:
    copilot_home = tmp_path / "copilot"
    session_dir = session_state_root(copilot_home) / "session-1"
    session_dir.mkdir(parents=True)
    write_session_metadata(session_dir, {"title": "delete me"})

    delete_session(copilot_home=copilot_home, session_id="session-1")

    assert not session_dir.exists()


def test_delete_session_rejects_missing_session(tmp_path: Path) -> None:
    with pytest.raises(LaunchError, match="Unknown Copilot session id"):
        delete_session(copilot_home=tmp_path / "copilot", session_id="missing")


def test_delete_session_rejects_path_escape(tmp_path: Path) -> None:
    copilot_home = tmp_path / "copilot"
    session_state_root(copilot_home).mkdir(parents=True)

    with pytest.raises(LaunchError, match="outside Copilot session root"):
        delete_session(copilot_home=copilot_home, session_id="../escape")


def test_session_matches_prefix_supports_strict_and_non_strict() -> None:
    strict_session = CopilotSession(
        session_id="session-1",
        title="rtd:12345678: fix tests",
        raw_line="",
        path="/tmp/session-1",
    )
    loose_session = CopilotSession(
        session_id="session-2",
        title="rtd: fix tests",
        raw_line="",
        path="/tmp/session-2",
    )

    assert session_matches_prefix(strict_session, prefix="rtd", strict=False) is True
    assert session_matches_prefix(strict_session, prefix="rtd", strict=True) is True
    assert session_matches_prefix(loose_session, prefix="rtd", strict=False) is True
    assert session_matches_prefix(loose_session, prefix="rtd", strict=True) is False


def test_session_sidecar_path_uses_expected_filename(tmp_path: Path) -> None:
    session_dir = tmp_path / "session-1"
    assert (
        session_sidecar_path(session_dir) == session_dir / ".harnessbridge-session.json"
    )
