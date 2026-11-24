from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from harnessbridge.errors import UnsupportedHarnessError
from harnessbridge.models import AssistantFrame, TokenCost, TokenUsage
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
    if harness_name in {"codex", "code"}:
        return _normalize_codex_event(payload)
    if harness_name == "opencode":
        return _normalize_opencode_event(payload)
    if harness_name == "copilot":
        return _normalize_copilot_event(payload)
    return StructuredEventData()


def _normalize_codex_event(payload: dict[str, Any]) -> StructuredEventData:
    event_type = payload.get("type")
    assistant_frame = _codex_assistant_frame(payload, event_type)
    usage = None
    usage_raw = None
    usage_source = None
    raw_usage = payload.get("usage")
    if isinstance(raw_usage, dict):
        usage = _codex_usage(raw_usage)
        usage_raw = dict(raw_usage)
        usage_source = event_type if isinstance(event_type, str) else None
    return StructuredEventData(
        assistant_frame=assistant_frame,
        usage=usage,
        usage_raw=usage_raw,
        usage_source=usage_source,
    )


def _codex_assistant_frame(
    payload: dict[str, Any],
    event_type: object,
) -> AssistantFrame | None:
    if event_type != "item.completed":
        return None
    item = payload.get("item")
    if not isinstance(item, dict) or item.get("type") != "agent_message":
        return None
    text = item.get("text")
    if not isinstance(text, str) or not text.strip():
        return None
    return AssistantFrame(
        source_event_type="item.completed",
        text=text,
        is_partial=False,
        is_final=True,
    )


def _codex_usage(payload: dict[str, Any]) -> TokenUsage | None:
    input_tokens = _optional_int(payload.get("input_tokens"))
    output_tokens = _optional_int(payload.get("output_tokens"))
    reasoning_tokens = _optional_int(payload.get("reasoning_output_tokens"))
    cache_read_tokens = _optional_int(payload.get("cached_input_tokens"))
    total_tokens = _optional_int(payload.get("total_tokens"))
    if total_tokens is None:
        total_tokens = _sum_present_tokens(
            input_tokens,
            output_tokens,
            reasoning_tokens,
        )
    usage = TokenUsage(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        reasoning_tokens=reasoning_tokens,
        cache_read_tokens=cache_read_tokens,
        total_tokens=total_tokens,
    )
    if _usage_is_empty(usage):
        return None
    return usage


def _normalize_opencode_event(payload: dict[str, Any]) -> StructuredEventData:
    event_type = payload.get("type")
    assistant_frame = _opencode_assistant_frame(payload, event_type)
    if event_type != "step_finish":
        return StructuredEventData(assistant_frame=assistant_frame)
    part = payload.get("part")
    if not isinstance(part, dict):
        return StructuredEventData(assistant_frame=assistant_frame)
    tokens = part.get("tokens")
    if not isinstance(tokens, dict):
        return StructuredEventData(assistant_frame=assistant_frame)
    usage = _opencode_usage(tokens, part.get("cost"))
    return StructuredEventData(
        assistant_frame=assistant_frame,
        usage=usage,
        usage_raw={"tokens": dict(tokens), "cost": part.get("cost")},
        usage_source="step_finish",
    )


def _opencode_assistant_frame(
    payload: dict[str, Any],
    event_type: object,
) -> AssistantFrame | None:
    if event_type != "text":
        return None
    part = payload.get("part")
    if not isinstance(part, dict) or part.get("type") != "text":
        return None
    text = part.get("text")
    if not isinstance(text, str) or not text.strip():
        return None
    return AssistantFrame(
        source_event_type="text",
        text=text,
        is_partial=False,
        is_final=True,
    )


def _opencode_usage(tokens: dict[str, Any], raw_cost: object) -> TokenUsage | None:
    cache = tokens.get("cache")
    cache_read_tokens = None
    cache_write_tokens = None
    if isinstance(cache, dict):
        cache_read_tokens = _optional_int(cache.get("read"))
        cache_write_tokens = _optional_int(cache.get("write"))
    cost = None
    if isinstance(raw_cost, dict):
        cost = TokenCost(total=_optional_float(raw_cost.get("total")))
    elif isinstance(raw_cost, int | float) and not isinstance(raw_cost, bool):
        cost = TokenCost(total=float(raw_cost))
    usage = TokenUsage(
        input_tokens=_optional_int(tokens.get("input")),
        output_tokens=_optional_int(tokens.get("output")),
        reasoning_tokens=_optional_int(tokens.get("reasoning")),
        cache_read_tokens=cache_read_tokens,
        cache_write_tokens=cache_write_tokens,
        total_tokens=_optional_int(tokens.get("total")),
        cost=(cost if cost != TokenCost() else None),
    )
    if _usage_is_empty(usage):
        return None
    return usage


def _normalize_copilot_event(payload: dict[str, Any]) -> StructuredEventData:
    event_type = payload.get("type")
    if not isinstance(event_type, str):
        return StructuredEventData()
    data = payload.get("data")
    if not isinstance(data, dict):
        data = {}
    if event_type == "assistant.message_delta":
        delta = data.get("deltaContent")
        if isinstance(delta, str) and delta.strip():
            return StructuredEventData(
                assistant_frame=AssistantFrame(
                    source_event_type=event_type,
                    text=delta,
                    is_partial=True,
                    is_final=False,
                )
            )
        return StructuredEventData()
    if event_type == "assistant.message":
        content = data.get("content")
        if isinstance(content, str) and content.strip():
            return StructuredEventData(
                assistant_frame=AssistantFrame(
                    source_event_type=event_type,
                    text=content,
                    is_partial=False,
                    is_final=True,
                )
            )
        return StructuredEventData()
    if event_type != "result":
        return StructuredEventData()
    raw_usage = payload.get("usage")
    if not isinstance(raw_usage, dict):
        return StructuredEventData()
    return StructuredEventData(
        usage=_generic_token_usage(raw_usage),
        usage_raw=dict(raw_usage),
        usage_source="result",
    )


def _generic_token_usage(payload: dict[str, Any]) -> TokenUsage | None:
    usage = TokenUsage(
        input_tokens=_optional_int(payload.get("input_tokens")),
        output_tokens=_optional_int(payload.get("output_tokens")),
        reasoning_tokens=_optional_int(payload.get("reasoning_tokens")),
        cache_read_tokens=_optional_int(payload.get("cache_read_tokens")),
        cache_write_tokens=_optional_int(payload.get("cache_write_tokens")),
        total_tokens=_optional_int(payload.get("total_tokens")),
    )
    if _usage_is_empty(usage):
        return None
    return usage


def _usage_is_empty(usage: TokenUsage) -> bool:
    return (
        all(
            value is None
            for value in (
                usage.input_tokens,
                usage.output_tokens,
                usage.reasoning_tokens,
                usage.cache_read_tokens,
                usage.cache_write_tokens,
                usage.total_tokens,
            )
        )
        and usage.cost is None
    )


def _sum_present_tokens(*values: int | None) -> int | None:
    present = [value for value in values if value is not None]
    if not present:
        return None
    return sum(present)


def _optional_int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int) and value >= 0:
        return value
    return None


def _optional_float(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    return None
