from __future__ import annotations

from harnessbridge.rendering.live_events import (
    apply_live_event,
    apply_runtime_state,
    format_live_event_line,
    new_live_presentation_state,
    normalize_live_event,
)


def test_normalize_live_event_maps_command_events() -> None:
    event = {"type": "tool.started", "command": "pytest tests/test_cli.py"}
    normalized = normalize_live_event(event)

    assert normalized is not None
    assert normalized.kind == "command_started"
    assert normalized.command == "pytest tests/test_cli.py"
    assert normalized.text == "$ pytest tests/test_cli.py"


def test_normalize_live_event_maps_session_created() -> None:
    event = {
        "type": "session.created",
        "session": {"id": "ses_123", "title": "rtd:123: fix tests"},
    }
    normalized = normalize_live_event(event)

    assert normalized is not None
    assert normalized.kind == "session_started"
    assert normalized.session_id == "ses_123"
    assert normalized.session_title == "rtd:123: fix tests"


def test_apply_live_event_tracks_terminal_state() -> None:
    state = new_live_presentation_state(harness="codex", model="gpt-5")
    started = normalize_live_event({"type": "turn.started", "message": "running tests"})
    completed = normalize_live_event({"type": "turn.completed", "message": "done"})
    assert started is not None
    assert completed is not None

    apply_live_event(state, started)
    apply_live_event(state, completed)
    apply_runtime_state(state, "finished")

    assert state.status == "completed"
    assert "done" in state.completed_steps[-1]


def test_format_live_event_line_includes_label_and_text() -> None:
    line = format_live_event_line(
        {"type": "turn.completed", "message": "done"},
    )
    assert line == "[turn.completed] done"


def test_pi_message_update_deltas_collapse_in_recent_messages() -> None:
    state = new_live_presentation_state(harness="pi", model="gpt-5-mini")
    first = normalize_live_event(
        {
            "type": "message_update",
            "message": {
                "role": "assistant",
                "content": [{"type": "text", "text": "pytest ran in 0"}],
            },
        }
    )
    second = normalize_live_event(
        {
            "type": "message_update",
            "message": {
                "role": "assistant",
                "content": [{"type": "text", "text": "pytest ran in 0.14s"}],
            },
        }
    )
    assert first is not None
    assert second is not None

    apply_live_event(state, first)
    apply_live_event(state, second)

    assert state.recent_messages == ["pytest ran in 0.14s"]


def test_non_pi_deltas_do_not_collapse_by_prefix() -> None:
    state = new_live_presentation_state(harness="opencode", model="gpt-5-mini")
    first = normalize_live_event({"type": "text", "text": "run"})
    second = normalize_live_event({"type": "text", "text": "run tests"})
    assert first is not None
    assert second is not None

    apply_live_event(state, first)
    apply_live_event(state, second)

    assert state.recent_messages == ["run", "run tests"]


def test_apply_live_event_tracks_pi_usage_updates() -> None:
    state = new_live_presentation_state(harness="pi", model="gpt-5-mini")
    event = normalize_live_event(
        {
            "type": "turn_end",
            "usage": {"input_tokens": 177, "output_tokens": 47},
        },
        harness="pi",
    )
    assert event is not None

    apply_live_event(state, event)

    assert state.latest_usage is not None
    assert state.latest_usage.total_tokens == 224
    assert state.usage_source == "turn_end"
