from __future__ import annotations

from dataclasses import dataclass

from harnessbridge.models import AssistantFrame, TokenCost, TokenUsage


@dataclass(slots=True, frozen=True)
class PiNormalizedEvent:
    event_type: str
    live_kind: str | None = None
    live_text: str | None = None
    status: str | None = None
    command: str | None = None
    assistant_frame: AssistantFrame | None = None
    usage: TokenUsage | None = None
    usage_raw: dict[str, object] | None = None
    usage_source: str | None = None
    tool_summary: str | None = None
    session_id: str | None = None
    session_title: str | None = None


def normalize_pi_event(payload: dict[str, object]) -> PiNormalizedEvent | None:
    event_type = payload.get("type")
    if not isinstance(event_type, str):
        return None
    assistant_frame = extract_pi_assistant_frame(payload)
    usage, usage_raw = extract_pi_usage_data(payload)
    tool_summary = _extract_tool_summary(payload)
    session_id = _clean_text(_as_string(payload.get("id")))
    session_title = _clean_text(_as_string(payload.get("title")))

    live_kind: str | None = None
    live_text: str | None = None
    status: str | None = None
    command: str | None = None
    if event_type == "session":
        live_kind = "session_started"
    elif event_type == "message_update":
        if tool_summary is not None:
            live_kind = "tool_progress"
            live_text = tool_summary
        elif assistant_frame is not None:
            live_kind = "assistant_message_delta"
            live_text = assistant_frame.text
    elif event_type == "message_end":
        msg = payload.get("message")
        msg_role = msg.get("role") if isinstance(msg, dict) else None
        if msg_role == "assistant":
            live_kind = "assistant_message_completed"
            live_text = assistant_frame.text if assistant_frame is not None else None
        else:
            live_kind = "step_completed"
            live_text = None
    elif event_type in {"agent_end", "turn_end"}:
        live_kind = "terminal"
        status = "completed"
        live_text = (
            assistant_frame.text
            if assistant_frame is not None
            else _clean_text(_extract_text(payload)) or "completed"
        )
    elif event_type in {"agent_start", "turn_start", "message_start"}:
        live_kind = "step_started"
        live_text = _clean_text(_extract_text(payload))
    elif event_type == "tool_execution_start":
        live_kind = "tool_started"
        tool_call_id = _as_string(payload.get("toolCallId"))
        live_text = f"tool: {tool_call_id[:16]}..." if tool_call_id else "tool started"
    elif event_type == "tool_execution_update":
        live_kind = "tool_progress"
        live_text = _clean_text(_extract_text(payload))
    elif event_type == "tool_execution_end":
        live_kind = "tool_completed"
        live_text = _clean_text(_extract_text(payload))
    elif _is_error_event(event_type, payload):
        live_kind = "warning"
        status = "failed"
        live_text = _clean_text(_extract_error_text(payload)) or "runtime warning"
    elif tool_summary is not None:
        live_kind = "tool_progress"
        live_text = tool_summary

    if live_kind is None and usage is not None:
        live_kind = "session_updated"

    return PiNormalizedEvent(
        event_type=event_type,
        live_kind=live_kind,
        live_text=live_text,
        status=status,
        command=command,
        assistant_frame=assistant_frame,
        usage=usage,
        usage_raw=usage_raw,
        usage_source=event_type if usage is not None else None,
        tool_summary=tool_summary,
        session_id=session_id,
        session_title=session_title,
    )


def extract_pi_usage(payload: dict[str, object]) -> TokenUsage | None:
    usage, _usage_raw = extract_pi_usage_data(payload)
    return usage


def extract_pi_usage_data(
    payload: dict[str, object],
) -> tuple[TokenUsage | None, dict[str, object] | None]:
    usage_dicts: list[dict[str, object]] = []
    top_level_usage = payload.get("usage")
    if isinstance(top_level_usage, dict):
        usage_dicts.append(top_level_usage)
    usage_dicts.extend(_find_usage_dicts(payload))
    best_usage: TokenUsage | None = None
    best_usage_raw: dict[str, object] | None = None
    best_score = -1
    for usage_dict in usage_dicts:
        parsed = _parse_usage_dict(usage_dict)
        if parsed is None:
            continue
        score = _usage_score(parsed)
        if score > best_score:
            best_score = score
            best_usage = parsed
            best_usage_raw = dict(usage_dict)
    return best_usage, best_usage_raw


def extract_pi_assistant_frame(payload: dict[str, object]) -> AssistantFrame | None:
    event_type = payload.get("type")
    if not isinstance(event_type, str):
        return None
    if event_type in {"message_update", "message_start"}:
        assistant_event = payload.get("assistantMessageEvent")
        partial_text = _assistant_message_text(
            _nested_dict_value(assistant_event, "partial")
        )
        message_text = _assistant_message_text(payload.get("message"))
        text = partial_text or message_text
        if text is None:
            return None
        delta_text = _nested_dict_value(assistant_event, "delta")
        if isinstance(delta_text, str) and _is_non_display_delta(delta_text):
            if partial_text is None:
                return None
        return AssistantFrame(
            source_event_type=event_type,
            text=text,
            is_partial=True,
            is_final=False,
        )
    if event_type == "message_end":
        text = _assistant_message_text(payload.get("message"))
        if text is None:
            return None
        return AssistantFrame(
            source_event_type=event_type,
            text=text,
            is_partial=False,
            is_final=True,
        )
    if event_type in {"turn_end", "agent_end"}:
        text = _assistant_message_text(payload.get("message"))
        if text is None:
            text = _assistant_text_from_messages(payload.get("messages"))
        if text is None:
            return None
        return AssistantFrame(
            source_event_type=event_type,
            text=text,
            is_partial=False,
            is_final=True,
        )
    return None


def _find_usage_dicts(value: object) -> list[dict[str, object]]:
    found: list[dict[str, object]] = []
    if isinstance(value, list):
        for item in value:
            found.extend(_find_usage_dicts(item))
        return found
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "usage" and isinstance(item, dict):
                found.append(item)
                continue
            found.extend(_find_usage_dicts(item))
    return found


def _parse_usage_dict(value: dict[str, object]) -> TokenUsage | None:
    input_tokens = _first_int(
        value,
        "input_tokens",
        "inputTokens",
        "input",
        "prompt_tokens",
        "promptTokens",
    )
    output_tokens = _first_int(
        value,
        "output_tokens",
        "outputTokens",
        "output",
        "completion_tokens",
        "completionTokens",
    )
    cache_read_tokens = _first_int(
        value,
        "cache_read_tokens",
        "cacheReadTokens",
        "cacheRead",
        "cache_read_input_tokens",
        "cacheReadInputTokens",
    )
    cache_write_tokens = _first_int(
        value,
        "cache_write_tokens",
        "cacheWriteTokens",
        "cacheWrite",
        "cache_creation_input_tokens",
        "cacheCreationInputTokens",
    )
    total_tokens = _first_int(value, "total_tokens", "totalTokens")
    if total_tokens is None:
        total_tokens = _sum_present_tokens(
            input_tokens,
            output_tokens,
            cache_read_tokens,
            cache_write_tokens,
        )
    usage = TokenUsage(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        reasoning_tokens=None,
        cache_read_tokens=cache_read_tokens,
        cache_write_tokens=cache_write_tokens,
        total_tokens=total_tokens,
        cost=_parse_cost_dict(value.get("cost")),
    )
    if _usage_score(usage) == 0 or not _has_positive_usage(usage):
        return None
    return usage


def _usage_score(usage: TokenUsage) -> int:
    return sum(
        1
        for value in (
            usage.input_tokens,
            usage.output_tokens,
            usage.reasoning_tokens,
            usage.cache_read_tokens,
            usage.cache_write_tokens,
            usage.total_tokens,
        )
        if value is not None
    ) + (1 if usage.cost is not None else 0)


def _sum_present_tokens(*values: int | None) -> int | None:
    present = [value for value in values if value is not None]
    if not present:
        return None
    return sum(present)


def _has_positive_usage(usage: TokenUsage) -> bool:
    return any(
        value is not None and value > 0
        for value in (
            usage.input_tokens,
            usage.output_tokens,
            usage.reasoning_tokens,
            usage.cache_read_tokens,
            usage.cache_write_tokens,
            usage.total_tokens,
        )
    )


def _parse_cost_dict(value: object) -> TokenCost | None:
    if not isinstance(value, dict):
        return None
    cost = TokenCost(
        input=_first_number(value, "input"),
        output=_first_number(value, "output"),
        cache_read=_first_number(value, "cache_read", "cacheRead"),
        cache_write=_first_number(value, "cache_write", "cacheWrite"),
        total=_first_number(value, "total"),
    )
    if cost == TokenCost():
        return None
    return cost


def _first_int(source: dict[str, object], *keys: str) -> int | None:
    for key in keys:
        value = source.get(key)
        if isinstance(value, bool):
            continue
        if isinstance(value, int):
            if value < 0:
                continue
            return value
        if isinstance(value, float):
            if value < 0 or not value.is_integer():
                continue
            return int(value)
        if isinstance(value, str):
            stripped = value.strip().replace(",", "").replace("_", "")
            if stripped.isdigit():
                return int(stripped)
    return None


def _first_number(source: dict[str, object], *keys: str) -> float | None:
    for key in keys:
        value = source.get(key)
        if isinstance(value, bool):
            continue
        if isinstance(value, int | float):
            return float(value)
    return None


def _extract_tool_summary(payload: dict[str, object]) -> str | None:
    tool_call = payload.get("toolCall")
    if isinstance(tool_call, dict):
        name = _as_string(tool_call.get("name")) or "tool"
        command = _extract_command_from_object(tool_call.get("input"))
        if command is not None:
            return f"{name}: $ {command}"
        return name
    tool_result = payload.get("toolResult")
    if isinstance(tool_result, dict):
        output = _clean_text(_extract_text(tool_result))
        if output is not None:
            return output
    return None


def _extract_command_from_object(value: object) -> str | None:
    if isinstance(value, dict):
        for key in ("command", "cmd"):
            candidate = value.get(key)
            if isinstance(candidate, str):
                cleaned = _clean_text(candidate)
                if cleaned is not None:
                    return cleaned
        for nested in value.values():
            command = _extract_command_from_object(nested)
            if command is not None:
                return command
    if isinstance(value, list):
        for item in value:
            command = _extract_command_from_object(item)
            if command is not None:
                return command
    return None


def _assistant_text_from_messages(value: object) -> str | None:
    if not isinstance(value, list):
        return None
    for message in reversed(value):
        text = _assistant_message_text(message)
        if text is not None:
            return text
    return None


def _assistant_message_text(value: object) -> str | None:
    if not isinstance(value, dict):
        return None
    role = value.get("role")
    if isinstance(role, str) and role != "assistant":
        return None
    content = value.get("content")
    if not isinstance(content, list):
        return None
    chunks: list[str] = []
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") != "text":
            continue
        text = _extract_text(block)
        if text is not None:
            chunks.append(text)
    if not chunks:
        return None
    return "\n".join(chunks)


def _extract_text(value: object) -> str | None:
    if isinstance(value, str):
        return _clean_text(value)
    if isinstance(value, list):
        chunks: list[str] = []
        for item in value:
            text = _extract_text(item)
            if text is not None:
                chunks.append(text)
        if not chunks:
            return None
        return "\n".join(chunks)
    if isinstance(value, dict):
        for key in ("text", "message", "content", "output", "delta", "error"):
            text = _extract_text(value.get(key))
            if text is not None:
                return text
        for nested in value.values():
            text = _extract_text(nested)
            if text is not None:
                return text
    return None


def _extract_error_text(value: object) -> str | None:
    if isinstance(value, dict):
        for key in ("error", "message", "text", "content"):
            text = _extract_error_text(value.get(key))
            if text is not None:
                return text
        for nested in value.values():
            text = _extract_error_text(nested)
            if text is not None:
                return text
    if isinstance(value, list):
        for item in value:
            text = _extract_error_text(item)
            if text is not None:
                return text
    if isinstance(value, str):
        return _clean_text(value)
    return None


def _nested_dict_value(value: object, key: str) -> object | None:
    if not isinstance(value, dict):
        return None
    return value.get(key)


def _is_error_event(event_type: str, payload: dict[str, object]) -> bool:
    lowered = event_type.lower()
    if "error" in lowered or "fail" in lowered:
        return True
    return _extract_error_text(payload.get("error")) is not None


def _is_non_display_delta(value: str) -> bool:
    normalized = value.strip()
    if not normalized:
        return True
    if len(normalized) == 1:
        return True
    if len(normalized) <= 2 and normalized.replace(".", "").isdigit():
        return True
    return False


def _as_string(value: object) -> str | None:
    if isinstance(value, str):
        return value
    return None


def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.split())
    if not cleaned:
        return None
    return cleaned
