from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from harnessbridge.models import TokenUsage

EventPayload = dict[str, object] | None

OrchestrationCategory = Literal[
    "assistant_delta",
    "assistant_final",
    "tool_started",
    "tool_finished",
    "command_started",
    "command_finished",
    "approval_requested",
    "session_started",
    "usage_updated",
    "error",
    "state",
    "stdout",
    "stderr",
]


@dataclass(slots=True, frozen=True)
class OrchestrationEvent:
    """A structured, provider-agnostic representation of a stream item.

    Populated by :attr:`~harnessbridge.models.RunStreamItem.orchestration_event`
    for every stream item kind.  Rich consumers such as orchestrators and UIs can
    branch on ``category`` instead of inspecting raw event payloads.
    """

    category: OrchestrationCategory
    label: str | None = None
    text: str | None = None
    command: str | None = None
    tool_name: str | None = None
    usage: TokenUsage | None = None
    raw_payload: dict[str, object] | None = None


@dataclass(slots=True, frozen=True)
class NormalizedEvent:
    name: str | None
    severity: Literal["info", "error"]
    display_text: str | None
    raw_payload: dict[str, object] | None
    timestamp: datetime | None = None
    source: Literal["stdout", "stderr", "event"] | None = None


def event_name(event: EventPayload) -> str | None:
    if event is None:
        return None
    raw_name = event.get("type") or event.get("event") or event.get("hookEventName")
    return raw_name if isinstance(raw_name, str) else None


def extract_event_text(
    value: object,
    *,
    preferred_keys: set[str],
    allow_plain_string: bool = False,
) -> str | None:
    if isinstance(value, str):
        if not allow_plain_string:
            return None
        stripped = value.strip()
        return value if stripped else None
    if isinstance(value, list):
        for item in value:
            found = extract_event_text(
                item,
                preferred_keys=preferred_keys,
                allow_plain_string=allow_plain_string,
            )
            if found is not None:
                return found
        return None
    if isinstance(value, dict):
        for key in preferred_keys:
            found = extract_event_text(
                value.get(key),
                preferred_keys=preferred_keys,
                allow_plain_string=True,
            )
            if found is not None:
                return found
        for nested in value.values():
            found = extract_event_text(
                nested,
                preferred_keys=preferred_keys,
                allow_plain_string=False,
            )
            if found is not None:
                return found
    return None


def event_severity(event: EventPayload) -> Literal["info", "error"]:
    if event is None:
        return "info"
    name = (event_name(event) or "").lower()
    if "error" in name or "fail" in name:
        return "error"
    error_text = extract_event_text(event.get("error"), preferred_keys={"error"})
    if error_text is not None:
        return "error"
    return "info"


def normalize_event(
    event: EventPayload,
    *,
    timestamp: datetime | None = None,
    source: Literal["stdout", "stderr", "event"] | None = None,
) -> NormalizedEvent | None:
    if event is None:
        return None
    command = extract_event_text(event, preferred_keys={"command", "cmd"})
    display_text = (
        f"$ {command}"
        if command is not None
        else extract_event_text(
            event,
            preferred_keys={"text", "message", "content", "delta", "output", "error"},
        )
    )
    return NormalizedEvent(
        name=event_name(event),
        severity=event_severity(event),
        display_text=display_text,
        raw_payload=event,
        timestamp=timestamp,
        source=source,
    )
