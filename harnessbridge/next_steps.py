from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(slots=True, frozen=True)
class NextStep:
    command: str
    reason: str | None = None
    profile: str | None = None


def next_step(
    command: str | None,
    *,
    reason: str | None = None,
    profile: str | None = None,
) -> NextStep | None:
    if command is None:
        return None
    normalized = command.strip()
    if not normalized:
        return None
    return NextStep(command=normalized, reason=reason, profile=profile)


def resolve_next_steps(
    candidates: Sequence[NextStep | str | None],
    *,
    limit: int = 5,
) -> tuple[NextStep | None, list[str]]:
    primary: NextStep | None = None
    commands: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        normalized = _normalize_candidate(candidate)
        if normalized is None or normalized.command in seen:
            continue
        seen.add(normalized.command)
        if primary is None:
            primary = normalized
        commands.append(normalized.command)
        if len(commands) >= limit:
            break
    return primary, commands


def suggested_commands(commands: Sequence[NextStep | str | None]) -> list[str]:
    return resolve_next_steps(commands)[1]


def extend_suggested_command_lines(
    lines: list[str],
    commands: Sequence[NextStep | str | None],
    *,
    heading: str = "Next suggested commands",
) -> None:
    resolved = suggested_commands(commands)
    if not resolved:
        return
    lines.extend(["", heading])
    lines.extend(f"- {command}" for command in resolved)


def _normalize_candidate(candidate: NextStep | str | None) -> NextStep | None:
    if isinstance(candidate, NextStep):
        return next_step(
            candidate.command,
            reason=candidate.reason,
            profile=candidate.profile,
        )
    return next_step(candidate)
