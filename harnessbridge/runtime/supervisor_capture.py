from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from harnessbridge.models import (
    AssistantFrame,
    RunEvent,
    RuntimeEventPayload,
    TokenUsage,
)
from harnessbridge.runtime.capture import RuntimeCapture

logger = logging.getLogger(__name__)


@dataclass(slots=True, frozen=True)
class CollectedExecutionData:
    stdout: str | None
    stderr: str | None
    final_message: str | None
    terminal_event: RuntimeEventPayload | None
    assistant_frames: list[AssistantFrame] | None
    usage: TokenUsage | None
    usage_raw: dict[str, object] | None
    usage_source: str | None
    events: list[RunEvent] | None
    event_count: int
    stdout_bytes: int
    stderr_bytes: int
    stdout_truncated: bool
    stderr_truncated: bool


def empty_collected_execution_data() -> CollectedExecutionData:
    return CollectedExecutionData(
        stdout=None,
        stderr=None,
        final_message=None,
        terminal_event=None,
        assistant_frames=None,
        usage=None,
        usage_raw=None,
        usage_source=None,
        events=None,
        event_count=0,
        stdout_bytes=0,
        stderr_bytes=0,
        stdout_truncated=False,
        stderr_truncated=False,
    )


def collect_execution_data(
    capture: RuntimeCapture | None,
    threads: list[threading.Thread],
    capture_output: bool,
    *,
    collect_events: bool,
    final_message_path: str | None,
    thread_join_timeout_seconds: float,
    finalize_capture: Callable[..., tuple[str | None, str | None]] | None = None,
    read_final_message: Callable[[str | None], str | None] | None = None,
) -> CollectedExecutionData:
    if finalize_capture is None:
        finalize_capture = _finalize_capture
    if read_final_message is None:
        read_final_message = _read_final_message
    if capture is None:
        return empty_collected_execution_data()

    stdout, stderr = finalize_capture(
        capture,
        threads,
        capture_output,
        thread_join_timeout_seconds=thread_join_timeout_seconds,
    )
    events = capture.collected_events(collect_events)
    _, terminal_event, _ = capture.snapshot_terminal_state()
    assistant_frames: list[AssistantFrame] | None = None
    usage: TokenUsage | None = None
    usage_raw: dict[str, object] | None = None
    usage_source: str | None = None
    capture_assistant_frames = getattr(capture, "assistant_frames", None)
    if callable(capture_assistant_frames):
        assistant_frames = capture_assistant_frames()
    capture_usage_snapshot = getattr(capture, "usage_snapshot", None)
    if callable(capture_usage_snapshot):
        usage, usage_raw, usage_source = capture_usage_snapshot()
    stdout_bytes, stderr_bytes = capture.byte_counts()
    stdout_truncated = False
    stderr_truncated = False
    truncation_flags = getattr(capture, "truncation_flags", None)
    if callable(truncation_flags):
        stdout_truncated, stderr_truncated = truncation_flags()
    return CollectedExecutionData(
        stdout=stdout,
        stderr=stderr,
        final_message=read_final_message(final_message_path),
        terminal_event=terminal_event,
        assistant_frames=assistant_frames,
        usage=usage,
        usage_raw=usage_raw,
        usage_source=usage_source,
        events=events,
        event_count=capture.structured_event_count(),
        stdout_bytes=stdout_bytes,
        stderr_bytes=stderr_bytes,
        stdout_truncated=stdout_truncated,
        stderr_truncated=stderr_truncated,
    )


def collect_execution_data_best_effort(
    capture: RuntimeCapture | None,
    threads: list[threading.Thread],
    capture_output: bool,
    *,
    collect_events: bool,
    final_message_path: str | None,
    thread_join_timeout_seconds: float,
    finalize_capture: Callable[..., tuple[str | None, str | None]] | None = None,
    read_final_message: Callable[[str | None], str | None] | None = None,
) -> CollectedExecutionData:
    if finalize_capture is None:
        finalize_capture = _finalize_capture
    if read_final_message is None:
        read_final_message = _read_final_message
    try:
        return collect_execution_data(
            capture,
            threads,
            capture_output,
            collect_events=collect_events,
            final_message_path=final_message_path,
            thread_join_timeout_seconds=thread_join_timeout_seconds,
            finalize_capture=finalize_capture,
            read_final_message=read_final_message,
        )
    except BaseException:
        logger.exception("Failed to collect execution data after interruption")
        return empty_collected_execution_data()


def _finalize_capture(
    capture: RuntimeCapture,
    threads: list[threading.Thread],
    capture_output: bool,
    *,
    thread_join_timeout_seconds: float,
) -> tuple[str | None, str | None]:
    for thread in threads:
        thread.join(timeout=thread_join_timeout_seconds)
    return capture.collected_output(capture_output)


def _read_final_message(final_message_path: str | None) -> str | None:
    if not final_message_path:
        return None
    path = Path(final_message_path)
    if not path.exists() or path.stat().st_size == 0:
        return None
    return path.read_text(encoding="utf-8")
