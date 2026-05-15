from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from harnessbridge.adapters.opencode_support import collapse_title_text
from harnessbridge.errors import LaunchError

SESSION_STATE_DIRNAME = "session-state"
SESSION_SIDECAR_FILENAME = ".harnessbridge-session.json"
_STRICT_PREFIX_RE = r"^{prefix}:[0-9a-f]{{8}}: "


@dataclass(slots=True, frozen=True)
class CopilotSession:
    session_id: str
    title: str
    raw_line: str
    path: str
    modified: int | None = None
    created: int | None = None


def default_copilot_home(primary_config_root: Path | None) -> Path | None:
    if primary_config_root is None:
        return None
    return primary_config_root / "harnesses" / "copilot"


def session_state_root(copilot_home: Path | str) -> Path:
    return Path(copilot_home).expanduser() / SESSION_STATE_DIRNAME


def session_sidecar_path(session_dir: Path | str) -> Path:
    return Path(session_dir) / SESSION_SIDECAR_FILENAME


def read_session_metadata(session_dir: Path | str) -> dict[str, Any] | None:
    metadata_path = session_sidecar_path(session_dir)
    if not metadata_path.exists() or not metadata_path.is_file():
        return None
    try:
        payload = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    return payload


def write_session_metadata(session_dir: Path | str, payload: dict[str, Any]) -> None:
    metadata_path = session_sidecar_path(session_dir)
    metadata_path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def list_sessions(
    *,
    copilot_home: Path | str,
    max_count: int | None = None,
) -> list[CopilotSession]:
    root = session_state_root(copilot_home)
    if not root.exists():
        return []
    if not root.is_dir():
        raise LaunchError(f"Copilot session-state path is not a directory: {root}")

    sessions: list[CopilotSession] = []
    for session_dir in sorted(
        (path for path in root.iterdir() if path.is_dir()),
        key=lambda path: (path.stat().st_mtime_ns, path.name),
        reverse=True,
    ):
        stat = session_dir.stat()
        metadata = read_session_metadata(session_dir) or {}
        title = _session_title(session_dir.name, metadata)
        raw_line = json.dumps(
            {
                "session_id": session_dir.name,
                "title": title,
                "path": str(session_dir),
                "metadata": metadata or None,
            },
            sort_keys=True,
        )
        sessions.append(
            CopilotSession(
                session_id=session_dir.name,
                title=title,
                raw_line=raw_line,
                path=str(session_dir),
                modified=int(stat.st_mtime),
                created=int(stat.st_ctime),
            )
        )
        if max_count is not None and len(sessions) >= max_count:
            break
    return sessions


def delete_session(*, copilot_home: Path | str, session_id: str) -> None:
    root = session_state_root(copilot_home).resolve()
    candidate = (root / session_id).resolve()
    if candidate.parent != root:
        raise LaunchError(
            f"Refusing to delete path outside Copilot session root: {candidate}"
        )
    if not candidate.exists():
        raise LaunchError(f"Unknown Copilot session id: {session_id}")
    if not candidate.is_dir():
        raise LaunchError(f"Copilot session is not a directory: {candidate}")
    shutil.rmtree(candidate)


def session_matches_prefix(
    session: CopilotSession,
    *,
    prefix: str,
    strict: bool,
) -> bool:
    escaped_prefix = re.escape(prefix.rstrip(":"))
    if strict:
        return (
            re.match(
                _STRICT_PREFIX_RE.format(prefix=escaped_prefix),
                session.title,
            )
            is not None
        )
    return session.title.startswith(f"{prefix.rstrip(':')}:")


def newest_session_dir(
    *,
    copilot_home: Path | str,
    started_at: float | None = None,
    finished_at: float | None = None,
) -> Path | None:
    root = session_state_root(copilot_home)
    if not root.exists() or not root.is_dir():
        return None
    lower_bound = started_at
    upper_bound = finished_at
    candidates: list[Path] = []
    for path in root.iterdir():
        if not path.is_dir():
            continue
        modified = path.stat().st_mtime
        if lower_bound is not None and modified < lower_bound:
            continue
        if upper_bound is not None and modified > upper_bound:
            continue
        candidates.append(path)
    if not candidates:
        candidates = [path for path in root.iterdir() if path.is_dir()]
    if not candidates:
        return None
    return max(candidates, key=lambda path: (path.stat().st_mtime_ns, path.name))


def _session_title(session_id: str, metadata: dict[str, Any]) -> str:
    raw_title = metadata.get("title")
    title = collapse_title_text(raw_title if isinstance(raw_title, str) else None)
    return title or session_id
