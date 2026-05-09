from __future__ import annotations

import json
from pathlib import Path

from harnessbridge.rendering.live_events import (
    apply_live_event,
    new_live_presentation_state,
    normalize_live_event,
)

OPENCODE_FIXTURE = Path(__file__).parent / "fixtures" / "opencode_session_events.jsonl"


def _load_opencode_events() -> list[dict[str, object]]:
    lines = OPENCODE_FIXTURE.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def test_step_finish_is_assistant_message_completed() -> None:
    event = {
        "type": "step_finish",
        "timestamp": 1000000000100,
        "part": {"type": "step-finish"},
    }
    normalized = normalize_live_event(event, harness="opencode")
    assert normalized is not None
    assert normalized.kind == "assistant_message_completed"


def test_tool_use_with_completed_status_is_command_completed() -> None:
    event = {
        "type": "tool_use",
        "timestamp": 1000000000500,
        "part": {
            "type": "tool",
            "tool": "bash",
            "state": {
                "status": "completed",
                "input": {"command": "pytest -q"},
                "output": "10 passed",
            },
        },
    }
    normalized = normalize_live_event(event, harness="opencode")
    assert normalized is not None
    assert normalized.kind == "command_completed"
    assert normalized.command is not None


def test_step_start_is_step_started() -> None:
    event = {
        "type": "step_start",
        "timestamp": 1000000000000,
        "part": {"type": "step-start"},
    }
    normalized = normalize_live_event(event, harness="opencode")
    assert normalized is not None
    assert normalized.kind in {"step_started", "assistant_message_started"}


def test_opencode_text_is_assistant_message_delta() -> None:
    event = {
        "type": "text",
        "timestamp": 1000000000010,
        "part": {"type": "text", "text": "Running tests now."},
    }
    normalized = normalize_live_event(event, harness="opencode")
    assert normalized is not None
    assert normalized.kind == "assistant_message_delta"
    assert "Running tests" in (normalized.text or "")


def test_fixture_live_pipeline_final_state() -> None:
    events = _load_opencode_events()
    state = new_live_presentation_state(harness="opencode", model=None)

    for evt in events:
        norm = normalize_live_event(evt, harness="opencode")
        if norm is not None:
            apply_live_event(state, norm)

    assert state.last_assistant_text is not None
    assert "327 passed" in (state.last_assistant_text or "")
    assert state.completed_steps is not None
    assert len(state.completed_steps) > 0
