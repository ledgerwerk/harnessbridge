from __future__ import annotations

import re
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

from harnessbridge.errors import LaunchError
from harnessbridge.models import (
    AssistantFrame,
    HarnessbridgeSessionRef,
    PreviewResult,
    RunEvent,
    RunResult,
    RunStatus,
    SessionCleanup,
    TokenCost,
    TokenUsage,
)
from harnessbridge.slash_prompts import SlashPromptInvocation

_PROMPT_TEMPLATE_PATTERN = re.compile(r"{{\s*prompt\s*}}|%PROMPT%")


def read_prompt_file(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise LaunchError(f"Failed to read prompt file {path}: {exc}") from exc


def read_prompt_source(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    return read_prompt_file(path)


def read_prompt_sources(paths: list[str]) -> str:
    return "\n\n".join(read_prompt_source(path) for path in paths)


def read_prompt_template_file(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise LaunchError(f"Failed to read prompt template file {path}: {exc}") from exc


def apply_prompt_template(prompt: str, template_text: str) -> str:
    if _PROMPT_TEMPLATE_PATTERN.search(template_text) is None:
        raise LaunchError(
            "Prompt template file must contain {{prompt}} or %PROMPT% placeholder."
        )
    return _PROMPT_TEMPLATE_PATTERN.sub(lambda _: prompt, template_text)


def result_to_dict(result: RunResult) -> dict[str, Any]:
    data = asdict(result)
    normalized = _normalize_result_value(data)
    assert isinstance(normalized, dict)
    return normalized


def preview_to_dict(preview: PreviewResult) -> dict[str, Any]:
    data = asdict(preview)
    normalized = _normalize_result_value(data)
    assert isinstance(normalized, dict)
    return normalized


def result_from_dict(data: dict[str, Any]) -> RunResult:
    try:
        events_data = data.get("events")
        assistant_frames_data = data.get("assistant_frames")
        usage_data = data.get("usage")
        command_data = data.get("slash_prompt_invocations")
        events = None
        if isinstance(events_data, list):
            events = [
                RunEvent(
                    timestamp=_parse_datetime(item["timestamp"]),
                    source=item["source"],
                    raw_line=item.get("raw_line"),
                    event=item.get("event"),
                )
                for item in events_data
            ]
        assistant_frames = _assistant_frames_from_payload(assistant_frames_data)
        usage = _usage_from_payload(usage_data)
        session_cleanup = _session_cleanup_from_payload(data.get("session_cleanup"))
        harnessbridge_session = _session_ref_from_payload(
            data.get("harnessbridge_session")
        )
        slash_prompt_invocations: tuple[SlashPromptInvocation, ...] = ()
        if isinstance(command_data, list):
            slash_prompt_invocations = tuple(
                SlashPromptInvocation(
                    name=item["name"],
                    raw_line=item["raw_line"],
                    args=tuple(item.get("args", [])),
                    source_path=(
                        Path(item["source_path"])
                        if isinstance(item.get("source_path"), str)
                        else None
                    ),
                )
                for item in command_data
            )
        return RunResult(
            harness=data["harness"],
            status=RunStatus(data["status"]),
            prompt=data["prompt"],
            cwd=data.get("cwd"),
            command=list(data.get("command", [])),
            returncode=data.get("returncode"),
            pid=data.get("pid"),
            started_at=_parse_datetime(data["started_at"]),
            finished_at=_parse_datetime(data["finished_at"]),
            duration_seconds=float(data["duration_seconds"]),
            completion_method=data.get("completion_method"),
            stdout=data.get("stdout"),
            stderr=data.get("stderr"),
            done_file=data.get("done_file"),
            final_message=data.get("final_message"),
            session_id=data.get("session_id"),
            session_title=data.get("session_title"),
            session_cleanup=session_cleanup,
            provider_metadata=data.get("provider_metadata"),
            metadata=(
                data.get("metadata") if isinstance(data.get("metadata"), dict) else None
            ),
            terminal_event=data.get("terminal_event"),
            assistant_frames=assistant_frames,
            usage=usage,
            usage_raw=(
                data.get("usage_raw")
                if isinstance(data.get("usage_raw"), dict)
                else None
            ),
            usage_source=data.get("usage_source"),
            events=events,
            event_count=data.get("event_count"),
            stdout_bytes=data.get("stdout_bytes"),
            stderr_bytes=data.get("stderr_bytes"),
            runtime_warnings=data.get("runtime_warnings"),
            stdout_truncated=bool(data.get("stdout_truncated", False)),
            stderr_truncated=bool(data.get("stderr_truncated", False)),
            capture_strategy=data.get("capture_strategy"),
            structured_output=bool(data.get("structured_output", False)),
            resolved_model=data.get("resolved_model"),
            resolved_agent_name=data.get("resolved_agent_name"),
            resolved_variant=data.get("resolved_variant"),
            resolved_session_mode=data.get("resolved_session_mode"),
            resolved_prompt_template_file=data.get("resolved_prompt_template_file"),
            resolved_config_files=data.get("resolved_config_files"),
            resolved_primary_config_root=data.get("resolved_primary_config_root"),
            resolved_value_sources=data.get("resolved_value_sources"),
            prompt_hash=data.get("prompt_hash"),
            prompt_preview=data.get("prompt_preview"),
            output_preview=data.get("output_preview"),
            prompt_after_template=data.get("prompt_after_template"),
            prompt_after_slash_prompt_expansion=data.get(
                "prompt_after_slash_prompt_expansion"
            ),
            slash_prompt_invocations=slash_prompt_invocations,
            command_display=data.get("command_display"),
            env_keys_applied=data.get("env_keys_applied"),
            final_message_path_used=bool(data.get("final_message_path_used", False)),
            stdout_transcript_path=data.get("stdout_transcript_path"),
            stderr_transcript_path=data.get("stderr_transcript_path"),
            event_transcript_path=data.get("event_transcript_path"),
            read_roots=data.get("read_roots"),
            write_roots=data.get("write_roots"),
            harnessbridge_session=harnessbridge_session,
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise LaunchError(f"Invalid RunResult payload: {exc}") from exc


def _normalize_result_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, RunStatus):
        return value.value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, list | tuple):
        return [_normalize_result_value(item) for item in value]
    if isinstance(value, dict):
        return {
            key: _normalize_result_value(item_value)
            for key, item_value in value.items()
        }
    return value


def _parse_datetime(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError("timestamp must be an ISO string")
    return datetime.fromisoformat(value)


def _usage_from_payload(value: Any) -> TokenUsage | None:
    if not isinstance(value, dict):
        return None
    return TokenUsage(
        input_tokens=_optional_int(value.get("input_tokens")),
        output_tokens=_optional_int(value.get("output_tokens")),
        reasoning_tokens=_optional_int(value.get("reasoning_tokens")),
        cache_read_tokens=_optional_int(value.get("cache_read_tokens")),
        cache_write_tokens=_optional_int(value.get("cache_write_tokens")),
        total_tokens=_optional_int(value.get("total_tokens")),
        cost=_token_cost_from_payload(value.get("cost")),
    )


def _assistant_frames_from_payload(value: Any) -> list[AssistantFrame] | None:
    if not isinstance(value, list):
        return None
    frames: list[AssistantFrame] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        source_event_type = item.get("source_event_type")
        text = item.get("text")
        if not isinstance(source_event_type, str) or not isinstance(text, str):
            continue
        timestamp = item.get("timestamp")
        frames.append(
            AssistantFrame(
                source_event_type=source_event_type,
                text=text,
                is_partial=bool(item.get("is_partial")),
                is_final=bool(item.get("is_final")),
                timestamp=(
                    _parse_datetime(timestamp) if isinstance(timestamp, str) else None
                ),
            )
        )
    if not frames:
        return None
    return frames


def _session_cleanup_from_payload(value: Any) -> SessionCleanup | None:
    if not isinstance(value, dict):
        return None
    mode = value.get("mode")
    if mode not in {"harnessbridge", "native"}:
        return None
    warning = value.get("warning")
    return SessionCleanup(
        requested=bool(value.get("requested")),
        mode=mode,
        performed=bool(value.get("performed")),
        deleted=bool(value.get("deleted")),
        warning=warning if isinstance(warning, str) else None,
    )


def _session_ref_from_payload(value: Any) -> HarnessbridgeSessionRef | None:
    if not isinstance(value, dict):
        return None
    session_id = value.get("id")
    path = value.get("path")
    if not isinstance(session_id, str) or not isinstance(path, str):
        return None
    index_path = value.get("index_path")
    return HarnessbridgeSessionRef(
        id=session_id,
        path=path,
        index_path=index_path if isinstance(index_path, str) else None,
    )


def _optional_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return None


def _token_cost_from_payload(value: Any) -> TokenCost | None:
    if not isinstance(value, dict):
        return None
    cost = TokenCost(
        input=_optional_float(value.get("input")),
        output=_optional_float(value.get("output")),
        cache_read=_optional_float(value.get("cache_read")),
        cache_write=_optional_float(value.get("cache_write")),
        total=_optional_float(value.get("total")),
    )
    if cost == TokenCost():
        return None
    return cost


def _optional_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    return None
