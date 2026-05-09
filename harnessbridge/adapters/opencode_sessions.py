from __future__ import annotations

import json
import re
import subprocess

from harnessbridge.errors import LaunchError
from harnessbridge.adapters.opencode_support import OpenCodeSession, collapse_title_text

_SESSION_ID_RE = re.compile(r"(ses_[A-Za-z0-9]+)")


def list_sessions(*, max_count: int | None = None) -> list[OpenCodeSession]:
    command = ["opencode", "session", "list", "--format", "json"]
    if max_count is not None:
        command.extend(["--max-count", str(max_count)])
    completed = _run_opencode(command)
    return parse_session_list_output(completed.stdout)


def delete_session(session_id: str) -> None:
    _run_opencode(["opencode", "session", "delete", session_id])


def parse_session_list_output(text: str) -> list[OpenCodeSession]:
    stripped = text.strip()
    if not stripped:
        return []
    try:
        payload = json.loads(stripped)
    except json.JSONDecodeError:
        return _parse_session_table(text)
    if not isinstance(payload, list):
        raise LaunchError("Invalid OpenCode session list output: expected a list.")

    sessions: list[OpenCodeSession] = []
    for entry in payload:
        if not isinstance(entry, dict):
            raise LaunchError(
                "Invalid OpenCode session list output: expected object items."
            )
        session_id = entry.get("id")
        if not isinstance(session_id, str) or not session_id.startswith("ses_"):
            raise LaunchError(
                "Invalid OpenCode session list output: session id is missing."
            )
        title = collapse_title_text(
            entry.get("title") if isinstance(entry.get("title"), str) else None
        )
        sessions.append(
            OpenCodeSession(
                session_id=session_id,
                title=title or session_id,
                raw_line=json.dumps(entry, sort_keys=True),
                created=_optional_int(entry.get("created")),
                updated=_optional_int(entry.get("updated")),
                directory=(
                    entry.get("directory")
                    if isinstance(entry.get("directory"), str)
                    else None
                ),
            )
        )
    return sessions


def session_matches_prefix(
    session: OpenCodeSession,
    *,
    prefix: str,
    strict: bool,
) -> bool:
    escaped_prefix = re.escape(prefix.rstrip(":"))
    if strict:
        return (
            re.match(rf"^{escaped_prefix}:[0-9a-f]{{8}}: ", session.title) is not None
        )
    return session.title.startswith(f"{prefix.rstrip(':')}:")


def _parse_session_table(text: str) -> list[OpenCodeSession]:
    sessions: list[OpenCodeSession] = []
    for raw_line in text.splitlines():
        match = _SESSION_ID_RE.search(raw_line)
        if match is None:
            continue
        session_id = match.group(1)
        title = collapse_title_text(raw_line[match.end() :].strip())
        sessions.append(
            OpenCodeSession(
                session_id=session_id,
                title=title or session_id,
                raw_line=raw_line,
            )
        )
    return sessions


def _run_opencode(command: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        raise LaunchError(f"Failed to run {' '.join(command)!r}: {exc}") from exc
    if completed.returncode == 0:
        return completed
    detail = completed.stderr.strip() or completed.stdout.strip() or "unknown error"
    raise LaunchError(f"OpenCode session command failed: {detail}")


def _optional_int(value: object) -> int | None:
    if value is None:
        return None
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise LaunchError("Invalid OpenCode session list output: timestamp must be an int.")
