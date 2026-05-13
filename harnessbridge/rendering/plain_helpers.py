from __future__ import annotations

import json
from collections import Counter
from typing import Any, Literal

import typer

from harnessbridge.config import RuntimeConfig
from harnessbridge.models import AssistantFrame, RunResult, RunStatus, TokenUsage
from harnessbridge.rendering.common import (
    describe_stop_reason,
    event_name,
    find_event_text,
    iter_filtered_events,
    render_event_json,
    summarize_result_events,
)
from harnessbridge.rendering.human_sections import render_presentation_human
from harnessbridge.rendering.live import LiveRenderer
from harnessbridge.rendering.live_presentation import LivePresentationRenderer
from harnessbridge.rendering.markdown import render_presentation_markdown
from harnessbridge.rendering.output_v2 import (
    artifact_path_rows,
    compose_headline,
    next_action_section,
    result_artifact_commands,
    result_descriptor,
)
from harnessbridge.rendering.presentation_models import (
    PresentationDocument,
    PresentationRow,
    PresentationSection,
)
from harnessbridge.rendering.rich_optional import emit_rich_result

_ARTIFACT_NOTICE_LABELS = {
    "result file": "result file",
    "final message file": "final message file",
    "markdown report": "markdown report",
}


def emit_human_result(
    result: RunResult,
    runtime_config: RuntimeConfig,
    *,
    live_renderer: LiveRenderer | LivePresentationRenderer | None,
    structured_output: bool,
    show_events: bool = False,
    event_filter: frozenset[str] | None = None,
    hide_stdout: bool = False,
    use_rich: bool = False,
    verbosity: Literal["compact", "normal", "verbose"] = "normal",
    extra_notices: list[str] | None = None,
) -> None:
    document, stderr_output = build_result_document(
        result,
        runtime_config,
        live_renderer=live_renderer,
        structured_output=structured_output,
        show_events=show_events,
        event_filter=event_filter,
        hide_stdout=hide_stdout,
        verbosity=verbosity,
        extra_notices=extra_notices,
    )
    if use_rich and emit_rich_result(
        heading=document.heading,
        sections=[
            (section.title, _section_body(section)) for section in document.sections
        ],
        stderr_output=stderr_output,
    ):
        return
    typer.echo(render_presentation_human(document))
    if stderr_output is not None:
        typer.echo("", err=True)
        typer.echo("stderr:", err=True)
        typer.echo(stderr_output.rstrip(), err=True)


def emit_raw_result(
    result: RunResult,
    live_renderer: LiveRenderer | LivePresentationRenderer | None,
    *,
    hide_stdout: bool = False,
) -> None:
    stdout_output = stdout_output_text(
        result,
        live_renderer,
        hide_stdout=hide_stdout,
    )
    if stdout_output is not None:
        typer.echo(stdout_output.rstrip())

    stderr_output = stderr_output_text(result, live_renderer)
    if stderr_output is not None:
        typer.echo(stderr_output.rstrip(), err=True)


def emit_final_message_result(
    result: RunResult,
    live_renderer: LiveRenderer | LivePresentationRenderer | None,
    *,
    hide_stdout: bool = False,
) -> None:
    primary_output = render_result_body(
        result,
        live_renderer,
        hide_stdout=hide_stdout,
    )
    if primary_output is not None:
        typer.echo(primary_output.rstrip())

    stderr_output = stderr_output_text(result, live_renderer)
    if stderr_output is not None:
        typer.echo(stderr_output.rstrip(), err=True)


def render_result_markdown(
    result: RunResult,
    runtime_config: RuntimeConfig,
    *,
    live_renderer: LiveRenderer | LivePresentationRenderer | None,
    structured_output: bool,
    show_events: bool = False,
    event_filter: frozenset[str] | None = None,
    hide_stdout: bool = False,
    verbosity: Literal["compact", "normal", "verbose"] = "normal",
    extra_notices: list[str] | None = None,
) -> str:
    document, _stderr_output = build_result_document(
        result,
        runtime_config,
        live_renderer=live_renderer,
        structured_output=structured_output,
        show_events=show_events,
        event_filter=event_filter,
        hide_stdout=hide_stdout,
        verbosity=verbosity,
        extra_notices=extra_notices,
    )
    return render_presentation_markdown(document)


def build_result_document(
    result: RunResult,
    runtime_config: RuntimeConfig,
    *,
    live_renderer: LiveRenderer | LivePresentationRenderer | None,
    structured_output: bool,
    show_events: bool,
    event_filter: frozenset[str] | None,
    hide_stdout: bool,
    verbosity: Literal["compact", "normal", "verbose"],
    extra_notices: list[str] | None,
) -> tuple[PresentationDocument, str | None]:
    body = render_result_body(result, live_renderer, hide_stdout=hide_stdout)
    artifact_rows, remaining_notices = _artifact_rows(
        result,
        extra_notices=extra_notices,
    )
    event_summary = summarize_result_events(result)
    sections: list[PresentationSection] = [
        PresentationSection(
            "Run details",
            rows=tuple(
                row
                for row in _metadata_rows(
                    result,
                    runtime_config,
                    structured_output=structured_output,
                    verbosity=verbosity,
                )
                if row is not None
            ),
        ),
    ]
    usage_rows = _usage_rows(result.usage, result.usage_source)
    if usage_rows:
        sections.append(PresentationSection("Usage", rows=usage_rows))
    if verbosity == "verbose":
        sections.append(
            PresentationSection(
                "Event summary",
                rows=_event_summary_rows(result, event_summary),
            )
        )
    if verbosity != "compact":
        if artifact_rows:
            sections.append(PresentationSection("Artifacts", rows=artifact_rows))
        notices = _notice_lines(
            result,
            event_summary=event_summary,
            verbosity=verbosity,
            extra_notices=remaining_notices,
        )
        if notices:
            sections.append(
                PresentationSection(
                    "Notices",
                    lines=tuple(f"- {notice}" for notice in notices),
                )
            )
        next_commands = next_action_section(
            "Suggested commands",
            result_artifact_commands(result),
        )
        if next_commands is not None:
            sections.append(next_commands)
    if body is not None:
        sections.append(
            PresentationSection(
                (
                    "Final output"
                    if result.status == RunStatus.SUCCEEDED
                    else "Last meaningful output"
                ),
                body=body,
            )
        )
    raw_events = render_event_lines(
        result,
        show_events=show_events,
        event_filter=event_filter,
    )
    if raw_events:
        sections.append(PresentationSection("Events", lines=tuple(raw_events)))
    return (
        PresentationDocument(
            render_result_summary(result, runtime_config),
            tuple(sections),
        ),
        stderr_output_text(result, live_renderer),
    )


def render_result_summary(result: RunResult, runtime_config: RuntimeConfig) -> str:
    status = {
        RunStatus.SUCCEEDED: "SUCCESS",
        RunStatus.FAILED: "FAILED",
        RunStatus.TIMED_OUT: "TIMED OUT",
        RunStatus.INTERRUPTED: "INTERRUPTED",
        RunStatus.TERMINATED: "TERMINATED",
        RunStatus.LAUNCH_ERROR: "LAUNCH ERROR",
    }[result.status]
    resolved_model = result.resolved_model or runtime_config.model
    return compose_headline(status, result_descriptor(result.harness, resolved_model))


def render_result_body(
    result: RunResult,
    live_renderer: LiveRenderer | LivePresentationRenderer | None,
    *,
    hide_stdout: bool,
) -> str | None:
    if result.final_message:
        if live_renderer is None or not live_renderer.has_seen_text(
            result.final_message
        ):
            return result.final_message
    normalized_assistant_output = _normalized_assistant_output(result, live_renderer)
    if normalized_assistant_output is not None:
        return normalized_assistant_output
    if not hide_stdout and result.stdout:
        filtered_structured_output = _filtered_structured_live_output(
            result,
            live_renderer,
        )
        if filtered_structured_output is not None:
            return filtered_structured_output
        stdout_output = stdout_output_text(
            result,
            live_renderer,
            hide_stdout=hide_stdout,
        )
        if stdout_output is not None:
            return stdout_output
        if _structured_live_presentation_filter_active(result, live_renderer):
            if result.status != RunStatus.SUCCEEDED:
                return summarize_failure(result)
            return None
    return best_result_text(result)


def best_result_text(result: RunResult) -> str | None:
    if result.final_message:
        return result.final_message
    assistant_text = _best_assistant_frame_text(result.assistant_frames)
    if assistant_text is not None:
        return assistant_text
    if result.stdout:
        return result.stdout
    if result.status != RunStatus.SUCCEEDED:
        return summarize_failure(result)
    return None


def summarize_failure(result: RunResult) -> str | None:
    terminal_event = getattr(result, "terminal_event", None)
    if isinstance(terminal_event, dict):
        event_message = find_event_text(
            terminal_event,
            preferred_keys={"message", "error", "content", "output", "text"},
        )
        if event_message is not None:
            return event_message
    stderr_tail = last_nonempty_text(result.stderr)
    if stderr_tail is not None:
        return stderr_tail
    return last_nonempty_text(result.stdout)


def render_event_lines(
    result: RunResult,
    *,
    show_events: bool,
    event_filter: frozenset[str] | None,
) -> list[str]:
    if not show_events:
        return []
    return [
        render_event_json(event)
        for event in iter_filtered_events(result.events, event_filter=event_filter)
    ]


def stderr_output_text(
    result: RunResult,
    live_renderer: LiveRenderer | LivePresentationRenderer | None,
) -> str | None:
    if not result.stderr:
        return None
    if live_renderer is not None and live_renderer.stderr_streamed:
        return None
    return result.stderr


def stdout_output_text(
    result: RunResult,
    live_renderer: LiveRenderer | LivePresentationRenderer | None,
    *,
    hide_stdout: bool,
) -> str | None:
    if hide_stdout or not result.stdout:
        return None
    if live_renderer is not None and live_renderer.suppress_buffered_stdout():
        return None
    return result.stdout


def format_duration(duration_seconds: float) -> str:
    return f"{duration_seconds:.1f}s"


def format_stream_bytes(byte_count: int, *, truncated: bool) -> str:
    suffix = " (truncated)" if truncated else ""
    return f"{byte_count} bytes{suffix}"


def last_nonempty_text(text: str | None) -> str | None:
    if not text:
        return None
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return None
    return "\n".join(lines[-3:])


def _metadata_rows(
    result: RunResult,
    runtime_config: RuntimeConfig,
    *,
    structured_output: bool,
    verbosity: Literal["compact", "normal", "verbose"],
) -> tuple[PresentationRow | None, ...]:
    resolved_agent_name = result.resolved_agent_name or runtime_config.agent_name
    resolved_model = result.resolved_model or runtime_config.model or "default"
    resolved_variant = result.resolved_variant or runtime_config.variant
    prepared_rows: list[PresentationRow | None] = [
        _row("Duration", format_duration(result.duration_seconds)),
        _row("Completion", result.completion_method or "unknown"),
        _row("Stop", describe_stop_reason(result)),
        _optional_row("Prompt preview", _compact_preview(result.prompt, limit=120)),
        _optional_row("Response preview", result.output_preview),
    ]
    if verbosity != "compact":
        prepared_rows[0:0] = [
            _row("Harness", result.harness),
            _row("Model", resolved_model),
            _optional_row("Title", result.session_title),
            _optional_row("Session", result.session_id),
            _optional_row("CWD", result.cwd),
            _optional_row("Agent", resolved_agent_name),
            _optional_row("Variant", resolved_variant),
        ]
    if verbosity == "verbose":
        prepared_rows.extend(
            [
                _optional_row("Config root", result.resolved_primary_config_root),
                _optional_row("Template", result.resolved_prompt_template_file),
                _optional_row("Done file", result.done_file),
                _optional_row(
                    "Read roots",
                    ", ".join(result.read_roots) if result.read_roots else None,
                ),
                _optional_row(
                    "Write roots",
                    ", ".join(result.write_roots) if result.write_roots else None,
                ),
                (
                    _row("Commands", _command_summary(result.expanded_commands))
                    if result.expanded_commands
                    else None
                ),
            ]
        )
        prepared_rows.append(
            _row(
                "Structured",
                "yes" if (result.structured_output or structured_output) else "no",
            )
        )
        prepared_rows.extend(
            [
                _optional_row("Capture", result.capture_strategy),
                (
                    _row("Events", str(result.event_count))
                    if result.event_count is not None
                    else None
                ),
                (
                    _row(
                        "Stdout",
                        format_stream_bytes(
                            result.stdout_bytes,
                            truncated=result.stdout_truncated,
                        ),
                    )
                    if result.stdout_bytes is not None
                    else None
                ),
                (
                    _row(
                        "Stderr",
                        format_stream_bytes(
                            result.stderr_bytes,
                            truncated=result.stderr_truncated,
                        ),
                    )
                    if result.stderr_bytes is not None
                    else None
                ),
            ]
        )
        prepared_rows.extend(_provider_rows(result))
    if verbosity == "verbose":
        prepared_rows.extend(
            [
                _optional_row(
                    "PID",
                    str(result.pid) if result.pid is not None else None,
                ),
                _optional_row("Prompt hash", result.prompt_hash),
                _optional_row("Command", result.command_display),
            ]
        )
        if result.resolved_value_sources:
            prepared_rows.append(
                _row(
                    "Value sources",
                    "; ".join(
                        f"{key}: {_format_value_source(value)}"
                        for key, value in sorted(result.resolved_value_sources.items())
                    ),
                )
            )
    return tuple(prepared_rows)


def _usage_rows(
    usage: TokenUsage | None,
    usage_source: str | None,
) -> tuple[PresentationRow, ...]:
    if usage is None:
        return ()
    rows = [
        _optional_row(
            "Input tokens",
            str(usage.input_tokens) if usage.input_tokens is not None else None,
        ),
        _optional_row(
            "Output tokens",
            str(usage.output_tokens) if usage.output_tokens is not None else None,
        ),
        _optional_row(
            "Reasoning tokens",
            str(usage.reasoning_tokens) if usage.reasoning_tokens is not None else None,
        ),
        _optional_row(
            "Cache read tokens",
            (
                str(usage.cache_read_tokens)
                if usage.cache_read_tokens is not None
                else None
            ),
        ),
        _optional_row(
            "Cache write tokens",
            (
                str(usage.cache_write_tokens)
                if usage.cache_write_tokens is not None
                else None
            ),
        ),
        _optional_row(
            "Total tokens",
            str(usage.total_tokens) if usage.total_tokens is not None else None,
        ),
        _optional_row(
            "Cost input",
            str(usage.cost.input)
            if usage.cost is not None and usage.cost.input is not None
            else None,
        ),
        _optional_row(
            "Cost output",
            str(usage.cost.output)
            if usage.cost is not None and usage.cost.output is not None
            else None,
        ),
        _optional_row(
            "Cost cache read",
            str(usage.cost.cache_read)
            if usage.cost is not None and usage.cost.cache_read is not None
            else None,
        ),
        _optional_row(
            "Cost cache write",
            str(usage.cost.cache_write)
            if usage.cost is not None and usage.cost.cache_write is not None
            else None,
        ),
        _optional_row(
            "Cost total",
            str(usage.cost.total)
            if usage.cost is not None and usage.cost.total is not None
            else None,
        ),
        _optional_row("Source", usage_source),
    ]
    return tuple(row for row in rows if row is not None)


def _provider_rows(result: RunResult) -> tuple[PresentationRow | None, ...]:
    metadata = result.provider_metadata or {}
    if not isinstance(metadata, dict) or not metadata:
        return ()
    rows: list[PresentationRow | None] = []
    if result.harness == "opencode":
        if metadata.get("disable_autocompact") is not None:
            rows.append(
                _row(
                    "Autocompact",
                    (
                        "disabled"
                        if bool(metadata.get("disable_autocompact"))
                        else "enabled"
                    ),
                )
            )
        if metadata.get("disable_prune") is not None:
            rows.append(
                _row(
                    "Prune",
                    "disabled" if bool(metadata.get("disable_prune")) else "enabled",
                )
            )
        if "permission_json_set" in metadata:
            rows.append(
                _row(
                    "Permissions",
                    (
                        "injected"
                        if bool(metadata.get("permission_json_set"))
                        else "default"
                    ),
                )
            )
    for key, value in sorted(metadata.items()):
        if result.harness == "opencode" and key in {
            "disable_autocompact",
            "disable_prune",
            "permission_json_set",
        }:
            continue
        rows.append(_row(f"Provider / {key}", _display_object(value)))
    return tuple(rows)


def _event_summary_rows(
    result: RunResult,
    event_summary: dict[str, object],
) -> tuple[PresentationRow, ...]:
    counts = _event_counts(result)
    last_event = _last_meaningful_event(result)
    terminal_event = (
        event_name(result.terminal_event)
        or (
            result.normalized_terminal_event.name
            if result.normalized_terminal_event is not None
            else None
        )
        or "none"
    )
    rows = [
        _row("Events", str(result.event_count or 0)),
        _row(
            "Types",
            (
                ", ".join(f"{name}={count}" for name, count in counts.items())
                if counts
                else "none"
            ),
        ),
        _row("Last event", last_event),
        _row("Terminal event", terminal_event),
        _row("Tool invocations", str(event_summary["tool_invocations"])),
    ]
    if bool(event_summary["compaction_occurred"]):
        rows.append(_row("Compacted", "yes"))
    if bool(event_summary["session_completed"]):
        rows.append(_row("Session completed", "yes"))
    if bool(event_summary["stderr_seen"]) and result.status == RunStatus.SUCCEEDED:
        rows.append(_row("Stderr observed", "yes"))
    return tuple(rows)


def _notice_lines(
    result: RunResult,
    *,
    event_summary: dict[str, object],
    verbosity: Literal["compact", "normal", "verbose"],
    extra_notices: list[str],
) -> list[str]:
    notices: list[str] = []
    if result.status != RunStatus.SUCCEEDED:
        notices.append(
            "status="
            f"{result.status.value} completion={result.completion_method or 'unknown'}"
        )
        normalized_terminal_event = result.normalized_terminal_event
        if (
            normalized_terminal_event is not None
            and normalized_terminal_event.name is not None
        ):
            notices.append(f"terminal event: {normalized_terminal_event.name}")
        if verbosity == "verbose":
            stderr_preview = last_nonempty_text(result.stderr)
            if stderr_preview is not None:
                notices.append(f"stderr preview: {stderr_preview}")
            if result.stdout_truncated or result.stderr_truncated:
                notices.append("output: truncated")
    for warning in result.runtime_warnings or []:
        notices.append(warning)
    if (
        bool(event_summary["compaction_occurred"])
        and "session compacted" not in notices
    ):
        notices.append("session compacted")
    notices.extend(extra_notices)
    return notices


def _artifact_rows(
    result: RunResult,
    *,
    extra_notices: list[str] | None,
) -> tuple[tuple[PresentationRow, ...], list[str]]:
    rows = list(
        artifact_path_rows(
            [
                ("stdout transcript", result.stdout_transcript_path),
                ("stderr transcript", result.stderr_transcript_path),
                ("event transcript", result.event_transcript_path),
            ]
        )
    )
    remaining_notices: list[str] = []
    for notice in extra_notices or []:
        label, separator, value = notice.partition(": ")
        mapped_label = _ARTIFACT_NOTICE_LABELS.get(label)
        if separator and mapped_label is not None:
            rows.append(_row(mapped_label, value))
            continue
        remaining_notices.append(notice)
    return tuple(rows), remaining_notices


def _suggested_commands(result: RunResult) -> tuple[str, ...]:
    return result_artifact_commands(result)


def _event_counts(result: RunResult) -> dict[str, int]:
    counter: Counter[str] = Counter()
    for event in iter_filtered_events(result.events, event_filter=None):
        counter[event_name(event) or "unknown"] += 1
    return dict(sorted(counter.items()))


def _last_meaningful_event(result: RunResult) -> str:
    events = iter_filtered_events(result.events, event_filter=None)
    if not events:
        return "none"
    event = events[-1]
    name = event_name(event) or "unknown"
    text = find_event_text(
        event,
        preferred_keys={
            "message",
            "error",
            "content",
            "output",
            "text",
            "command",
            "cmd",
        },
        allow_plain_string=True,
    )
    if text is None:
        return name
    return f"{name}: {text}"


def _section_body(section: PresentationSection) -> str:
    lines = [f"- {row.label}: {row.value}" for row in section.rows]
    lines.extend(section.lines)
    if section.body is not None:
        if lines:
            lines.append("")
        lines.append(section.body.rstrip())
    return "\n".join(lines)


def _command_summary(expanded_commands: tuple[Any, ...]) -> str:
    names: list[str] = []
    seen: set[str] = set()
    for invocation in expanded_commands:
        name = f"/{invocation.name}"
        if name in seen:
            continue
        seen.add(name)
        names.append(name)
    if not names:
        return "0"
    return f"{len(expanded_commands)} ({', '.join(names)})"


def _format_value_source(value: dict[str, str | None]) -> str:
    origin = value.get("origin")
    if origin in {"cli", "default"}:
        return origin
    path = value.get("path") or "<unknown>"
    section = value.get("section")
    if origin == "command":
        if section:
            return f"{path} [{section}]"
        return path
    if section in {None, "top-level"}:
        return path
    return f"{path} [{section}]"


def _display_object(value: object) -> str:
    if value is None:
        return "none"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list | tuple):
        return ", ".join(str(item) for item in value) or "none"
    return str(value)


def _row(label: str, value: str) -> PresentationRow:
    return PresentationRow(label=label, value=value)


def _optional_row(label: str, value: str | None) -> PresentationRow | None:
    if value is None:
        return None
    return _row(label, value)


def _compact_preview(text: str, *, limit: int) -> str:
    normalized = " ".join(text.split())
    if len(normalized) <= limit:
        return normalized
    if limit <= 3:
        return "." * limit
    return normalized[: limit - 3] + "..."


def _normalized_assistant_output(
    result: RunResult,
    live_renderer: LiveRenderer | LivePresentationRenderer | None,
) -> str | None:
    text = _best_assistant_frame_text(result.assistant_frames)
    if text is None:
        return None
    if live_renderer is not None and live_renderer.has_seen_text(text):
        return None
    return text


def _best_assistant_frame_text(frames: list[AssistantFrame] | None) -> str | None:
    if not frames:
        return None
    for frame in reversed(frames):
        if frame.is_final and frame.text.strip():
            return frame.text
    for frame in reversed(frames):
        if frame.text.strip():
            return frame.text
    return None


def _structured_live_presentation_filter_active(
    result: RunResult,
    live_renderer: LiveRenderer | LivePresentationRenderer | None,
) -> bool:
    return (
        isinstance(live_renderer, LivePresentationRenderer)
        and result.harness in {"pi", "opencode"}
        and result.structured_output
    )


def _filtered_structured_live_output(
    result: RunResult,
    live_renderer: LiveRenderer | LivePresentationRenderer | None,
) -> str | None:
    if not _structured_live_presentation_filter_active(result, live_renderer):
        return None
    if not result.stdout:
        return None
    filtered_lines: list[str] = []
    for line in result.stdout.splitlines():
        parsed = _parse_json_line(line)
        if parsed is None:
            stripped = line.strip()
            if stripped and not stripped.startswith("{"):
                filtered_lines.append(stripped)
            continue
        extracted = _extract_structured_assistant_text(parsed, harness=result.harness)
        if extracted:
            _append_filtered_chunks(
                filtered_lines,
                extracted,
                harness=result.harness,
            )
    deduped: list[str] = []
    for value in filtered_lines:
        if deduped and deduped[-1] == value:
            continue
        deduped.append(value)
    if not deduped:
        return None
    return "\n".join(deduped[-6:])


def _parse_json_line(line: str) -> dict[str, object] | None:
    stripped = line.strip()
    if not stripped:
        return None
    try:
        payload = json.loads(stripped)
    except json.JSONDecodeError:
        return None
    if isinstance(payload, dict):
        return payload
    return None


def _extract_pi_assistant_text(payload: dict[str, object]) -> str | None:
    event_type = payload.get("type")
    if not isinstance(event_type, str):
        return None
    if event_type in {"session", "agent_start", "agent_end", "turn_start", "turn_end"}:
        return None
    if event_type == "message_end":
        return _assistant_message_text(payload.get("message"))
    if event_type == "message_update":
        # PI emits many snapshot-style message_update events where content is the
        # full partial assistant message. Final output should use message_end.
        return None
    if event_type == "message_start":
        return _assistant_message_text(payload.get("message"))
    if "error" in event_type or "fail" in event_type:
        error_text = find_event_text(payload, preferred_keys={"error", "message"})
        if error_text is not None:
            return error_text
    return None


def _extract_structured_assistant_text(
    payload: dict[str, object],
    *,
    harness: str,
) -> str | None:
    if harness == "pi":
        return _extract_pi_assistant_text(payload)
    if harness == "opencode":
        return _extract_opencode_assistant_text(payload)
    return None


def _extract_opencode_assistant_text(payload: dict[str, object]) -> str | None:
    event_type = payload.get("type")
    if not isinstance(event_type, str):
        return None
    if event_type in {"step_start", "step_finish"}:
        return None
    if event_type == "text":
        part = payload.get("part")
        if isinstance(part, dict):
            text = part.get("text")
            if isinstance(text, str):
                cleaned = text.strip()
                return cleaned or None
        return None
    if event_type == "tool_use":
        return _extract_opencode_tool_use(payload.get("part"))
    if "error" in event_type or "fail" in event_type:
        error_text = find_event_text(
            payload,
            preferred_keys={"error", "message", "text", "output"},
        )
        return error_text
    return None


def _extract_opencode_tool_use(value: object) -> str | None:
    if not isinstance(value, dict):
        return None
    if value.get("type") != "tool":
        return None
    state = value.get("state")
    if not isinstance(state, dict):
        return None
    lines: list[str] = []
    input_payload = state.get("input")
    if isinstance(input_payload, dict):
        command = input_payload.get("command")
        if isinstance(command, str) and command.strip():
            lines.append(f"$ {command.strip()}")
    output_payload = state.get("output")
    if isinstance(output_payload, str) and output_payload.strip():
        lines.extend(_limited_output_lines(output_payload))
    if not lines:
        metadata = state.get("metadata")
        if isinstance(metadata, dict):
            metadata_output = metadata.get("output")
            if isinstance(metadata_output, str) and metadata_output.strip():
                lines.extend(_limited_output_lines(metadata_output))
    if not lines:
        return None
    return "\n".join(lines)


def _assistant_message_text(value: object) -> str | None:
    if not isinstance(value, dict):
        return None
    if value.get("role") != "assistant":
        return None
    content = value.get("content")
    if not isinstance(content, list):
        return None
    chunks: list[str] = []
    for block in content:
        if not isinstance(block, dict):
            continue
        block_type = block.get("type")
        if block_type == "thinking":
            continue
        for key in ("text", "output_text", "content", "delta"):
            candidate = block.get(key)
            if isinstance(candidate, str) and candidate.strip():
                chunks.append(candidate.strip())
                break
    if not chunks:
        return None
    return "\n".join(chunks)


def _append_filtered_chunks(
    items: list[str],
    value: str,
    *,
    harness: str,
) -> None:
    for chunk in value.splitlines():
        normalized = chunk.strip()
        if not normalized:
            continue
        if harness == "pi":
            _append_pi_progressive_chunk(items, normalized)
            continue
        items.append(normalized)


def _append_pi_progressive_chunk(items: list[str], value: str) -> None:
    if not items:
        items.append(value)
        return
    previous = items[-1]
    if value == previous:
        return
    # PI emits assistant partial snapshots where each update extends the prior line.
    if value.startswith(previous) and len(value) > len(previous):
        items[-1] = value
        return
    items.append(value)


def _limited_output_lines(text: str, *, max_lines: int = 3) -> list[str]:
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    if not lines:
        return []
    tail = lines[-max_lines:]
    return [line if len(line) <= 200 else f"{line[:197]}..." for line in tail]
