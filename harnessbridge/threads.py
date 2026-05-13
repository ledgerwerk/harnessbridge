from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from harnessbridge.errors import LaunchError
from harnessbridge.models import RunResult

DEFAULT_THREAD_MAX_CHARS = 60000
_TURN_HEADER_RE = re.compile(r"^## Turn ", re.MULTILINE)
_TRUNCATION_NOTICE = (
    "[Earlier thread content omitted by harnessbridge because "
    "--thread-max-chars={max_chars} was exceeded. Showing the tail of the thread.]"
)
_THREAD_HEADER_SCHEMA = "harnessbridge.thread.v1"


@dataclass(slots=True, frozen=True)
class ThreadContext:
    path: str
    exists: bool
    original_chars: int
    included_chars: int
    was_truncated: bool
    text: str


def resolve_thread_path(path: str, *, cwd: str | None) -> str:
    base = Path(cwd) if cwd is not None else Path.cwd()
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = base / candidate
    return str(candidate.resolve())


def load_thread_context(path: str, *, max_chars: int) -> ThreadContext:
    thread_path = Path(path)
    if thread_path.exists() and thread_path.is_dir():
        raise LaunchError(f"Thread path is a directory: {path}")
    if not thread_path.exists():
        return ThreadContext(
            path=path,
            exists=False,
            original_chars=0,
            included_chars=0,
            was_truncated=False,
            text="",
        )
    try:
        content = thread_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise LaunchError(f"Failed to read thread file {path}: {exc}") from exc
    original_chars = len(content)
    if original_chars <= max_chars:
        return ThreadContext(
            path=path,
            exists=True,
            original_chars=original_chars,
            included_chars=original_chars,
            was_truncated=False,
            text=content,
        )
    tail = content[-max_chars:]
    notice = _TRUNCATION_NOTICE.format(max_chars=max_chars)
    return ThreadContext(
        path=path,
        exists=True,
        original_chars=original_chars,
        included_chars=len(tail),
        was_truncated=True,
        text=f"{notice}\n\n{tail}",
    )


def build_thread_prompt(current_prompt: str, context: ThreadContext | None) -> str:
    if context is None or not context.text.strip():
        return current_prompt
    return (
        "You are continuing a harnessbridge thread.\n"
        "Use the previous turns as context. Do not repeat the thread unless needed.\n\n"
        "# Previous thread\n\n"
        f"{context.text}\n\n"
        "# Current user request\n\n"
        f"{current_prompt}"
    )


def append_thread_turn(
    path: str,
    *,
    result: RunResult,
    user_prompt: str,
    assistant_text: str | None,
) -> None:
    thread_path = Path(path)
    if thread_path.exists() and thread_path.is_dir():
        raise LaunchError(f"Thread path is a directory: {path}")
    try:
        thread_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise LaunchError(
            f"Failed to create parent directories for thread file {path}: {exc}"
        ) from exc
    try:
        existing_text = (
            thread_path.read_text(encoding="utf-8") if thread_path.exists() else ""
        )
    except OSError as exc:
        raise LaunchError(f"Failed to read thread file {path}: {exc}") from exc
    turn_number = len(_TURN_HEADER_RE.findall(existing_text)) + 1
    if not existing_text:
        existing_text = _thread_header(_iso_timestamp(result.started_at))
    turn_block = _thread_turn_block(
        turn=turn_number,
        result=result,
        user_prompt=user_prompt,
        assistant_text=_assistant_text_for_thread(result, assistant_text),
    )
    content = f"{existing_text.rstrip()}\n\n{turn_block}\n"
    try:
        thread_path.write_text(content, encoding="utf-8")
    except OSError as exc:
        raise LaunchError(f"Failed to write thread file {path}: {exc}") from exc


def _thread_header(created_at: str) -> str:
    header = json.dumps(
        {"schema": _THREAD_HEADER_SCHEMA, "created_at": created_at},
        separators=(",", ":"),
    )
    return (
        "# harnessbridge thread\n\n"
        "```hbridge-thread\n"
        f"{header}\n"
        "```"
    )


def _thread_turn_block(
    *,
    turn: int,
    result: RunResult,
    user_prompt: str,
    assistant_text: str,
) -> str:
    timestamp = _iso_timestamp(result.finished_at)
    metadata = json.dumps(
        {
            "turn": turn,
            "harness": result.harness,
            "status": result.status.value,
            "model": result.resolved_model,
            "duration_seconds": round(result.duration_seconds, 2),
            "prompt_hash": result.prompt_hash,
            "session_id": result.session_id,
        },
        separators=(",", ":"),
    )
    heading = (
        f"## Turn {turn} -- {timestamp} -- "
        f"{result.harness} -- {result.status.value}"
    )
    return (
        f"{heading}\n\n"
        "```hbridge-turn\n"
        f"{metadata}\n"
        "```\n\n"
        "### User\n\n"
        f"{user_prompt.rstrip()}\n\n"
        "### Assistant\n\n"
        f"{assistant_text.rstrip()}"
    )


def _assistant_text_for_thread(result: RunResult, assistant_text: str | None) -> str:
    if assistant_text is not None and assistant_text.strip():
        return assistant_text
    parts = [f"Run ended with status {result.status.value}."]
    if result.completion_method:
        parts[0] = (
            f"Run ended with status {result.status.value} via "
            f"{result.completion_method}."
        )
    detail = _last_nonempty_text(result.stderr) or _last_nonempty_text(result.stdout)
    if detail is not None:
        parts.append(detail)
    return "\n\n".join(parts)


def _last_nonempty_text(text: str | None) -> str | None:
    if not text:
        return None
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return None
    return "\n".join(lines[-3:])


def _iso_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
