from __future__ import annotations

import json
from pathlib import Path

from harnessbridge.rendering.live_events import (
    apply_live_event,
    new_live_presentation_state,
    normalize_live_event,
)

COPILOT_FIXTURE = Path(__file__).parent / "fixtures" / "copilot_session_events.jsonl"


def _load_copilot_events() -> list[dict[str, object]]:
    lines = COPILOT_FIXTURE.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def test_assistant_turn_start_is_assistant_message_started() -> None:
    event = {
        "type": "assistant.turn_start",
        "data": {"turnId": "0"},
    }
    normalized = normalize_live_event(event, harness="copilot")
    assert normalized is not None
    assert normalized.kind == "assistant_message_started"


def test_assistant_turn_end_is_assistant_message_completed() -> None:
    event = {
        "type": "assistant.turn_end",
        "data": {"turnId": "0"},
    }
    normalized = normalize_live_event(event, harness="copilot")
    assert normalized is not None
    assert normalized.kind == "assistant_message_completed"


def test_assistant_message_delta_is_delta() -> None:
    event = {
        "type": "assistant.message_delta",
        "data": {"messageId": "m1", "deltaContent": "Running pytest"},
    }
    normalized = normalize_live_event(event, harness="copilot")
    assert normalized is not None
    assert normalized.kind == "assistant_message_delta"
    assert "Running pytest" in (normalized.text or "")


def test_assistant_message_delta_empty_is_none() -> None:
    event = {
        "type": "assistant.message_delta",
        "data": {"messageId": "m1", "deltaContent": "  "},
    }
    normalized = normalize_live_event(event, harness="copilot")
    assert normalized is None


def test_result_is_terminal() -> None:
    event = {
        "type": "result",
        "timestamp": "2026-01-01T00:00:08.000Z",
        "sessionId": "sess-001",
        "exitCode": 0,
        "usage": {"premiumRequests": 0},
    }
    normalized = normalize_live_event(event, harness="copilot")
    assert normalized is not None
    assert normalized.kind == "terminal"
    assert normalized.status == "completed"


def test_result_nonzero_exit_is_failed() -> None:
    event = {
        "type": "result",
        "timestamp": "2026-01-01T00:00:08.000Z",
        "sessionId": "sess-001",
        "exitCode": 1,
        "usage": {},
    }
    normalized = normalize_live_event(event, harness="copilot")
    assert normalized is not None
    assert normalized.kind == "terminal"
    assert normalized.status == "failed"


def test_tool_execution_start_with_command() -> None:
    event = {
        "type": "tool.execution_start",
        "data": {
            "toolCallId": "c1",
            "toolName": "bash",
            "arguments": {"command": "pytest -q"},
        },
    }
    normalized = normalize_live_event(event, harness="copilot")
    assert normalized is not None
    assert normalized.kind == "command_started"
    assert normalized.command == "pytest -q"


def test_tool_execution_start_without_command() -> None:
    event = {
        "type": "tool.execution_start",
        "data": {
            "toolCallId": "c2",
            "toolName": "report_intent",
            "arguments": {"intent": "Running tests"},
        },
    }
    normalized = normalize_live_event(event, harness="copilot")
    assert normalized is not None
    assert normalized.kind == "tool_started"
    assert "report_intent" in (normalized.text or "")


def test_tool_execution_partial_result() -> None:
    event = {
        "type": "tool.execution_partial_result",
        "data": {"toolCallId": "c3", "partialOutput": "... 50 passed"},
    }
    normalized = normalize_live_event(event, harness="copilot")
    assert normalized is not None
    assert normalized.kind == "tool_progress"
    assert "50 passed" in (normalized.text or "")


def test_tool_execution_complete() -> None:
    event = {
        "type": "tool.execution_complete",
        "data": {
            "toolCallId": "c4",
            "success": True,
            "result": {"content": "327 passed in 6.07s"},
        },
    }
    normalized = normalize_live_event(event, harness="copilot")
    assert normalized is not None
    assert normalized.kind == "tool_completed"
    assert "327 passed" in (normalized.text or "")


def test_user_message_is_none() -> None:
    event = {
        "type": "user.message",
        "data": {"content": "run pytest"},
    }
    normalized = normalize_live_event(event, harness="copilot")
    assert normalized is None


def test_assistant_message_with_bash_tool() -> None:
    event = {
        "type": "assistant.message",
        "data": {
            "messageId": "m2",
            "content": "Running tests.",
            "toolRequests": [
                {
                    "name": "bash",
                    "arguments": {"command": "pytest -q"},
                    "type": "function",
                }
            ],
        },
    }
    normalized = normalize_live_event(event, harness="copilot")
    assert normalized is not None
    assert normalized.kind == "command_started"
    assert normalized.command == "pytest -q"


def test_assistant_message_without_tools() -> None:
    event = {
        "type": "assistant.message",
        "data": {
            "messageId": "m3",
            "content": "Summary: All tests passed.",
            "toolRequests": [],
        },
    }
    normalized = normalize_live_event(event, harness="copilot")
    assert normalized is not None
    assert normalized.kind == "assistant_message_completed"
    assert "All tests passed" in (normalized.text or "")


def test_fixture_live_pipeline_final_state() -> None:
    events = _load_copilot_events()
    state = new_live_presentation_state(harness="copilot", model=None)

    for evt in events:
        norm = normalize_live_event(evt, harness="copilot")
        if norm is not None:
            apply_live_event(state, norm)

    assert state.status == "completed"
    assert state.last_assistant_text is not None
    assert "All tests passed" in state.last_assistant_text
    assert state.completed_steps
    assert any(
        "327 passed" in step or "pytest" in step for step in state.completed_steps
    )


def test_fixture_pipeline_terminal() -> None:
    events = _load_copilot_events()
    terminal_events = []
    for evt in events:
        norm = normalize_live_event(evt, harness="copilot")
        if norm is not None and norm.kind == "terminal":
            terminal_events.append(norm)
    assert len(terminal_events) == 1
    assert terminal_events[0].status == "completed"
