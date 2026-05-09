from __future__ import annotations

import json
from typing import cast

from harnessbridge.events import event_name as _event_name
from harnessbridge.events import extract_event_text
from harnessbridge.models import RunEvent, RunResult, RunStatus, RuntimeEventPayload


def event_name(event: RuntimeEventPayload | None) -> str | None:
    return _event_name(cast(dict[str, object] | None, event))


def event_matches_filter(
    event: RuntimeEventPayload | None,
    event_filter: frozenset[str] | None,
) -> bool:
    if event_filter is None:
        return True
    name = event_name(event)
    return name in event_filter if name is not None else False


def render_event_json(event: RuntimeEventPayload) -> str:
    return json.dumps(event, sort_keys=True)


def iter_filtered_events(
    events: list[RunEvent] | None,
    *,
    event_filter: frozenset[str] | None,
) -> list[RuntimeEventPayload]:
    if not events:
        return []
    return [
        event.event
        for event in events
        if event.source == "event"
        and event.event is not None
        and event_matches_filter(event.event, event_filter)
    ]


def find_event_text(
    value: object,
    *,
    preferred_keys: set[str],
    allow_plain_string: bool = False,
) -> str | None:
    return extract_event_text(
        value,
        preferred_keys=preferred_keys,
        allow_plain_string=allow_plain_string,
    )


def summarize_result_events(result: RunResult) -> dict[str, object]:
    events = iter_filtered_events(result.events, event_filter=None)
    tool_invocations = sum(
        1
        for event in events
        if find_event_text(event, preferred_keys={"command", "cmd"}) is not None
    )
    names = {
        name
        for name in (
            event_name(event) for event in events + [result.terminal_event or {}]
        )
        if name is not None
    }
    return {
        "tool_invocations": tool_invocations,
        "compaction_occurred": "session.compacted" in names,
        "session_completed": "session.completed" in names,
        "stderr_seen": bool(result.stderr and result.stderr.strip())
        or bool(result.stderr_bytes),
    }


def describe_stop_reason(result: RunResult) -> str:
    status = result.status
    completion = result.completion_method or ""
    if status == RunStatus.TIMED_OUT:
        return "timed out"
    if status == RunStatus.INTERRUPTED:
        return "interrupted"
    if status == RunStatus.TERMINATED:
        return "terminated"
    if status == RunStatus.LAUNCH_ERROR:
        return "launch failed"
    if completion.startswith("terminal_event"):
        return "terminal event observed"
    if completion.startswith("done_file"):
        return "done file observed"
    if status == RunStatus.SUCCEEDED and completion == "process_exit":
        return "completed normally"
    if status == RunStatus.SUCCEEDED:
        return "completed"
    if status == RunStatus.FAILED and completion == "process_exit":
        return "process exited with failure"
    if status == RunStatus.FAILED:
        return "completed with failure"
    raise AssertionError(f"Unhandled run status: {status}")
