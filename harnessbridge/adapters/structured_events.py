from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from harnessbridge.errors import UnsupportedHarnessError
from harnessbridge.models import AssistantFrame, TokenUsage
from harnessbridge.plugins.registry import get_plugin


@dataclass(slots=True, frozen=True)
class StructuredEventData:
    assistant_frame: AssistantFrame | None = None
    usage: TokenUsage | None = None
    usage_raw: dict[str, Any] | None = None
    usage_source: str | None = None


def normalize_structured_event(
    harness_name: str,
    payload: dict[str, Any],
) -> StructuredEventData:
    try:
        plugin = get_plugin(harness_name)
    except UnsupportedHarnessError:
        plugin = None
    if plugin is not None and plugin.events is not None:
        normalized = plugin.events.normalize_structured_event(payload)
        if normalized is not None:
            assistant_frame = normalized.get("assistant_frame")
            if not isinstance(assistant_frame, AssistantFrame):
                assistant_frame = None
            usage = normalized.get("usage")
            if not isinstance(usage, TokenUsage):
                usage = None
            usage_source = normalized.get("usage_source")
            if not isinstance(usage_source, str):
                usage_source = None
            usage_raw = normalized.get("usage_raw")
            return StructuredEventData(
                assistant_frame=assistant_frame,
                usage=usage,
                usage_raw=dict(usage_raw) if isinstance(usage_raw, dict) else None,
                usage_source=usage_source,
            )
    return StructuredEventData()
