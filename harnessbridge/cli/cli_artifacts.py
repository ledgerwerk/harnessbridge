from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from harnessbridge.errors import HarnessError
from harnessbridge.models import RunResult
from harnessbridge.rendering.cli import best_result_text
from harnessbridge.rendering.common import describe_stop_reason, summarize_result_events
from harnessbridge.rendering.output_v2 import (
    artifact_path_lines,
    compose_headline,
    result_artifact_commands,
    result_descriptor,
)


@dataclass(slots=True, frozen=True)
class ArtifactDestinations:
    stdout_transcript_path: str | None
    stderr_transcript_path: str | None
    event_transcript_path: str | None
    result_file_path: str | None
    final_message_file_path: str | None
    markdown_report_path: str | None


@dataclass(slots=True, frozen=True)
class OneShotArtifactLayout:
    artifact_dir_path: str
    prompt_file_path: str
    preview_file_path: str


def transcript_check(path: Path | None) -> tuple[bool, str]:
    if path is None:
        return True, "not configured"
    expanded_path = path.expanduser()
    parent = expanded_path.parent
    if not parent.exists() or not parent.is_dir():
        return False, f"parent directory does not exist: {parent}"
    if not os.access(parent, os.W_OK):
        return False, f"parent directory is not writable: {parent}"
    return True, str(expanded_path.resolve())


def transcript_dir_check(path: Path | None) -> tuple[bool, str]:
    if path is None:
        return True, "not configured"
    expanded_path = path.expanduser()
    parent = expanded_path.parent
    if not parent.exists() or not parent.is_dir():
        return False, f"parent directory does not exist: {parent}"
    if not os.access(parent, os.W_OK):
        return False, f"parent directory is not writable: {parent}"
    return True, str(expanded_path.resolve())


def artifact_file_check(path: Path | None) -> tuple[bool, str]:
    if path is None:
        return True, "not configured"
    return transcript_check(path)


def prepare_artifact_destinations(
    *,
    artifact_dir: Path | None,
    transcript_dir: Path | None,
    stdout_transcript_path: Path | None,
    stderr_transcript_path: Path | None,
    event_transcript_path: Path | None,
    result_file: Path | None,
    save_final_message_path: Path | None,
    markdown_report: Path | None,
) -> ArtifactDestinations:
    expanded_artifact_dir = artifact_dir.expanduser() if artifact_dir else None
    if expanded_artifact_dir is not None:
        if expanded_artifact_dir.exists() and not expanded_artifact_dir.is_dir():
            raise HarnessError(
                f"Artifact directory is not a directory: {expanded_artifact_dir}"
            )
        expanded_artifact_dir.mkdir(parents=True, exist_ok=True)
    expanded_transcript_dir = transcript_dir.expanduser() if transcript_dir else None
    if expanded_transcript_dir is None:
        expanded_transcript_dir = expanded_artifact_dir
    if expanded_transcript_dir is not None:
        ok, message = transcript_dir_check(expanded_transcript_dir)
        if not ok:
            raise HarnessError(f"Invalid transcript directory: {message}")
        expanded_transcript_dir.mkdir(parents=True, exist_ok=True)
    for path in (result_file, save_final_message_path, markdown_report):
        ok, message = artifact_file_check(path)
        if not ok:
            raise HarnessError(message)

    def resolve_path(path: Path | None) -> str | None:
        if path is None:
            return None
        return str(path.expanduser())

    return ArtifactDestinations(
        stdout_transcript_path=resolve_path(stdout_transcript_path)
        or transcript_dir_member(expanded_transcript_dir, "stdout.log"),
        stderr_transcript_path=resolve_path(stderr_transcript_path)
        or transcript_dir_member(expanded_transcript_dir, "stderr.log"),
        event_transcript_path=resolve_path(event_transcript_path)
        or transcript_dir_member(expanded_transcript_dir, "events.jsonl"),
        result_file_path=resolve_path(result_file)
        or transcript_dir_member(expanded_artifact_dir, "result.json"),
        final_message_file_path=resolve_path(save_final_message_path)
        or transcript_dir_member(expanded_artifact_dir, "final-message.txt"),
        markdown_report_path=resolve_path(markdown_report)
        or transcript_dir_member(expanded_artifact_dir, "report.md"),
    )


def prepare_one_shot_artifact_layout(
    artifact_dir: Path | None,
) -> OneShotArtifactLayout | None:
    if artifact_dir is None:
        return None
    expanded_artifact_dir = artifact_dir.expanduser()
    if expanded_artifact_dir.exists() and not expanded_artifact_dir.is_dir():
        raise HarnessError(
            f"Artifact directory is not a directory: {expanded_artifact_dir}"
        )
    expanded_artifact_dir.mkdir(parents=True, exist_ok=True)
    return OneShotArtifactLayout(
        artifact_dir_path=str(expanded_artifact_dir),
        prompt_file_path=str(expanded_artifact_dir / "prompt.txt"),
        preview_file_path=str(expanded_artifact_dir / "preview.json"),
    )


def write_result_artifacts(
    *,
    result: RunResult,
    payload: dict[str, Any],
    artifacts: ArtifactDestinations,
) -> list[str]:
    notices: list[str] = []
    if artifacts.result_file_path is not None:
        write_text_file(
            Path(artifacts.result_file_path),
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
        )
        notices.append(f"result file: {artifacts.result_file_path}")
    if artifacts.final_message_file_path is not None:
        result_text = best_result_text(result)
        contents = result_text or ""
        if contents and not contents.endswith("\n"):
            contents += "\n"
        write_text_file(Path(artifacts.final_message_file_path), contents)
        notices.append(f"final message file: {artifacts.final_message_file_path}")
    if artifacts.markdown_report_path is not None:
        write_text_file(
            Path(artifacts.markdown_report_path),
            _markdown_report_text(result),
        )
        notices.append(f"markdown report: {artifacts.markdown_report_path}")
    return notices


def write_preview_artifacts(
    *,
    layout: OneShotArtifactLayout | None,
    prompt_text: str,
    preview_payload: dict[str, Any],
) -> list[str]:
    if layout is None:
        return []
    contents = prompt_text
    if contents and not contents.endswith("\n"):
        contents += "\n"
    write_text_file(Path(layout.prompt_file_path), contents)
    write_text_file(
        Path(layout.preview_file_path),
        json.dumps(preview_payload, indent=2, sort_keys=True) + "\n",
    )
    return [
        f"prompt file: {layout.prompt_file_path}",
        f"preview file: {layout.preview_file_path}",
    ]


def transcript_dir_member(transcript_dir: Path | None, filename: str) -> str | None:
    if transcript_dir is None:
        return None
    return str(transcript_dir / filename)


def write_text_file(path: Path, contents: str) -> None:
    try:
        path.expanduser().write_text(contents, encoding="utf-8")
    except OSError as exc:
        raise HarnessError(f"Failed to write artifact file {path}: {exc}") from exc


def _markdown_report_text(result: RunResult) -> str:
    descriptor = result_descriptor(result.harness, result.resolved_model)
    lines = [
        "# harnessbridge report",
        "",
        "## Run summary",
        f"- Headline: {compose_headline(result.status.value.upper(), descriptor)}",
        f"- Harness: {result.harness}",
        f"- Status: {result.status.value}",
        f"- Duration: {result.duration_seconds:.1f}s",
        f"- Completion: {result.completion_method or 'unknown'}",
        f"- Stop: {describe_stop_reason(result)}",
    ]
    if result.resolved_model:
        lines.append(f"- Model: {result.resolved_model}")
    if result.resolved_agent_name:
        lines.append(f"- Agent: {result.resolved_agent_name}")
    if result.resolved_variant:
        lines.append(f"- Variant: {result.resolved_variant}")
    if result.cwd:
        lines.append(f"- CWD: {result.cwd}")
    if result.session_title:
        lines.append(f"- Session title: {result.session_title}")
    if result.session_id:
        lines.append(f"- Session id: {result.session_id}")

    metadata = result.provider_metadata or {}
    if isinstance(metadata, dict) and metadata:
        lines.extend(["", "## Provider metadata"])
        for key, value in metadata.items():
            lines.append(f"- {key}: {value}")

    summary = summarize_result_events(result)
    lines.extend(
        [
            "",
            "## Event summary",
            f"- Tool invocations: {summary['tool_invocations']}",
            f"- Session compacted: {'yes' if summary['compaction_occurred'] else 'no'}",
            f"- Session completed: {'yes' if summary['session_completed'] else 'no'}",
            f"- Stderr seen: {'yes' if summary['stderr_seen'] else 'no'}",
        ]
    )

    final_text = best_result_text(result)
    if final_text:
        lines.extend(["", "## Final output", "```text", final_text.rstrip(), "```"])

    transcript_lines = artifact_path_lines(
        [
            ("stdout transcript", result.stdout_transcript_path),
            ("stderr transcript", result.stderr_transcript_path),
            ("event transcript", result.event_transcript_path),
        ]
    )
    if transcript_lines:
        lines.extend(["", "## Transcripts"])
        lines.extend(f"- {line}" for line in transcript_lines)

    next_actions = result_artifact_commands(result)
    if next_actions:
        lines.extend(["", "## Next suggested commands"])
        lines.extend(f"- {command}" for command in next_actions)

    return "\n".join(lines).rstrip() + "\n"
