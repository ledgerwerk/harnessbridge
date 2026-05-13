from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import IO, Any, Literal

from harnessbridge.adapters.base import Harness
from harnessbridge.adapters.structured_events import normalize_structured_event
from harnessbridge.errors import LaunchError
from harnessbridge.models import (
    AssistantFrame,
    CaptureStrategy,
    RunEvent,
    RunStatus,
    RuntimeEventPayload,
    TokenUsage,
)

logger = logging.getLogger(__name__)

TRUNCATED_OUTPUT_HEADER = "[harnessbridge output truncated]\n"


@dataclass(slots=True, frozen=True)
class CapturePolicy:
    strategy: CaptureStrategy
    max_stdout_bytes: int | None
    max_stderr_bytes: int | None
    max_combined_output_bytes: int | None


@dataclass(slots=True)
class CaptureChunk:
    stream: Literal["stdout", "stderr"]
    text: str
    byte_length: int


@dataclass(slots=True)
class TranscriptWriter:
    path: str
    _handle: IO[str]
    _lock: threading.Lock

    def write(self, text: str) -> None:
        with self._lock:
            self._handle.write(text)
            self._handle.flush()

    def close(self) -> None:
        with self._lock:
            self._handle.close()


class RuntimeCapture:
    def __init__(
        self,
        harness: Harness,
        *,
        capture_policy: CapturePolicy,
        structured_output: bool,
        collect_events: bool = False,
        on_stdout_line: Callable[[str], None] | None = None,
        on_stderr_line: Callable[[str], None] | None = None,
        on_event: Callable[[RuntimeEventPayload, str], None] | None = None,
    ) -> None:
        self._harness = harness
        self._capture_policy = capture_policy
        self._structured_output = structured_output
        self._events: list[RunEvent] | None = [] if collect_events else None
        self._on_stdout_line = on_stdout_line
        self._on_stderr_line = on_stderr_line
        self._on_event = on_event
        self._lock = threading.Lock()
        self._chunks: list[CaptureChunk] = []
        self._stdout_bytes = 0
        self._stderr_bytes = 0
        self._combined_bytes = 0
        self._stdout_bytes_seen = 0
        self._stderr_bytes_seen = 0
        self._stdout_truncated = False
        self._stderr_truncated = False
        self._terminal_status: RunStatus | None = None
        self._terminal_event: RuntimeEventPayload | None = None
        self._terminal_event_seen_at: float | None = None
        self._structured_event_count = 0
        self._assistant_frames: list[AssistantFrame] = []
        self._usage: TokenUsage | None = None
        self._usage_raw: dict[str, object] | None = None
        self._usage_source: str | None = None

    def add_stdout_line(self, line: str) -> None:
        with self._lock:
            self._append_output("stdout", line)
            self._append_runtime_event("stdout", raw_line=line, event=None)
        self._safe_callback(self._on_stdout_line, line, callback_name="on_stdout_line")
        if not self._structured_output:
            return
        event = self._harness.parse_event_line(line.rstrip("\n"))
        if event is None:
            return
        self._safe_callback(self._on_event, event, line, callback_name="on_event")
        terminal_status = self._harness.classify_terminal_event(event)
        normalized = normalize_structured_event(
            getattr(self._harness, "name", ""),
            dict(event),
        )
        with self._lock:
            self._structured_event_count += 1
            self._append_runtime_event("event", raw_line=line, event=event)
            if normalized.assistant_frame is not None:
                self._append_assistant_frame(normalized.assistant_frame)
            if normalized.usage is not None or normalized.usage_raw is not None:
                self._usage = normalized.usage
                self._usage_raw = normalized.usage_raw
                self._usage_source = normalized.usage_source
            if self._terminal_status is None and terminal_status is not None:
                self._terminal_status = terminal_status
                self._terminal_event = event
                self._terminal_event_seen_at = time.monotonic()

    def add_stderr_line(self, line: str) -> None:
        with self._lock:
            self._append_output("stderr", line)
            self._append_runtime_event("stderr", raw_line=line, event=None)
        self._safe_callback(self._on_stderr_line, line, callback_name="on_stderr_line")

    def snapshot_terminal_state(
        self,
    ) -> tuple[RunStatus | None, RuntimeEventPayload | None, float | None]:
        with self._lock:
            return (
                self._terminal_status,
                self._terminal_event,
                self._terminal_event_seen_at,
            )

    def collected_output(self, capture_output: bool) -> tuple[str | None, str | None]:
        if not capture_output or self._capture_policy.strategy == "off":
            return None, None
        with self._lock:
            stdout = "".join(
                chunk.text for chunk in self._chunks if chunk.stream == "stdout"
            )
            stderr = "".join(
                chunk.text for chunk in self._chunks if chunk.stream == "stderr"
            )
            if self._stdout_truncated:
                stdout = TRUNCATED_OUTPUT_HEADER + stdout
            if self._stderr_truncated:
                stderr = TRUNCATED_OUTPUT_HEADER + stderr
        return stdout, stderr

    def collected_events(self, collect_events: bool) -> list[RunEvent] | None:
        if not collect_events:
            return None
        with self._lock:
            if self._events is None:
                return None
            return list(self._events)

    def truncation_flags(self) -> tuple[bool, bool]:
        with self._lock:
            return self._stdout_truncated, self._stderr_truncated

    def byte_counts(self) -> tuple[int, int]:
        with self._lock:
            return self._stdout_bytes_seen, self._stderr_bytes_seen

    def structured_event_count(self) -> int:
        with self._lock:
            return self._structured_event_count

    def assistant_frames(self) -> list[AssistantFrame] | None:
        with self._lock:
            if not self._assistant_frames:
                return None
            return list(self._assistant_frames)

    def usage_snapshot(
        self,
    ) -> tuple[TokenUsage | None, dict[str, object] | None, str | None]:
        with self._lock:
            return self._usage, self._usage_raw, self._usage_source

    def _append_output(self, stream: Literal["stdout", "stderr"], text: str) -> None:
        byte_length = len(text.encode("utf-8"))
        self._increment_seen_counts(stream, byte_length)
        if self._capture_policy.strategy == "off":
            return
        self._chunks.append(
            CaptureChunk(stream=stream, text=text, byte_length=byte_length)
        )
        self._increment_buffered_counts(stream, byte_length)
        self._enforce_capture_limits()

    def _enforce_capture_limits(self) -> None:
        if self._capture_policy.strategy != "tail":
            return

        while True:
            combined_limit = self._capture_policy.max_combined_output_bytes
            if combined_limit is not None and self._combined_bytes > combined_limit:
                self._trim_chunk(0, self._combined_bytes - combined_limit)
                continue

            stdout_limit = self._capture_policy.max_stdout_bytes
            if stdout_limit is not None and self._stdout_bytes > stdout_limit:
                self._trim_oldest_chunk("stdout", self._stdout_bytes - stdout_limit)
                continue

            stderr_limit = self._capture_policy.max_stderr_bytes
            if stderr_limit is not None and self._stderr_bytes > stderr_limit:
                self._trim_oldest_chunk("stderr", self._stderr_bytes - stderr_limit)
                continue

            return

    def _trim_oldest_chunk(
        self,
        stream: Literal["stdout", "stderr"],
        bytes_to_remove: int,
    ) -> None:
        for index, chunk in enumerate(self._chunks):
            if chunk.stream == stream:
                self._trim_chunk(index, bytes_to_remove)
                return

    def _trim_chunk(self, index: int, bytes_to_remove: int) -> None:
        if bytes_to_remove <= 0:
            return
        chunk = self._chunks[index]
        if bytes_to_remove >= chunk.byte_length:
            removed_bytes = chunk.byte_length
            del self._chunks[index]
        else:
            trimmed_text, removed_bytes = trim_text_prefix(chunk.text, bytes_to_remove)
            self._chunks[index] = CaptureChunk(
                stream=chunk.stream,
                text=trimmed_text,
                byte_length=chunk.byte_length - removed_bytes,
            )
        self._mark_truncated(chunk.stream)
        self._decrement_counts(chunk.stream, removed_bytes)

    def _increment_seen_counts(
        self,
        stream: Literal["stdout", "stderr"],
        byte_length: int,
    ) -> None:
        if stream == "stdout":
            self._stdout_bytes_seen += byte_length
        else:
            self._stderr_bytes_seen += byte_length

    def _increment_buffered_counts(
        self,
        stream: Literal["stdout", "stderr"],
        byte_length: int,
    ) -> None:
        self._combined_bytes += byte_length
        if stream == "stdout":
            self._stdout_bytes += byte_length
        else:
            self._stderr_bytes += byte_length

    def _decrement_counts(
        self,
        stream: Literal["stdout", "stderr"],
        byte_length: int,
    ) -> None:
        self._combined_bytes -= byte_length
        if stream == "stdout":
            self._stdout_bytes -= byte_length
        else:
            self._stderr_bytes -= byte_length

    def _mark_truncated(self, stream: Literal["stdout", "stderr"]) -> None:
        if stream == "stdout":
            self._stdout_truncated = True
        else:
            self._stderr_truncated = True

    def _append_runtime_event(
        self,
        source: Literal["stdout", "stderr", "event"],
        *,
        raw_line: str | None,
        event: RuntimeEventPayload | None,
    ) -> None:
        if self._events is None:
            return
        self._events.append(
            RunEvent(
                timestamp=datetime.now(timezone.utc),
                source=source,
                raw_line=raw_line,
                event=event,
            )
        )

    def _append_assistant_frame(self, frame: AssistantFrame) -> None:
        text = frame.text.strip()
        if not text:
            return
        normalized = AssistantFrame(
            source_event_type=frame.source_event_type,
            text=text,
            is_partial=frame.is_partial,
            is_final=frame.is_final,
            timestamp=frame.timestamp,
        )
        if not self._assistant_frames:
            self._assistant_frames.append(normalized)
            return
        previous = self._assistant_frames[-1]
        if (
            previous.text == normalized.text
            and previous.is_final == normalized.is_final
        ):
            return
        if normalized.is_partial and previous.is_partial:
            if normalized.text.startswith(previous.text):
                self._assistant_frames[-1] = normalized
                return
            if previous.text.startswith(normalized.text):
                return
        if (
            normalized.is_final
            and previous.is_partial
            and previous.text == normalized.text
        ):
            self._assistant_frames[-1] = normalized
            return
        self._assistant_frames.append(normalized)

    def _safe_callback(
        self,
        callback: Callable[..., None] | None,
        *args: Any,
        callback_name: str,
    ) -> None:
        if callback is None:
            return
        try:
            callback(*args)
        except Exception:
            logger.exception("Live callback %s failed", callback_name)


def start_capture_threads(
    process: Any,
    harness: Harness,
    *,
    capture_policy: CapturePolicy,
    structured_output: bool,
    collect_events: bool = False,
    on_stdout_line: Callable[[str], None] | None = None,
    on_stderr_line: Callable[[str], None] | None = None,
    on_event: Callable[[RuntimeEventPayload, str], None] | None = None,
) -> tuple[RuntimeCapture, list[threading.Thread]]:
    capture = RuntimeCapture(
        harness,
        capture_policy=capture_policy,
        structured_output=structured_output,
        collect_events=collect_events,
        on_stdout_line=on_stdout_line,
        on_stderr_line=on_stderr_line,
        on_event=on_event,
    )
    threads: list[threading.Thread] = []
    if process.stdout is not None:
        threads.append(_spawn_stream_thread(process.stdout, capture.add_stdout_line))
    if process.stderr is not None:
        threads.append(_spawn_stream_thread(process.stderr, capture.add_stderr_line))
    return capture, threads


def build_capture_policy(
    *,
    strategy: CaptureStrategy,
    max_stdout_bytes: int | None,
    max_stderr_bytes: int | None,
    max_combined_output_bytes: int | None,
) -> CapturePolicy:
    if strategy not in {"full", "tail", "off"}:
        raise LaunchError(f"Unsupported capture_strategy: {strategy!r}")
    for key, value in (
        ("max_stdout_bytes", max_stdout_bytes),
        ("max_stderr_bytes", max_stderr_bytes),
        ("max_combined_output_bytes", max_combined_output_bytes),
    ):
        if value is not None and value <= 0:
            raise LaunchError(f"{key} must be greater than zero.")
    return CapturePolicy(
        strategy=strategy,
        max_stdout_bytes=max_stdout_bytes,
        max_stderr_bytes=max_stderr_bytes,
        max_combined_output_bytes=max_combined_output_bytes,
    )


def trim_text_prefix(text: str, bytes_to_remove: int) -> tuple[str, int]:
    if bytes_to_remove <= 0:
        return text, 0
    encoded = text.encode("utf-8")
    if bytes_to_remove >= len(encoded):
        return "", len(encoded)
    trimmed_text = encoded[bytes_to_remove:].decode("utf-8", errors="ignore")
    removed_bytes = len(encoded) - len(trimmed_text.encode("utf-8"))
    return trimmed_text, removed_bytes


def open_transcript_writer(path: str | None) -> TranscriptWriter | None:
    if path is None:
        return None
    try:
        handle = Path(path).expanduser().open("w", encoding="utf-8")
    except OSError as exc:
        raise LaunchError(f"Failed to open transcript file {path}: {exc}") from exc
    return TranscriptWriter(
        path=str(Path(path).expanduser()),
        _handle=handle,
        _lock=threading.Lock(),
    )


def close_transcript_writer(writer: TranscriptWriter | None) -> None:
    if writer is None:
        return
    writer.close()


def _spawn_stream_thread(
    stream: IO[str], handler: Callable[[str], None]
) -> threading.Thread:
    thread = threading.Thread(
        target=_consume_stream,
        args=(stream, handler),
        daemon=True,
    )
    thread.start()
    return thread


def _consume_stream(stream: IO[str], handler: Callable[[str], None]) -> None:
    try:
        for line in stream:
            handler(line)
    finally:
        stream.close()
