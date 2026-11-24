from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from typing import Literal

from harnessbridge.adapters.opencode_support import session_update_from_event
from harnessbridge.models import RuntimeEventPayload
from harnessbridge.rendering.common import event_matches_filter, find_event_text
from harnessbridge.rendering.live_events import (
    _looks_like_copilot_event,
    format_live_event_line,
    has_provider_live_events,
    normalize_live_event,
)

IGNORED_LIVE_EVENT_TYPES = {
    "thread.started",
    "turn.started",
    "session.updated",
    "session.status",
    "session.idle",
    "item.started",
}
LIVE_SPINNER_FRAMES = ("-", "\\", "|", "/")


@dataclass(slots=True)
class LiveRenderer:
    structured_output: bool
    json_output: bool
    mode: Literal["spinner", "events"] = "spinner"
    harness: str | None = None
    model: str | None = None
    hide_stdout: bool = False
    event_filter: frozenset[str] | None = None
    stdout_streamed: bool = False
    stderr_streamed: bool = False
    status_to_stderr: bool | None = None
    _seen_text: set[str] | None = None
    _status_started_at: float | None = None
    _status_active: bool = False
    _last_status_line: str | None = None

    def __post_init__(self) -> None:
        self._seen_text = set()
        self._status_started_at = time.monotonic()
        if self.status_to_stderr is None:
            self.status_to_stderr = self.mode == "spinner" and sys.stderr.isatty()

    def on_stdout_line(self, line: str) -> None:
        if self.mode == "spinner":
            self._render_status("stdout", line)
        if self.structured_output or self.hide_stdout:
            return
        self.stdout_streamed = (
            self._emit(line, err=self.json_output) or self.stdout_streamed
        )

    def on_stderr_line(self, line: str) -> None:
        if self.mode == "spinner":
            self._render_status("stderr", line)
        self.stderr_streamed = self._emit(line, err=True) or self.stderr_streamed

    def on_event(self, event: RuntimeEventPayload, raw_line: str) -> None:
        del raw_line
        if not event_matches_filter(event, self.event_filter):
            return
        if has_provider_live_events(event, harness=self.harness):
            self._on_provider_event(event)
            return
        if self.harness == "copilot" or _looks_like_copilot_event(event):
            self._on_copilot_event(event)
            return
        if self.harness == "opencode":
            self._on_opencode_event(event)
            return
        text = (
            live_event_text(event)
            if self.mode == "spinner"
            else format_live_event_line(event)
        )
        if text is None:
            return
        if self.mode == "spinner":
            self._render_status("event", text)
        self.stdout_streamed = (
            self._emit(text, err=self.json_output) or self.stdout_streamed
        )

    def _on_opencode_event(self, event: RuntimeEventPayload) -> None:
        normalized = normalize_live_event(event, harness=self.harness)
        if normalized is None:
            return
        text = normalized.text
        if text is None:
            return
        if self.mode == "spinner":
            self._render_status("event", text)
            if normalized.kind == "assistant_message_delta":
                return
        self.stdout_streamed = (
            self._emit(text, err=self.json_output) or self.stdout_streamed
        )

    def _on_copilot_event(self, event: RuntimeEventPayload) -> None:
        normalized = normalize_live_event(event, harness=self.harness)
        if normalized is None:
            return
        text = normalized.text
        if text is None:
            if self.mode == "spinner":
                label = normalized.event_name or normalized.kind
                self._render_status("event", label)
            return
        if self.mode == "spinner":
            self._render_status("event", text)
            if normalized.kind == "assistant_message_delta":
                return
            if normalized.kind == "tool_progress":
                return
        self.stdout_streamed = (
            self._emit(text, err=self.json_output) or self.stdout_streamed
        )

    def _on_provider_event(self, event: RuntimeEventPayload) -> None:
        normalized = normalize_live_event(event, harness=self.harness)
        if normalized is None:
            return
        text = normalized.text
        if text is None:
            if self.mode == "spinner":
                label = normalized.event_name or normalized.kind
                self._render_status("event", label)
            return
        if self.mode == "spinner":
            self._render_status("event", text)
            if normalized.kind == "assistant_message_delta":
                return
            if normalized.kind == "tool_progress":
                return
        self.stdout_streamed = (
            self._emit(text, err=self.json_output) or self.stdout_streamed
        )

    def on_state(self, state: str) -> None:
        if self.mode != "spinner":
            return
        self._render_status("state", state)

    def finish(self) -> None:
        if not self._status_active:
            return
        assert self.status_to_stderr is not None
        if self.status_to_stderr:
            sys.stderr.write("\n")
            sys.stderr.flush()
        self._status_active = False
        self._last_status_line = None

    def has_seen_text(self, text: str) -> bool:
        if self._seen_text is None:
            return False
        return normalize_live_text(text) in self._seen_text

    def suppress_buffered_stdout(self) -> bool:
        return self.hide_stdout or self.structured_output or self.stdout_streamed

    def _emit(self, text: str, *, err: bool) -> bool:
        normalized = normalize_live_text(text)
        if not normalized:
            return False
        assert self._seen_text is not None
        self._seen_text.add(normalized)
        if err and self._status_active:
            assert self.status_to_stderr is not None
            if self.status_to_stderr:
                sys.stderr.write("\n")
                sys.stderr.flush()
            self._status_active = False
        print(text.rstrip("\n"), file=sys.stderr if err else sys.stdout, flush=True)
        return True

    def _render_status(self, activity: str, text: str) -> None:
        if not self.status_to_stderr:
            return
        elapsed = 0.0
        if self._status_started_at is not None:
            elapsed = max(time.monotonic() - self._status_started_at, 0.0)
        line = live_status_text(
            activity=activity,
            elapsed_seconds=elapsed,
            harness=self.harness,
            model=self.model,
            text=text,
        )
        if line == self._last_status_line:
            return
        self._last_status_line = line
        self._status_active = True
        sys.stderr.write("\r" + line[:160].ljust(160))
        sys.stderr.flush()


def live_event_text(event: RuntimeEventPayload) -> str | None:
    event_type = event.get("type") or event.get("event") or event.get("hookEventName")
    if isinstance(event_type, str) and event_type in IGNORED_LIVE_EVENT_TYPES:
        return None
    if event_type == "session.created":
        update = session_update_from_event(event)
        title = update.get("session_title")
        session_id = update.get("session_id")
        parts = ["session created"]
        if title:
            parts.append(title)
        if session_id:
            parts.append(f"({session_id})")
        return " ".join(parts)
    if event_type == "session.compacted":
        return "session compacted"

    command = find_event_text(event, preferred_keys={"command", "cmd"})
    if command is not None:
        return f"$ {command}"

    return find_event_text(
        event,
        preferred_keys={"text", "message", "content", "delta", "output", "error"},
    )


def normalize_live_text(text: str) -> str:
    return text.strip()


def live_status_text(
    *,
    activity: str,
    elapsed_seconds: float,
    harness: str | None,
    model: str | None,
    text: str,
) -> str:
    spinner = LIVE_SPINNER_FRAMES[int(elapsed_seconds * 4) % len(LIVE_SPINNER_FRAMES)]
    descriptor = harness or "run"
    if model:
        descriptor = f"{descriptor}/{model}"
    detail = normalize_live_text(text)
    if len(detail) > 96:
        detail = detail[:93] + "..."
    parts = [spinner, f"{elapsed_seconds:.1f}s", descriptor, f"[{activity}]"]
    if detail:
        parts.append(detail)
    return " ".join(parts)
