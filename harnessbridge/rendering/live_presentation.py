from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from typing import Literal

from harnessbridge.models import RuntimeEventPayload
from harnessbridge.rendering.common import event_matches_filter
from harnessbridge.rendering.live_events import (
    LivePresentationState,
    apply_live_event,
    apply_runtime_state,
    apply_stderr_line,
    apply_stdout_line,
    format_live_event_line,
    new_live_presentation_state,
    normalize_live_event,
)

LiveStyle = Literal["plain", "rich"]


@dataclass(slots=True)
class LivePresentationRenderer:
    structured_output: bool
    json_output: bool
    harness: str | None = None
    model: str | None = None
    hide_stdout: bool = False
    event_filter: frozenset[str] | None = None
    live_style: LiveStyle = "plain"
    live_max_steps: int = 12
    live_include_stdout: bool = False
    stdout_streamed: bool = False
    stderr_streamed: bool = False
    _state: LivePresentationState | None = None
    _seen_text: set[str] | None = None
    _started_at: float | None = None
    _rendered_line_count: int = 0
    _last_compact_line: str | None = None

    def __post_init__(self) -> None:
        self._state = new_live_presentation_state(
            harness=self.harness,
            model=self.model,
        )
        self._seen_text = set()
        self._started_at = time.monotonic()

    def on_stdout_line(self, line: str) -> None:
        if self.hide_stdout or not self.live_include_stdout:
            return
        assert self._state is not None
        apply_stdout_line(self._state, line)
        self._remember_text(line)
        self.stdout_streamed = True
        self._render()

    def on_stderr_line(self, line: str) -> None:
        assert self._state is not None
        apply_stderr_line(self._state, line)
        self._remember_text(line)
        self.stderr_streamed = True
        self._render()

    def on_event(self, event: RuntimeEventPayload, raw_line: str) -> None:
        del raw_line
        if not event_matches_filter(event, self.event_filter):
            return
        normalized = normalize_live_event(event, harness=self.harness)
        if normalized is None:
            return
        assert self._state is not None
        apply_live_event(
            self._state,
            normalized,
            max_steps=self.live_max_steps,
        )
        self._remember_text(normalized.text)
        self._render()

    def on_state(self, state: str) -> None:
        assert self._state is not None
        apply_runtime_state(self._state, state)
        self._render()

    def finish(self) -> None:
        self._render(force=True)
        if sys.stderr.isatty():
            sys.stderr.write("\n")
            sys.stderr.flush()

    def has_seen_text(self, text: str) -> bool:
        if self._seen_text is None:
            return False
        return normalize_live_text(text) in self._seen_text

    def suppress_buffered_stdout(self) -> bool:
        return self.hide_stdout or self.structured_output or self.stdout_streamed

    def replay_event_line(self, event: RuntimeEventPayload) -> str | None:
        return format_live_event_line(event)

    def _render(self, *, force: bool = False) -> None:
        assert self._state is not None
        elapsed_seconds = 0.0
        if self._started_at is not None:
            elapsed_seconds = max(time.monotonic() - self._started_at, 0.0)
        lines = render_live_presentation(
            self._state,
            elapsed_seconds=elapsed_seconds,
            max_steps=self.live_max_steps,
            include_stdout=self.live_include_stdout,
            style=self.live_style,
        )
        if not lines:
            return
        if not sys.stderr.isatty():
            compact = live_compact_line(self._state, elapsed_seconds=elapsed_seconds)
            if not force and compact == self._last_compact_line:
                return
            self._last_compact_line = compact
            sys.stderr.write(compact + "\n")
            sys.stderr.flush()
            return

        previous_count = self._rendered_line_count
        if previous_count > 0:
            sys.stderr.write(f"\x1b[{previous_count}F")
        for line in lines:
            sys.stderr.write("\x1b[2K")
            sys.stderr.write(line)
            sys.stderr.write("\n")
        extra_lines = max(previous_count - len(lines), 0)
        for _ in range(extra_lines):
            sys.stderr.write("\x1b[2K\n")
        self._rendered_line_count = max(len(lines), previous_count)
        sys.stderr.flush()

    def _remember_text(self, text: str | None) -> None:
        normalized = normalize_live_text(text or "")
        if not normalized:
            return
        assert self._seen_text is not None
        self._seen_text.add(normalized)


def render_live_presentation(
    state: LivePresentationState,
    *,
    elapsed_seconds: float,
    max_steps: int,
    include_stdout: bool,
    style: LiveStyle,
) -> list[str]:
    descriptor = state.harness or "run"
    if state.model:
        descriptor = f"{descriptor}/{state.model}"
    lines: list[str] = [f"RUN  {descriptor}"]
    lines.append(f"Status: {state.status} ({elapsed_seconds:.1f}s)")
    lines.append(f"Events: {state.event_count}")
    if state.session_title or state.session_id:
        session = state.session_title or "session"
        if state.session_id:
            session = f"{session} ({state.session_id})"
        lines.append(f"Session: {session}")
    if state.active_step:
        lines.extend(["", "Current step:", f"- {state.active_step}"])
    if state.active_tool:
        lines.extend(["", "Active tool:", f"- {state.active_tool}"])
    if state.active_command:
        lines.extend(["", "Active command:", f"- {state.active_command}"])
    if state.assistant_partial_text:
        lines.extend(["", "Assistant (partial):", f"- {state.assistant_partial_text}"])
    elif state.last_assistant_text:
        lines.extend(["", "Assistant:", f"- {state.last_assistant_text}"])
    if state.latest_tool_activity:
        lines.extend(["", "Tool activity:", f"- {state.latest_tool_activity}"])
    usage_line = _usage_compact_text(state)
    if usage_line is not None:
        lines.extend(["", "Usage:", f"- {usage_line}"])
    if state.recent_messages:
        lines.append("")
        lines.append("Recent messages:")
        for message in state.recent_messages[-4:]:
            lines.append(f"- {message}")
    if include_stdout and state.recent_output:
        lines.append("")
        lines.append("Recent output:")
        for output_line in state.recent_output[-4:]:
            lines.append(f"- {output_line}")
    if state.completed_steps:
        lines.append("")
        lines.append("Completed:")
        for completed in state.completed_steps[-max_steps:]:
            lines.append(f"- {completed}")
    if state.warnings:
        lines.append("")
        lines.append("Warnings:")
        for warning in state.warnings[-4:]:
            lines.append(f"- {warning}")
    if style == "rich":
        return _rich_style_lines(lines)
    return lines


def live_compact_line(state: LivePresentationState, *, elapsed_seconds: float) -> str:
    descriptor = state.harness or "run"
    if state.model:
        descriptor = f"{descriptor}/{state.model}"
    focus = (
        state.last_assistant_text
        or state.assistant_partial_text
        or state.active_command
        or state.active_tool
        or state.active_step
    )
    if focus is None and state.recent_messages:
        focus = state.recent_messages[-1]
    if focus is None and state.completed_steps:
        focus = state.completed_steps[-1]
    if focus is None:
        focus = state.status
    focus = normalize_live_text(focus)
    if len(focus) > 96:
        focus = focus[:93] + "..."
    usage_suffix = ""
    if state.latest_usage is not None and state.latest_usage.total_tokens is not None:
        usage_suffix = f" | total {state.latest_usage.total_tokens} tok"
    return (
        f"[live] {elapsed_seconds:.1f}s "
        f"{descriptor} {state.status}: {focus}{usage_suffix}"
    )


def normalize_live_text(text: str) -> str:
    return " ".join(text.split())


def _rich_style_lines(lines: list[str]) -> list[str]:
    if not lines:
        return lines
    width = max(len(line) for line in lines)
    top = "┌" + ("─" * (width + 2)) + "┐"
    bottom = "└" + ("─" * (width + 2)) + "┘"
    body = [f"│ {line.ljust(width)} │" for line in lines]
    return [top, *body, bottom]


def _usage_compact_text(state: LivePresentationState) -> str | None:
    usage = state.latest_usage
    if usage is None:
        return None
    parts: list[str] = []
    if usage.input_tokens is not None:
        parts.append(f"in {usage.input_tokens}")
    if usage.output_tokens is not None:
        parts.append(f"out {usage.output_tokens}")
    if usage.cache_read_tokens is not None:
        parts.append(f"cache-read {usage.cache_read_tokens}")
    if usage.cache_write_tokens is not None:
        parts.append(f"cache-write {usage.cache_write_tokens}")
    if usage.total_tokens is not None:
        parts.append(f"total {usage.total_tokens}")
    if state.usage_source:
        parts.append(f"src {state.usage_source}")
    if not parts:
        return None
    return "  ".join(parts)
