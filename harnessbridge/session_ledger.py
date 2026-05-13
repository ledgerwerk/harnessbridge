from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from harnessbridge.models import HarnessbridgeSessionRef, RunResult
from harnessbridge.paths import (
    session_index_path,
    session_runs_dir,
    toktrail_export_dir,
)
from harnessbridge.versioning import get_version

_SCHEMA = "harnessbridge.session.v1"


def new_harnessbridge_session_id(started_at: datetime, prompt_hash: str) -> str:
    timestamp = started_at.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    suffix = (prompt_hash or "unknown")[:8]
    return f"hb_{timestamp}_{suffix}"


def session_file_path(session_id: str, started_at: datetime) -> Path:
    started = started_at.astimezone(timezone.utc)
    return (
        session_runs_dir()
        / started.strftime("%Y")
        / started.strftime("%m")
        / started.strftime("%d")
        / f"{session_id}.jsonl"
    )


def write_run_session_ledger(
    result: RunResult,
    *,
    store_prompts: bool,
    store_assistant_text: bool,
    export_for_toktrail: bool,
) -> HarnessbridgeSessionRef:
    prompt_hash = result.prompt_hash or ""
    session_id = new_harnessbridge_session_id(result.started_at, prompt_hash)
    run_path = session_file_path(session_id, result.started_at)
    rows = _build_rows(
        result,
        session_id=session_id,
        store_prompts=store_prompts,
        store_assistant_text=store_assistant_text,
    )
    _write_jsonl_atomic(run_path, rows)
    index_path_value = _append_index_row(
        session_id=session_id,
        run_path=run_path,
        result=result,
        export_for_toktrail=export_for_toktrail,
    )
    toktrail_path_value = _export_toktrail_copy(
        run_path,
        session_id=session_id,
        started_at=result.started_at,
        enabled=export_for_toktrail,
    )
    return HarnessbridgeSessionRef(
        id=session_id,
        path=str(run_path),
        index_path=str(index_path_value) if index_path_value is not None else None,
        toktrail_path=(
            str(toktrail_path_value) if toktrail_path_value is not None else None
        ),
    )


def _build_rows(
    result: RunResult,
    *,
    session_id: str,
    store_prompts: bool,
    store_assistant_text: bool,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = [_session_row(result, session_id=session_id)]
    if store_prompts and result.prompt:
        rows.append(
            {
                "schema": _SCHEMA,
                "type": "user_message",
                "id": "user_0001",
                "session_id": session_id,
                "timestamp": result.started_at.isoformat(),
                "prompt_hash": result.prompt_hash,
                "content": result.prompt,
            }
        )
    assistant_row = (
        _assistant_message_row(result, session_id=session_id)
        if store_assistant_text
        else None
    )
    if assistant_row is not None:
        rows.append(assistant_row)
    usage_row = _usage_row(result, session_id=session_id)
    if usage_row is not None:
        rows.append(usage_row)
    rows.append(_result_row(result, session_id=session_id))
    return rows


def _session_row(result: RunResult, *, session_id: str) -> dict[str, Any]:
    return {
        "schema": _SCHEMA,
        "type": "session",
        "id": session_id,
        "harness": result.harness,
        "session_mode": result.resolved_session_mode,
        "native_session_id": result.session_id,
        "native_session_title": result.session_title,
        "started_at": result.started_at.isoformat(),
        "cwd": result.cwd,
        "prompt_hash": result.prompt_hash,
        "model": result.resolved_model,
        "agent": result.resolved_agent_name,
        "variant": result.resolved_variant,
        "provider": _provider_name(result),
        "harnessbridge": {
            "version": get_version(),
            "command": list(result.command),
            "structured_output": result.structured_output,
            "resolved_config_files": list(result.resolved_config_files or ()),
            "resolved_primary_config_root": result.resolved_primary_config_root,
        },
    }


def _assistant_message_row(
    result: RunResult, *, session_id: str
) -> dict[str, Any] | None:
    text: str | None = None
    source = "assistant_frame"
    if result.final_message and result.final_message.strip():
        text = result.final_message
        source = "final_message"
    elif result.assistant_frames:
        for frame in reversed(result.assistant_frames):
            if frame.is_final and frame.text.strip():
                text = frame.text
                break
        if text is None:
            for frame in reversed(result.assistant_frames):
                if frame.text.strip():
                    text = frame.text
                    break
    if text is None:
        return None
    return {
        "schema": _SCHEMA,
        "type": "assistant_message",
        "id": "assistant_0001",
        "session_id": session_id,
        "timestamp": result.finished_at.isoformat(),
        "source": source,
        "final": True,
        "content": text,
    }


def _usage_row(result: RunResult, *, session_id: str) -> dict[str, Any] | None:
    usage = result.usage
    if usage is None:
        return None
    tokens = {
        "input": usage.input_tokens,
        "output": usage.output_tokens,
        "reasoning": usage.reasoning_tokens,
        "cache_read": usage.cache_read_tokens,
        "cache_write": usage.cache_write_tokens,
        "cache_output": None,
        "total": (
            usage.total_tokens
            if usage.total_tokens is not None
            else _usage_total(usage)
        ),
    }
    cost = usage.cost
    return {
        "schema": _SCHEMA,
        "type": "usage",
        "id": "usage_0001",
        "session_id": session_id,
        "native_session_id": result.session_id,
        "harness": result.harness,
        "session_mode": result.resolved_session_mode,
        "timestamp": result.finished_at.isoformat(),
        "provider": _provider_name(result),
        "model": result.resolved_model,
        "agent": result.resolved_agent_name,
        "variant": result.resolved_variant,
        "thinking_level": _thinking_level(result),
        "tokens": tokens,
        "cost": {
            "input": cost.input if cost is not None else None,
            "output": cost.output if cost is not None else None,
            "cache_read": cost.cache_read if cost is not None else None,
            "cache_write": cost.cache_write if cost is not None else None,
            "total": cost.total if cost is not None else None,
        },
        "usage_source": result.usage_source,
        "usage_raw": result.usage_raw,
        "dedup_key": f"harnessbridge:{session_id}:usage_0001",
    }


def _result_row(result: RunResult, *, session_id: str) -> dict[str, Any]:
    session_cleanup = result.session_cleanup
    cleanup_payload = None
    if session_cleanup is not None:
        cleanup_payload = {
            "requested": session_cleanup.requested,
            "performed": session_cleanup.performed,
            "deleted": session_cleanup.deleted,
        }
    return {
        "schema": _SCHEMA,
        "type": "result",
        "session_id": session_id,
        "timestamp": result.finished_at.isoformat(),
        "status": result.status.value,
        "returncode": result.returncode,
        "duration_seconds": result.duration_seconds,
        "completion_method": result.completion_method,
        "stdout_bytes": result.stdout_bytes,
        "stderr_bytes": result.stderr_bytes,
        "stdout_truncated": result.stdout_truncated,
        "stderr_truncated": result.stderr_truncated,
        "native_session_cleanup": cleanup_payload,
    }


def _write_jsonl_atomic(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(f"{path.name}.tmp")
    with temp_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False))
            handle.write("\n")
    temp_path.replace(path)


def _append_index_row(
    *,
    session_id: str,
    run_path: Path,
    result: RunResult,
    export_for_toktrail: bool,
) -> Path | None:
    index_path = session_index_path()
    index_path.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "schema": _SCHEMA,
        "type": "index",
        "id": session_id,
        "path": str(run_path),
        "harness": result.harness,
        "session_mode": result.resolved_session_mode,
        "status": result.status.value,
        "started_at": result.started_at.isoformat(),
        "finished_at": result.finished_at.isoformat(),
        "has_usage": result.usage is not None,
        "exported_for_toktrail": export_for_toktrail,
    }
    try:
        with index_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False))
            handle.write("\n")
    except OSError:
        return None
    return index_path


def _export_toktrail_copy(
    run_path: Path,
    *,
    session_id: str,
    started_at: datetime,
    enabled: bool,
) -> Path | None:
    if not enabled:
        return None
    started = started_at.astimezone(timezone.utc)
    export_path = (
        toktrail_export_dir()
        / started.strftime("%Y")
        / started.strftime("%m")
        / started.strftime("%d")
        / f"{session_id}.jsonl"
    )
    export_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copyfile(run_path, export_path)
    except OSError:
        return None
    return export_path


def _provider_name(result: RunResult) -> str | None:
    metadata = result.provider_metadata or {}
    for key in ("resolved_provider", "selected_provider", "provider"):
        value = metadata.get(key)
        if isinstance(value, str):
            return value
    return None


def _thinking_level(result: RunResult) -> str | None:
    metadata = result.provider_metadata or {}
    for key in ("effective_thinking", "thinking", "model_thinking"):
        value = metadata.get(key)
        if isinstance(value, str):
            return value
    return None


def _usage_total(usage: Any) -> int | None:
    parts = [
        usage.input_tokens,
        usage.output_tokens,
        usage.reasoning_tokens,
        usage.cache_read_tokens,
        usage.cache_write_tokens,
    ]
    values = [value for value in parts if isinstance(value, int)]
    if not values:
        return None
    return sum(values)
