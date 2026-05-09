from __future__ import annotations

import shlex
from collections.abc import Mapping, Sequence

from harnessbridge.models import RunResult, RunStatus
from harnessbridge.next_steps import NextStep, resolve_next_steps
from harnessbridge.rendering.presentation_models import (
    PresentationRow,
    PresentationSection,
)

_ARTIFACT_FILE_ORDER = (
    "result",
    "report",
    "metadata",
    "preview",
    "prompt",
    "composed_prompt",
    "stdout",
    "stderr",
    "events",
    "git_diffstat",
)


def compose_headline(*parts: str | None) -> str:
    return "  ".join(part.strip() for part in parts if part and part.strip())


def result_descriptor(harness: str, model: str | None) -> str:
    return harness if not model else f"{harness}/{model}"


def artifact_path_rows(
    entries: Sequence[tuple[str, str | None]],
) -> tuple[PresentationRow, ...]:
    return tuple(
        PresentationRow(label=label, value=path)
        for label, path in entries
        if path is not None
    )


def artifact_path_lines(entries: Sequence[tuple[str, str | None]]) -> list[str]:
    return [f"{label}: {path}" for label, path in entries if path is not None]


def bundle_artifact_summary_lines(summary: Mapping[str, object] | None) -> list[str]:
    if summary is None:
        return ["Bundle dir: none", "File count: 0"]
    lines = [
        f"Bundle dir: {summary.get('bundle_dir') or 'none'}",
        f"File count: {summary.get('file_count') or 0}",
    ]
    files = summary.get("files")
    if isinstance(files, dict):
        for key in _ARTIFACT_FILE_ORDER:
            value = files.get(key)
            if isinstance(value, str):
                lines.append(f"{key}: {value}")
    return lines


def change_digest_lines(
    summary: Mapping[str, object] | None,
    *,
    execution_repo: str | None = None,
    status_limit: int = 5,
) -> list[str]:
    repo = execution_repo or "none"
    changed_files = 0
    by_type_text = "none"
    diffstat_path: str | None = None
    diffstat_summary: str | None = None
    status_lines: list[str] = []
    if summary is not None:
        repo = str(summary.get("repo") or execution_repo or "none")
        changed = summary.get("changed_files")
        changed_files = changed if isinstance(changed, int) else 0
        by_type = summary.get("by_type")
        if isinstance(by_type, dict) and by_type:
            by_type_text = ", ".join(
                f"{key}={value}" for key, value in sorted(by_type.items())
            )
        diffstat_path_value = summary.get("diffstat_path")
        if isinstance(diffstat_path_value, str):
            diffstat_path = diffstat_path_value
        diffstat = summary.get("diffstat")
        if isinstance(diffstat, str) and diffstat.strip():
            diffstat_summary = diffstat.strip().splitlines()[0]
        raw_status_lines = summary.get("status_lines")
        if isinstance(raw_status_lines, list):
            status_lines = [
                line
                for line in raw_status_lines[:status_limit]
                if isinstance(line, str)
            ]
    lines = [
        f"Execution repo: {repo}",
        f"Changed files: {changed_files}",
        f"By type: {by_type_text}",
    ]
    if diffstat_path is not None:
        lines.append(f"Diffstat: {diffstat_path}")
    elif diffstat_summary is not None:
        lines.append(f"Diffstat summary: {diffstat_summary}")
    lines.extend(f"Status: {line}" for line in status_lines)
    return lines


def next_action_commands(
    candidates: Sequence[NextStep | str | None],
    *,
    limit: int = 5,
) -> tuple[str, ...]:
    return tuple(resolve_next_steps(candidates, limit=limit)[1])


def next_action_section(
    title: str,
    candidates: Sequence[NextStep | str | None],
    *,
    limit: int = 5,
) -> PresentationSection | None:
    commands = next_action_commands(candidates, limit=limit)
    if not commands:
        return None
    return PresentationSection(
        title=title,
        lines=tuple(f"- {command}" for command in commands),
    )


def result_artifact_commands(result: RunResult) -> tuple[str, ...]:
    candidates: list[str] = []
    if result.event_transcript_path is not None:
        candidates.append(
            f"harnessbridge replay {shlex.quote(result.event_transcript_path)}"
        )
    if result.stdout_transcript_path is not None:
        candidates.append(f"tail -n 40 {shlex.quote(result.stdout_transcript_path)}")
    if (
        result.status != RunStatus.SUCCEEDED
        and result.stderr_transcript_path is not None
    ):
        candidates.append(f"tail -n 40 {shlex.quote(result.stderr_transcript_path)}")
    return next_action_commands(candidates)
