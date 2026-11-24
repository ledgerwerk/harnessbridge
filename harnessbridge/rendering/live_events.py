from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal, cast

from harnessbridge.events import event_name as _event_name
from harnessbridge.events import extract_event_text
from harnessbridge.models import AssistantFrame, RuntimeEventPayload, TokenUsage
from harnessbridge.plugins.registry import iter_plugins

LiveEventKind = Literal[
    "session_started",
    "session_updated",
    "assistant_message_started",
    "assistant_message_delta",
    "assistant_message_completed",
    "tool_started",
    "tool_progress",
    "tool_completed",
    "command_started",
    "command_completed",
    "step_started",
    "step_completed",
    "warning",
    "terminal",
]


@dataclass(slots=True, frozen=True)
class LiveEvent:
    timestamp: datetime
    kind: LiveEventKind
    event_name: str | None = None
    text: str | None = None
    status: str | None = None
    session_id: str | None = None
    session_title: str | None = None
    command: str | None = None
    assistant_frame: AssistantFrame | None = None
    usage: TokenUsage | None = None
    usage_source: str | None = None
    metadata: dict[str, object] | None = None


@dataclass(slots=True)
class LivePresentationState:
    harness: str | None
    model: str | None
    status: str = "running"
    session_id: str | None = None
    session_title: str | None = None
    active_step: str | None = None
    active_tool: str | None = None
    active_command: str | None = None
    assistant_partial_text: str | None = None
    last_assistant_text: str | None = None
    latest_usage: TokenUsage | None = None
    usage_source: str | None = None
    latest_tool_activity: str | None = None
    recent_messages: list[str] = field(default_factory=list)
    recent_output: list[str] = field(default_factory=list)
    completed_steps: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    event_count: int = 0


def new_live_presentation_state(
    *,
    harness: str | None,
    model: str | None,
) -> LivePresentationState:
    return LivePresentationState(harness=harness, model=model)


def has_provider_live_events(
    event: RuntimeEventPayload,
    *,
    harness: str | None,
) -> bool:
    payload = cast_event_payload(event)
    for plugin in iter_plugins():
        if plugin.events is None:
            continue
        if harness is not None and plugin.name == harness:
            return True
        if harness is None and plugin.events.matches(payload):
            return True
    return False


def _provider_string(
    payload: Mapping[str, object], key: str
) -> str | None:
    value = payload.get(key)
    return value if isinstance(value, str) else None


def _normalize_provider_live_event(
    event: RuntimeEventPayload,
    payload: dict[str, object],
    *,
    timestamp: datetime,
    harness: str | None,
) -> tuple[bool, LiveEvent | None]:
    for plugin in iter_plugins():
        hook = plugin.events
        if hook is None or (harness is not None and plugin.name != harness):
            continue
        if harness is None and not hook.matches(payload):
            continue
        normalized = hook.normalize_live_event(payload)
        if normalized is None:
            return True, None
        kind = normalized.get("kind")
        if not isinstance(kind, str):
            return True, None
        event_name = _provider_string(normalized, "event_name")
        text = _provider_string(normalized, "text")
        status = _provider_string(normalized, "status")
        session_id = _provider_string(normalized, "session_id")
        session_title = _provider_string(normalized, "session_title")
        command = _provider_string(normalized, "command")
        assistant_frame = normalized.get("assistant_frame")
        if not isinstance(assistant_frame, AssistantFrame):
            assistant_frame = None
        usage = normalized.get("usage")
        if not isinstance(usage, TokenUsage):
            usage = None
        usage_source = _provider_string(normalized, "usage_source")
        return True, LiveEvent(
            timestamp=timestamp,
            kind=cast(LiveEventKind, kind),
            event_name=event_name,
            text=text,
            status=status,
            session_id=session_id,
            session_title=session_title,
            command=command,
            assistant_frame=assistant_frame,
            usage=usage,
            usage_source=usage_source,
            metadata={"raw_event": event},
        )
    return False, None


def normalize_live_event(
    event: RuntimeEventPayload,
    *,
    timestamp: datetime | None = None,
    harness: str | None = None,
) -> LiveEvent | None:
    now = timestamp or datetime.now(timezone.utc)
    payload = cast_event_payload(event)
    matched_provider, provider_event = _normalize_provider_live_event(
        event,
        payload,
        timestamp=now,
        harness=harness,
    )
    if matched_provider:
        return provider_event
    if harness == "copilot" or _looks_like_copilot_event(event):
        return _normalize_copilot_event(event, timestamp=now)
    name = _event_name(cast_event_payload(event))
    lowered = name.lower() if isinstance(name, str) else ""
    command = extract_event_text(event, preferred_keys={"command", "cmd"})
    text = _clean_text(
        extract_event_text(
            event,
            preferred_keys={
                "message",
                "content",
                "delta",
                "text",
                "output",
                "error",
            },
        )
    )
    session_id = _find_nested_string(
        event,
        keys=("session_id", "sessionId", "id"),
        prefixes=("ses_", "session-", "copilot-", "pi_"),
    )
    session_title = _clean_text(
        _find_nested_string(event, keys=("session_title", "sessionTitle", "title"))
    )
    if command is not None:
        tool_completed = _tool_has_completed_status(event)
        command_kind: LiveEventKind = (
            "command_completed"
            if _is_completion_event(lowered) or tool_completed
            else "command_started"
        )
        return LiveEvent(
            timestamp=now,
            kind=command_kind,
            event_name=name,
            text=f"$ {command}",
            command=command,
            metadata={"raw_event": event},
        )

    if _is_error_event(lowered, event):
        return LiveEvent(
            timestamp=now,
            kind="warning",
            event_name=name,
            text=text or name or "runtime warning",
            status="failed" if _is_completion_event(lowered) else None,
            session_id=session_id,
            session_title=session_title,
            metadata={"raw_event": event},
        )

    if lowered in {"session.created", "session"} or (
        lowered.startswith("session.") and (session_id or session_title)
    ):
        return LiveEvent(
            timestamp=now,
            kind="session_started",
            event_name=name,
            text=text,
            session_id=session_id,
            session_title=session_title,
            metadata={"raw_event": event},
        )

    if lowered.startswith("session.") and _is_completion_event(lowered):
        return LiveEvent(
            timestamp=now,
            kind="terminal",
            event_name=name,
            text=text or "session completed",
            status="completed",
            session_id=session_id,
            session_title=session_title,
            metadata={"raw_event": event},
        )

    if lowered.startswith("session."):
        return LiveEvent(
            timestamp=now,
            kind="session_updated",
            event_name=name,
            text=text,
            session_id=session_id,
            session_title=session_title,
            metadata={"raw_event": event},
        )

    if lowered in {"turn.started", "agent_start", "message_start"}:
        return LiveEvent(
            timestamp=now,
            kind="step_started",
            event_name=name,
            text=text or name or "step started",
            metadata={"raw_event": event},
        )

    if lowered in {"turn.completed", "agent_end", "turn_end", "sessionend"}:
        return LiveEvent(
            timestamp=now,
            kind="terminal",
            event_name=name,
            text=text or "completed",
            status="completed",
            metadata={"raw_event": event},
        )

    if "tool" in lowered:
        if _is_completion_event(lowered):
            return LiveEvent(
                timestamp=now,
                kind="tool_completed",
                event_name=name,
                text=text,
                metadata={"raw_event": event},
            )
        if _is_start_event(lowered):
            return LiveEvent(
                timestamp=now,
                kind="tool_started",
                event_name=name,
                text=text,
                metadata={"raw_event": event},
            )
        return LiveEvent(
            timestamp=now,
            kind="tool_progress",
            event_name=name,
            text=text,
            metadata={"raw_event": event},
        )

    if _is_completion_event(lowered) or lowered == "step_finish":
        return LiveEvent(
            timestamp=now,
            kind="assistant_message_completed",
            event_name=name,
            text=text,
            status="completed",
            metadata={"raw_event": event},
        )

    if _is_start_event(lowered):
        return LiveEvent(
            timestamp=now,
            kind="assistant_message_started",
            event_name=name,
            text=text,
            metadata={"raw_event": event},
        )

    if text is not None:
        return LiveEvent(
            timestamp=now,
            kind="assistant_message_delta",
            event_name=name,
            text=text,
            metadata={"raw_event": event},
        )

    if name is None:
        return None
    return LiveEvent(
        timestamp=now,
        kind="session_updated",
        event_name=name,
        text=name,
        metadata={"raw_event": event},
    )


def apply_live_event(  # noqa: C901
    state: LivePresentationState,
    event: LiveEvent,
    *,
    max_steps: int = 12,
    max_messages: int = 8,
    max_output_lines: int = 8,
    max_warnings: int = 8,
) -> None:
    state.event_count += 1
    if event.usage is not None:
        state.latest_usage = event.usage
        state.usage_source = event.usage_source
    if event.session_id is not None:
        state.session_id = event.session_id
    if event.session_title is not None:
        state.session_title = event.session_title
    if event.kind == "session_started":
        state.status = "running"
        return
    if event.kind == "session_updated":
        if event.text:
            _append_limited(state.recent_messages, event.text, limit=max_messages)
        return
    if event.kind == "assistant_message_started":
        if event.text:
            state.active_step = event.text
        return
    if event.kind == "assistant_message_delta":
        current_text = (
            event.assistant_frame.text if event.assistant_frame else event.text
        )
        if current_text:
            state.assistant_partial_text = current_text
            _append_limited(
                state.recent_messages,
                current_text,
                limit=max_messages,
                replace_if_prefix=_is_message_update(state, event),
            )
        return
    if event.kind == "assistant_message_completed":
        final_text = event.assistant_frame.text if event.assistant_frame else event.text
        if final_text is None and state.assistant_partial_text is not None:
            final_text = state.assistant_partial_text
        if final_text:
            state.assistant_partial_text = None
            state.last_assistant_text = final_text
            _append_limited(state.recent_messages, final_text, limit=max_messages)
        return
    if event.kind == "tool_started":
        state.active_tool = event.text or event.event_name or "tool running"
        state.latest_tool_activity = state.active_tool
        return
    if event.kind == "tool_progress":
        if event.text:
            state.latest_tool_activity = event.text
            _append_limited(state.recent_output, event.text, limit=max_output_lines)
        return
    if event.kind == "tool_completed":
        completed_tool = event.text or state.active_tool or event.event_name or "tool"
        _append_limited(state.completed_steps, completed_tool, limit=max_steps)
        state.active_tool = None
        state.latest_tool_activity = completed_tool
        return
    if event.kind == "command_started":
        state.active_command = event.command or event.text or "command"
        return
    if event.kind == "command_completed":
        completed_command = event.command or state.active_command or event.text
        if completed_command:
            _append_limited(state.completed_steps, completed_command, limit=max_steps)
        state.active_command = None
        return
    if event.kind == "step_started":
        state.active_step = event.text or event.event_name or "step started"
        return
    if event.kind == "step_completed":
        if event.text:
            _append_limited(state.completed_steps, event.text, limit=max_steps)
        state.active_step = None
        return
    if event.kind == "warning":
        _append_limited(
            state.warnings,
            event.text or event.event_name or "runtime warning",
            limit=max_warnings,
        )
        if event.status == "failed":
            state.status = "failed"
        return
    if event.kind == "terminal":
        terminal_label = event.text or event.event_name or "completed"
        _append_limited(state.completed_steps, terminal_label, limit=max_steps)
        state.active_step = None
        state.active_tool = None
        state.active_command = None
        state.status = event.status or (
            "failed" if _is_error_text(terminal_label) else "completed"
        )


def apply_stdout_line(
    state: LivePresentationState,
    line: str,
    *,
    limit: int = 8,
) -> None:
    text = _clean_text(line)
    if text is None:
        return
    _append_limited(state.recent_output, text, limit=limit)


def apply_stderr_line(
    state: LivePresentationState,
    line: str,
    *,
    limit: int = 8,
) -> None:
    text = _clean_text(line)
    if text is None:
        return
    _append_limited(state.warnings, text, limit=limit)


def apply_runtime_state(
    state: LivePresentationState,
    runtime_state: str,
) -> None:
    lowered = runtime_state.strip().lower()
    if not lowered:
        return
    if lowered in {"starting", "running", "terminal_event_seen", "stopping"}:
        state.status = "running"
        return
    if lowered == "finished" and state.status == "running":
        state.status = "completed"


def format_live_event_line(event: RuntimeEventPayload) -> str | None:
    normalized = normalize_live_event(event)
    if normalized is None:
        return None
    label = normalized.event_name or normalized.kind
    if normalized.text:
        return f"[{label}] {normalized.text}"
    return f"[{label}]"


def cast_event_payload(event: RuntimeEventPayload) -> dict[str, object]:
    return dict(event)


def _append_limited(
    items: list[str],
    value: str,
    *,
    limit: int,
    replace_if_prefix: bool = False,
) -> None:
    normalized = _clean_text(value)
    if normalized is None:
        return
    if items and items[-1] == normalized:
        return
    if replace_if_prefix and items and normalized.startswith(items[-1]):
        items[-1] = normalized
        return
    if replace_if_prefix and items and items[-1].startswith(normalized):
        return
    items.append(normalized)
    if len(items) > limit:
        del items[0 : len(items) - limit]


def _is_message_update(state: LivePresentationState, event: LiveEvent) -> bool:
    return event.event_name == "message_update"


def _is_start_event(lowered: str) -> bool:
    return any(token in lowered for token in ("start", "started", "begin", "queued"))


def _is_completion_event(lowered: str) -> bool:
    return any(
        token in lowered
        for token in ("complete", "completed", "end", "finished", "done", "exit")
    )


def _is_error_event(lowered: str, event: RuntimeEventPayload) -> bool:
    if "error" in lowered or "fail" in lowered:
        return True
    return extract_event_text(event.get("error"), preferred_keys={"error"}) is not None


def _is_error_text(text: str) -> bool:
    lowered = text.lower()
    return "error" in lowered or "fail" in lowered


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.split())
    return cleaned if cleaned else None


def _find_nested_string(
    value: object,
    *,
    keys: tuple[str, ...],
    prefixes: tuple[str, ...] | None = None,
) -> str | None:
    if isinstance(value, list):
        for item in value:
            found = _find_nested_string(item, keys=keys, prefixes=prefixes)
            if found is not None:
                return found
        return None
    if isinstance(value, dict):
        for key in keys:
            candidate = value.get(key)
            if isinstance(candidate, str) and (
                prefixes is None or candidate.startswith(prefixes)
            ):
                return candidate
        for nested in value.values():
            found = _find_nested_string(nested, keys=keys, prefixes=prefixes)
            if found is not None:
                return found
    return None


_COPILOT_EVENT_TYPES = frozenset(
    {
        "user.message",
        "assistant.turn_start",
        "assistant.turn_end",
        "assistant.message_delta",
        "assistant.message",
        "assistant.reasoning",
        "tool.execution_start",
        "tool.execution_partial_result",
        "tool.execution_complete",
        "result",
    }
)


def _looks_like_copilot_event(event: RuntimeEventPayload) -> bool:
    event_type = event.get("type")
    if not isinstance(event_type, str):
        return False
    return event_type in _COPILOT_EVENT_TYPES


def _normalize_copilot_event(  # noqa: C901
    event: RuntimeEventPayload,
    *,
    timestamp: datetime,
) -> LiveEvent | None:
    event_type = event.get("type")
    if not isinstance(event_type, str):
        return None
    data = event.get("data")
    if not isinstance(data, dict):
        data = {}
    name = event_type

    if event_type == "result":
        exit_code = event.get("exitCode")
        session_id = event.get("sessionId")
        if isinstance(session_id, str):
            pass
        else:
            session_id = None
        status = "completed" if exit_code == 0 else "failed"
        return LiveEvent(
            timestamp=timestamp,
            kind="terminal",
            event_name=name,
            text=(
                f"completed (exit code {exit_code})"
                if isinstance(exit_code, int)
                else "completed"
            ),
            status=status,
            session_id=session_id,
            metadata={"raw_event": event},
        )

    if event_type == "assistant.turn_start":
        return LiveEvent(
            timestamp=timestamp,
            kind="assistant_message_started",
            event_name=name,
            metadata={"raw_event": event},
        )

    if event_type == "assistant.turn_end":
        return LiveEvent(
            timestamp=timestamp,
            kind="assistant_message_completed",
            event_name=name,
            status="completed",
            metadata={"raw_event": event},
        )

    if event_type == "assistant.message_delta":
        delta_content = data.get("deltaContent")
        if not isinstance(delta_content, str):
            return None
        text = _clean_text(delta_content)
        if text is None:
            return None
        return LiveEvent(
            timestamp=timestamp,
            kind="assistant_message_delta",
            event_name=name,
            text=text,
            metadata={"raw_event": event},
        )

    if event_type == "assistant.message":
        content = data.get("content")
        text = _clean_text(content) if isinstance(content, str) else None
        tool_requests = data.get("toolRequests")
        command = _copilot_command_from_tool_requests(tool_requests)
        if command is not None:
            return LiveEvent(
                timestamp=timestamp,
                kind="command_started",
                event_name=name,
                text=f"$ {command}",
                command=command,
                metadata={"raw_event": event},
            )
        if text is not None:
            return LiveEvent(
                timestamp=timestamp,
                kind="assistant_message_completed",
                event_name=name,
                text=text,
                metadata={"raw_event": event},
            )
        return None

    if event_type == "assistant.reasoning":
        return LiveEvent(
            timestamp=timestamp,
            kind="session_updated",
            event_name=name,
            metadata={"raw_event": event},
        )

    if event_type == "tool.execution_start":
        tool_name = data.get("toolName")
        arguments = data.get("arguments")
        command = None
        if isinstance(arguments, dict):
            cmd_candidate = arguments.get("command")
            if isinstance(cmd_candidate, str):
                command = _clean_text(cmd_candidate)
        if command is not None:
            return LiveEvent(
                timestamp=timestamp,
                kind="command_started",
                event_name=name,
                text=f"$ {command}",
                command=command,
                metadata={"raw_event": event},
            )
        tool_label = (
            f"tool: {tool_name}" if isinstance(tool_name, str) else "tool started"
        )
        return LiveEvent(
            timestamp=timestamp,
            kind="tool_started",
            event_name=name,
            text=tool_label,
            metadata={"raw_event": event},
        )

    if event_type == "tool.execution_partial_result":
        partial_output = data.get("partialOutput")
        if not isinstance(partial_output, str):
            return None
        text = _clean_text(partial_output)
        if text is None:
            return None
        return LiveEvent(
            timestamp=timestamp,
            kind="tool_progress",
            event_name=name,
            text=text,
            metadata={"raw_event": event},
        )

    if event_type == "tool.execution_complete":
        result_obj = data.get("result")
        result_text = None
        if isinstance(result_obj, dict):
            content = result_obj.get("content")
            if isinstance(content, str):
                result_text = _clean_text(content)
        if result_text is not None:
            return LiveEvent(
                timestamp=timestamp,
                kind="tool_completed",
                event_name=name,
                text=result_text,
                metadata={"raw_event": event},
            )
        return LiveEvent(
            timestamp=timestamp,
            kind="tool_completed",
            event_name=name,
            metadata={"raw_event": event},
        )

    if event_type == "user.message":
        return None

    return LiveEvent(
        timestamp=timestamp,
        kind="session_updated",
        event_name=name,
        metadata={"raw_event": event},
    )


def _copilot_command_from_tool_requests(tool_requests: object) -> str | None:
    if not isinstance(tool_requests, list):
        return None
    for req in tool_requests:
        if not isinstance(req, dict):
            continue
        name = req.get("name")
        if name != "bash":
            continue
        arguments = req.get("arguments")
        if not isinstance(arguments, dict):
            continue
        command = arguments.get("command")
        if isinstance(command, str):
            return _clean_text(command)
    return None


def _tool_has_completed_status(event: RuntimeEventPayload) -> bool:
    part = event.get("part")
    if not isinstance(part, dict):
        return False
    state = part.get("state")
    if not isinstance(state, dict):
        return False
    return state.get("status") == "completed"
