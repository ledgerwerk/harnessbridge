from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from harnessbridge.adapters.structured_events import normalize_structured_event
from harnessbridge.models import AssistantFrame, TokenUsage


class FakeEventHooks:
    def normalize_structured_event(self, payload: dict[str, Any]) -> dict[str, object]:
        return {
            "assistant_frame": AssistantFrame(
                source_event_type="fake.completed",
                text=str(payload["text"]),
                is_partial=False,
                is_final=True,
            ),
            "usage": TokenUsage(total_tokens=3),
            "usage_raw": {"total_tokens": 3},
            "usage_source": "fake.completed",
        }


def test_structured_event_data_uses_plugin_contract(monkeypatch) -> None:
    monkeypatch.setattr(
        "harnessbridge.adapters.structured_events.get_plugin",
        lambda name: SimpleNamespace(events=FakeEventHooks()),
    )

    normalized = normalize_structured_event("fake", {"text": "done"})

    assert normalized.assistant_frame is not None
    assert normalized.assistant_frame.text == "done"
    assert normalized.usage == TokenUsage(total_tokens=3)
    assert normalized.usage_raw == {"total_tokens": 3}
    assert normalized.usage_source == "fake.completed"


def test_structured_event_data_has_no_codex_core_fallback(monkeypatch) -> None:
    monkeypatch.setattr(
        "harnessbridge.adapters.structured_events.get_plugin",
        lambda name: SimpleNamespace(events=None),
    )

    normalized = normalize_structured_event(
        "codex",
        {
            "type": "item.completed",
            "item": {"type": "agent_message", "text": "must remain provider-owned"},
        },
    )

    assert normalized.assistant_frame is None
    assert normalized.usage is None
