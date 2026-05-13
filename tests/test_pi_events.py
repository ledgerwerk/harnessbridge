from __future__ import annotations

import json
from pathlib import Path

from harnessbridge.adapters.pi_events import (
    extract_pi_assistant_frame,
    extract_pi_usage,
    normalize_pi_event,
)
from harnessbridge.rendering.live_events import (
    apply_live_event,
    new_live_presentation_state,
    normalize_live_event,
)

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "pi_session_events.jsonl"


def _load_fixture_events() -> list[dict[str, object]]:
    lines = FIXTURE_PATH.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def test_extract_pi_assistant_frame_from_partial_message_update() -> None:
    payload = {
        "type": "message_update",
        "assistantMessageEvent": {
            "type": "text_partial",
            "partial": {
                "role": "assistant",
                "content": [{"type": "text", "text": "pytest finished: 5 passed"}],
            },
        },
    }

    frame = extract_pi_assistant_frame(payload)

    assert frame is not None
    assert frame.is_partial is True
    assert frame.is_final is False
    assert frame.text == "pytest finished: 5 passed"


def test_extract_pi_assistant_frame_ignores_token_fragment_only_update() -> None:
    payload = {
        "type": "message_update",
        "assistantMessageEvent": {"type": "text_delta", "delta": "."},
    }

    frame = extract_pi_assistant_frame(payload)

    assert frame is None


def test_extract_pi_assistant_frame_from_message_end() -> None:
    payload = {
        "type": "message_end",
        "message": {
            "role": "assistant",
            "content": [{"type": "text", "text": "All tests passed."}],
        },
    }

    frame = extract_pi_assistant_frame(payload)

    assert frame is not None
    assert frame.is_partial is False
    assert frame.is_final is True
    assert frame.text == "All tests passed."


def test_extract_pi_assistant_frame_from_agent_end_messages() -> None:
    payload = {
        "type": "agent_end",
        "messages": [
            {"role": "user", "content": [{"type": "text", "text": "run tests"}]},
            {
                "role": "assistant",
                "content": [{"type": "text", "text": "All tests passed."}],
            },
        ],
    }

    frame = extract_pi_assistant_frame(payload)

    assert frame is not None
    assert frame.is_partial is False
    assert frame.is_final is True
    assert frame.text == "All tests passed."


def test_extract_pi_usage_from_terminal_payload() -> None:
    payload = {
        "type": "turn_end",
        "usage": {
            "input_tokens": 177,
            "output_tokens": 47,
            "cache_read_input_tokens": 4736,
        },
    }

    usage = extract_pi_usage(payload)

    assert usage is not None
    assert usage.input_tokens == 177
    assert usage.output_tokens == 47
    assert usage.cache_read_tokens == 4736
    assert usage.total_tokens == 4960


def test_normalize_pi_event_emits_usage_update_when_only_usage_is_present() -> None:
    payload = {
        "type": "turn_end",
        "usage": {"input_tokens": 10, "output_tokens": 5},
    }

    normalized = normalize_pi_event(payload)

    assert normalized is not None
    assert normalized.live_kind == "terminal"
    assert normalized.usage is not None
    assert normalized.usage_source == "turn_end"


def test_message_end_with_toolCall_content_does_not_leak_type_name() -> None:
    payload = {
        "type": "message_end",
        "message": {
            "role": "assistant",
            "content": [
                {"type": "thinking", "thinking": "some thought"},
                {
                    "type": "toolCall",
                    "id": "call_abc",
                    "name": "bash",
                    "arguments": {"command": "pytest -q"},
                },
            ],
        },
    }

    frame = extract_pi_assistant_frame(payload)

    assert frame is None


def test_message_end_user_role_is_not_assistant_completed() -> None:
    payload = {
        "type": "message_end",
        "message": {
            "role": "user",
            "content": [{"type": "text", "text": "run tests"}],
        },
    }

    normalized = normalize_pi_event(payload)

    assert normalized is not None
    assert normalized.live_kind != "assistant_message_completed"


def test_usage_short_form_keys_parsed() -> None:
    payload = {
        "type": "message_end",
        "message": {
            "role": "assistant",
            "content": [{"type": "text", "text": "done"}],
            "usage": {
                "input": 177,
                "output": 27,
                "cacheRead": 4736,
                "cacheWrite": 0,
                "totalTokens": 4940,
            },
        },
    }

    usage = extract_pi_usage(payload)

    assert usage is not None
    assert usage.input_tokens == 177
    assert usage.output_tokens == 27
    assert usage.cache_read_tokens == 4736
    assert usage.cache_write_tokens == 0
    assert usage.total_tokens == 4940


def test_extract_pi_usage_supports_nested_camel_case_and_numeric_strings() -> None:
    payload = {
        "type": "turn_end",
        "message": {
            "details": {
                "usage": {
                    "inputTokens": "177",
                    "outputTokens": 47.0,
                    "cacheReadInputTokens": "4,736",
                    "cacheCreationInputTokens": "4_000",
                }
            }
        },
    }

    usage = extract_pi_usage(payload)

    assert usage is not None
    assert usage.input_tokens == 177
    assert usage.output_tokens == 47
    assert usage.cache_read_tokens == 4736
    assert usage.cache_write_tokens == 4000
    assert usage.total_tokens == 8960


def test_extract_pi_usage_supports_prompt_and_completion_aliases() -> None:
    payload = {
        "type": "turn_end",
        "usage": {
            "prompt_tokens": 177,
            "completion_tokens": 47,
        },
    }

    usage = extract_pi_usage(payload)

    assert usage is not None
    assert usage.input_tokens == 177
    assert usage.output_tokens == 47
    assert usage.total_tokens == 224


def test_extract_pi_usage_ignores_negative_and_non_integral_values() -> None:
    assert extract_pi_usage({"type": "turn_end", "usage": {"input_tokens": -1}}) is None
    assert (
        extract_pi_usage({"type": "turn_end", "usage": {"input_tokens": 1.5}}) is None
    )


def test_extract_pi_usage_returns_none_for_zero_or_empty_usage() -> None:
    assert extract_pi_usage({"type": "turn_end", "usage": {}}) is None
    assert (
        extract_pi_usage(
            {
                "type": "turn_end",
                "usage": {
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "cache_read_input_tokens": 0,
                    "total_tokens": 0,
                },
            }
        )
        is None
    )


def test_tool_execution_events_produce_live_events() -> None:
    start = normalize_pi_event(
        {"type": "tool_execution_start", "toolCallId": "call_123"}
    )
    update = normalize_pi_event(
        {"type": "tool_execution_update", "content": "running..."}
    )
    end = normalize_pi_event({"type": "tool_execution_end", "output": "done"})

    assert start is not None
    assert start.live_kind == "tool_started"
    assert update is not None
    assert update.live_kind == "tool_progress"
    assert end is not None
    assert end.live_kind == "tool_completed"


def test_fixture_message_end_assistant_extracts_text() -> None:
    events = _load_fixture_events()
    assistant_message_ends = [
        e
        for e in events
        if e.get("type") == "message_end"
        and isinstance(e.get("message"), dict)
        and e["message"].get("role") == "assistant"
    ]

    for evt in assistant_message_ends:
        frame = extract_pi_assistant_frame(evt)
        msg = evt["message"]
        assert isinstance(msg, dict)
        content = msg.get("content")
        assert isinstance(content, list)
        has_text = any(
            isinstance(b, dict) and b.get("type") == "text" and b.get("text")
            for b in content
        )
        if has_text:
            assert frame is not None
            assert frame.text != "toolCall"
            assert frame.is_final is True


def test_fixture_message_end_user_is_step_completed() -> None:
    events = _load_fixture_events()
    user_message_ends = [
        e
        for e in events
        if e.get("type") == "message_end"
        and isinstance(e.get("message"), dict)
        and e["message"].get("role") == "user"
    ]

    for evt in user_message_ends:
        normalized = normalize_pi_event(evt)
        assert normalized is not None
        assert normalized.live_kind != "assistant_message_completed"


def test_fixture_live_pipeline_final_state() -> None:
    events = _load_fixture_events()
    state = new_live_presentation_state(harness="pi", model=None)

    for evt in events:
        norm = normalize_live_event(evt, harness="pi")
        if norm is not None:
            apply_live_event(state, norm)

    assert state.last_assistant_text is not None
    assert "toolCall" not in (state.last_assistant_text or "")
    assert "319 passed" in (state.last_assistant_text or "")
    assert state.latest_usage is not None
    assert state.latest_usage.input_tokens is not None
    assert state.latest_usage.output_tokens is not None
    assert state.latest_usage.cache_read_tokens is not None


def test_fixture_tool_execution_events_visible() -> None:
    events = _load_fixture_events()
    tool_events = [
        e
        for e in events
        if isinstance(e.get("type"), str)
        and str(e["type"]).startswith("tool_execution_")
    ]

    visible = 0
    for evt in tool_events:
        norm = normalize_live_event(evt, harness="pi")
        if norm is not None:
            visible += 1

    assert visible > 0, f"none of {len(tool_events)} tool_execution events were visible"
