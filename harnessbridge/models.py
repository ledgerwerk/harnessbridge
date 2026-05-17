from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Literal, TypedDict, cast

from harnessbridge.events import (
    NormalizedEvent,
    OrchestrationCategory,
    OrchestrationEvent,
    normalize_event,
)
from harnessbridge.slash_prompts import SlashPromptInvocation

CaptureStrategy = Literal["full", "tail", "off"]
CompletionMode = Literal["process_exit", "terminal_event", "hybrid"]
StructuredOutputMode = Literal["none", "json-lines", "json-object", "event-stream"]
SessionMode = Literal["harnessbridge", "native"]


class RunStatus(str, Enum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    TIMED_OUT = "timed_out"
    INTERRUPTED = "interrupted"
    TERMINATED = "terminated"
    LAUNCH_ERROR = "launch_error"


class RuntimeEventPayload(TypedDict, total=False):
    type: str
    event: str
    hookEventName: str
    message: str
    error: str
    content: str
    delta: str
    output: str
    text: str
    command: str
    cmd: str


@dataclass(slots=True)
class RunEvent:
    timestamp: datetime
    source: Literal["stdout", "stderr", "event"]
    raw_line: str | None
    event: RuntimeEventPayload | None


@dataclass(slots=True, frozen=True)
class TokenCost:
    input: float | None = None
    output: float | None = None
    cache_read: float | None = None
    cache_write: float | None = None
    total: float | None = None


@dataclass(slots=True, frozen=True)
class TokenUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    reasoning_tokens: int | None = None
    cache_read_tokens: int | None = None
    cache_write_tokens: int | None = None
    total_tokens: int | None = None
    cost: TokenCost | None = None

    @property
    def prompt_tokens(self) -> int | None:
        return self.input_tokens

    @property
    def completion_tokens(self) -> int | None:
        return self.output_tokens

    @property
    def cost_usd(self) -> float | None:
        if self.cost is None:
            return None
        return self.cost.total

    def to_prompt_completion_dict(self) -> dict[str, object]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "reasoning_tokens": self.reasoning_tokens,
            "cache_read_tokens": self.cache_read_tokens,
            "cache_write_tokens": self.cache_write_tokens,
            "total_tokens": self.total_tokens,
            "cost_usd": self.cost_usd,
            "prompt_tokens_reported": self.prompt_tokens is not None,
            "completion_tokens_reported": self.completion_tokens is not None,
        }

    def to_dict(self) -> dict[str, object]:
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "reasoning_tokens": self.reasoning_tokens,
            "cache_read_tokens": self.cache_read_tokens,
            "cache_write_tokens": self.cache_write_tokens,
            "total_tokens": self.total_tokens,
            "cost_usd": self.cost_usd,
        }


@dataclass(slots=True, frozen=True)
class AssistantFrame:
    source_event_type: str
    text: str
    is_partial: bool
    is_final: bool
    timestamp: datetime | None = None


@dataclass(slots=True, frozen=True)
class SessionCleanup:
    requested: bool
    mode: SessionMode
    performed: bool
    deleted: bool
    warning: str | None = None


@dataclass(slots=True, frozen=True)
class HarnessbridgeSessionRef:
    id: str
    path: str
    index_path: str | None = None


@dataclass(slots=True)
class RunStreamItem:
    timestamp: datetime
    kind: Literal["stdout", "stderr", "event", "state", "result"]
    text: str | None = None
    raw_line: str | None = None
    event: RuntimeEventPayload | None = None
    state: str | None = None
    result: RunResult | None = None

    @property
    def normalized_event(self) -> NormalizedEvent | None:
        if self.kind != "event":
            return None
        return normalize_event(
            cast(dict[str, object] | None, self.event),
            timestamp=self.timestamp,
            source="event",
        )

    @property
    def orchestration_event(self) -> OrchestrationEvent | None:
        """Return a provider-agnostic :class:`~harnessbridge.events.OrchestrationEvent`.

        Maps stream item ``kind`` and ``normalized_event`` to a stable
        :attr:`~harnessbridge.events.OrchestrationEvent.category` so that
        orchestrators can branch on category instead of raw payloads.
        Returns ``None`` for ``kind="result"`` items.
        """
        if self.kind == "result":
            return None
        if self.kind == "stdout":
            return OrchestrationEvent(category="stdout", text=self.text)
        if self.kind == "stderr":
            return OrchestrationEvent(category="stderr", text=self.text)
        if self.kind == "state":
            return OrchestrationEvent(category="state", label=self.state)
        # kind == "event"
        ev = self.normalized_event
        if ev is None:
            raw = cast(dict[str, object] | None, self.event)
            return OrchestrationEvent(category="state", raw_payload=raw)
        return _orchestration_event_from_normalized(ev)


@dataclass(slots=True)
class RunResult:
    harness: str
    status: RunStatus
    prompt: str
    cwd: str | None
    command: list[str]
    returncode: int | None
    pid: int | None
    started_at: datetime
    finished_at: datetime
    duration_seconds: float
    completion_method: str | None
    stdout: str | None
    stderr: str | None
    done_file: str | None
    final_message: str | None = None
    session_id: str | None = None
    session_title: str | None = None
    session_cleanup: SessionCleanup | None = None
    provider_metadata: dict[str, object] | None = None
    metadata: dict[str, object] | None = None
    terminal_event: RuntimeEventPayload | None = None
    assistant_frames: list[AssistantFrame] | None = None
    usage: TokenUsage | None = None
    usage_raw: dict[str, object] | None = None
    usage_source: str | None = None
    events: list[RunEvent] | None = None
    event_count: int | None = None
    stdout_bytes: int | None = None
    stderr_bytes: int | None = None
    runtime_warnings: list[str] | None = None
    stdout_truncated: bool = False
    stderr_truncated: bool = False
    capture_strategy: CaptureStrategy | None = None
    structured_output: bool = False
    resolved_model: str | None = None
    resolved_agent_name: str | None = None
    resolved_variant: str | None = None
    resolved_session_mode: SessionMode | None = None
    resolved_prompt_template_file: str | None = None
    resolved_config_files: list[str] | None = None
    resolved_primary_config_root: str | None = None
    resolved_value_sources: dict[str, dict[str, str | None]] | None = None
    prompt_hash: str | None = None
    prompt_preview: str | None = None
    output_preview: str | None = None
    prompt_after_template: str | None = None
    prompt_after_slash_prompt_expansion: str | None = None
    slash_prompt_invocations: tuple[SlashPromptInvocation, ...] = ()
    command_display: str | None = None
    env_keys_applied: list[str] | None = None
    final_message_path_used: bool = False
    stdout_transcript_path: str | None = None
    stderr_transcript_path: str | None = None
    event_transcript_path: str | None = None
    read_roots: list[str] | None = None
    write_roots: list[str] | None = None
    harnessbridge_session: HarnessbridgeSessionRef | None = None

    @property
    def ok(self) -> bool:
        return self.status == RunStatus.SUCCEEDED

    @property
    def best_text(self) -> str | None:
        if self.final_message:
            return self.final_message
        frame_text = _best_assistant_frame_text(self.assistant_frames)
        if frame_text is not None:
            return frame_text
        if self.stdout:
            return self.stdout
        normalized_terminal_event = self.normalized_terminal_event
        if (
            normalized_terminal_event is not None
            and normalized_terminal_event.display_text is not None
        ):
            return normalized_terminal_event.display_text
        stderr_tail = _last_nonempty_text(self.stderr)
        if stderr_tail is not None:
            return stderr_tail
        return _last_nonempty_text(self.stdout)

    @property
    def summary_line(self) -> str:
        completion_method = self.completion_method or "unknown"
        return (
            f"{self.harness}  {self.status.value}  "
            f"{self.duration_seconds:.1f}s  via {completion_method}"
        )

    @property
    def failure_message(self) -> str | None:
        if self.ok:
            return None
        if self.best_text is not None:
            return f"{self.summary_line}: {self.best_text.rstrip()}"
        return self.summary_line

    @property
    def normalized_terminal_event(self) -> NormalizedEvent | None:
        return normalize_event(
            cast(dict[str, object] | None, self.terminal_event),
            source="event",
        )

    @property
    def normalized_events(self) -> list[NormalizedEvent]:
        if not self.events:
            return []
        normalized: list[NormalizedEvent] = []
        for event in self.events:
            item = normalize_event(
                cast(dict[str, object] | None, event.event),
                timestamp=event.timestamp,
                source=event.source,
            )
            if item is not None:
                normalized.append(item)
        return normalized

    def to_dict(self) -> dict[str, object]:
        from harnessbridge.utils import result_to_dict

        return result_to_dict(self)

    def to_json(self, *, indent: int | None = None, sort_keys: bool = False) -> str:
        return json.dumps(self.to_dict(), indent=indent, sort_keys=sort_keys)

    def to_orchestrator_dict(self) -> dict[str, object]:
        """Return a stable, redaction-safe subset of RunResult suitable for
        orchestrators to persist.  Excludes stdout/stderr/events/argv."""
        hbs = self.harnessbridge_session
        return {
            "harness": self.harness,
            "status": self.status.value,
            "returncode": self.returncode,
            "duration_seconds": self.duration_seconds,
            "session_id": self.session_id,
            "session_title": self.session_title,
            "harnessbridge_session": (
                {"id": hbs.id, "path": hbs.path} if hbs is not None else None
            ),
            "resolved_model": self.resolved_model,
            "resolved_agent_name": self.resolved_agent_name,
            "resolved_variant": self.resolved_variant,
            "resolved_session_mode": self.resolved_session_mode,
            "usage": self.usage.to_dict() if self.usage is not None else None,
            "usage_source": self.usage_source,
            "resolved_config_files": self.resolved_config_files,
            "resolved_primary_config_root": self.resolved_primary_config_root,
            "resolved_value_sources": self.resolved_value_sources,
            "runtime_warnings": self.runtime_warnings,
            "stdout_truncated": self.stdout_truncated,
            "stderr_truncated": self.stderr_truncated,
            "command_display": self.command_display,
            "stdout_transcript_path": self.stdout_transcript_path,
            "stderr_transcript_path": self.stderr_transcript_path,
            "event_transcript_path": self.event_transcript_path,
            "read_roots": self.read_roots,
            "write_roots": self.write_roots,
        }

    def raise_for_status(self) -> RunResult:
        if self.ok:
            return self
        from harnessbridge.errors import HarnessError

        message = self.failure_message or self.summary_line
        raise HarnessError(message)


@dataclass(slots=True)
class PreviewResult:
    harness_name: str
    resolved_model: str | None
    resolved_agent_name: str | None
    resolved_variant: str | None
    resolved_session_mode: SessionMode
    run_cwd: str | None
    resolved_done_file: str | None
    resolved_prompt_template_file: str | None
    session_title: str | None
    structured_output: bool
    final_message_path: str | None
    command: list[str]
    command_display: str
    discovered_config_files: list[str]
    primary_config_root: str | None
    value_sources: dict[str, dict[str, str | None]]
    harness_config_env: dict[str, str]
    provider_env: dict[str, str]
    env_keys_applied: list[str] | None
    provider_settings: dict[str, object] | None
    provider_metadata: dict[str, object] | None
    harness_capabilities: HarnessCapabilities
    original_prompt: str
    final_prompt: str
    prompt_hash: str
    prompt_preview: str | None
    original_chars: int
    final_chars: int
    templated: bool
    done_file_suffix_injected: bool
    prompt_arguments: tuple[str, ...] = ()
    prompt_tokens_estimated: int | None = None
    prompt_after_template: str | None = None
    prompt_after_slash_prompt_expansion: str | None = None
    slash_prompt_invocations: tuple[SlashPromptInvocation, ...] = ()
    read_roots: list[str] | None = None
    write_roots: list[str] | None = None

    @property
    def summary_line(self) -> str:
        descriptor = (
            self.harness_name
            if not self.resolved_model
            else f"{self.harness_name}/{self.resolved_model}"
        )
        return f"PREVIEW  {descriptor}"

    def to_dict(self) -> dict[str, object]:
        from harnessbridge.utils import preview_to_dict

        return preview_to_dict(self)

    def to_json(self, *, indent: int | None = None, sort_keys: bool = False) -> str:
        return json.dumps(self.to_dict(), indent=indent, sort_keys=sort_keys)


@dataclass(slots=True, frozen=True)
class HarnessCapabilities:
    supports_native_completion: bool
    supports_structured_output: bool
    default_structured_output: bool
    supports_final_message_file: bool
    completion_mode: CompletionMode
    supports_usage: bool = False
    supports_live_events: bool = False
    supports_sessions: bool = False
    structured_output_mode: StructuredOutputMode = "none"


def _last_nonempty_text(text: str | None) -> str | None:
    if not text:
        return None
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return None
    return "\n".join(lines[-3:])


def _best_assistant_frame_text(frames: list[AssistantFrame] | None) -> str | None:
    if not frames:
        return None
    for frame in reversed(frames):
        if frame.is_final and frame.text.strip():
            return frame.text
    for frame in reversed(frames):
        if frame.text.strip():
            return frame.text
    return None


_EVENT_NAME_CATEGORY_MAP: dict[str, str] = {
    # Pi / generic assistant events
    "assistant": "assistant_delta",
    "assistant_delta": "assistant_delta",
    "assistant_message": "assistant_final",
    "final_message": "assistant_final",
    "message": "assistant_delta",
    # Tool events
    "tool_call": "tool_started",
    "tool_call_result": "tool_finished",
    "tool_start": "tool_started",
    "tool_end": "tool_finished",
    "tool_result": "tool_finished",
    # Command events
    "command": "command_started",
    "command_start": "command_started",
    "command_end": "command_finished",
    "exec": "command_started",
    "exec_result": "command_finished",
    # Approval events
    "approval_request": "approval_requested",
    "approvalRequest": "approval_requested",
    # Session events
    "session": "session_started",
    # Usage events
    "usage": "usage_updated",
    "usage_update": "usage_updated",
    # Error events
    "error": "error",
}


def _orchestration_event_from_normalized(ev: NormalizedEvent) -> OrchestrationEvent:
    name = (ev.name or "").lower()
    category: str = _EVENT_NAME_CATEGORY_MAP.get(name) or (
        "error" if ev.severity == "error" else "state"
    )
    tool_name: str | None = None
    command: str | None = None
    if ev.raw_payload:
        tool_name_raw = (
            ev.raw_payload.get("tool")
            or ev.raw_payload.get("tool_name")
            or ev.raw_payload.get("toolName")
        )
        if isinstance(tool_name_raw, str):
            tool_name = tool_name_raw
        cmd_raw = ev.raw_payload.get("command") or ev.raw_payload.get("cmd")
        if isinstance(cmd_raw, str):
            command = cmd_raw
        elif isinstance(cmd_raw, list) and cmd_raw:
            command = str(cmd_raw[0])
    return OrchestrationEvent(
        category=cast("OrchestrationCategory", category),
        label=ev.name,
        text=ev.display_text,
        command=command,
        tool_name=tool_name,
        raw_payload=ev.raw_payload,
    )
