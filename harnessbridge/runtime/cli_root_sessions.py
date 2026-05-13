from __future__ import annotations

import json
from typing import Any

import typer

from harnessbridge.errors import HarnessError
from harnessbridge.paths import (
    display_path,
    harnessbridge_home,
    session_index_path,
    session_runs_dir,
    sessions_dir,
    toktrail_export_dir,
)


def harnessbridge_sessions_path(
    *,
    ctx: typer.Context,
    options_from_context: Any,
    utility_json_requested: Any,
) -> None:
    options = options_from_context(ctx)
    payload = {
        "home": str(harnessbridge_home()),
        "sessions": str(sessions_dir()),
        "runs": str(session_runs_dir()),
        "index": str(session_index_path()),
        "toktrail_export": str(toktrail_export_dir()),
    }
    if utility_json_requested(options):
        typer.echo(json.dumps(payload))
        return
    typer.echo(f"home: {display_path(payload['home'])}")
    typer.echo(f"sessions: {display_path(payload['sessions'])}")
    typer.echo(f"runs: {display_path(payload['runs'])}")
    typer.echo(f"index: {display_path(payload['index'])}")
    typer.echo(f"toktrail_export: {display_path(payload['toktrail_export'])}")


def opencode_sessions_list(
    *,
    ctx: typer.Context,
    max_count: int | None,
    options_from_context: Any,
    list_opencode_sessions: Any,
    emit_error: Any,
    utility_json_requested: Any,
    opencode_session_payload: Any,
) -> None:
    options = options_from_context(ctx)
    try:
        sessions = list_opencode_sessions(max_count=max_count)
    except HarnessError as exc:
        emit_error(str(exc), json_output=utility_json_requested(options))
        raise typer.Exit(code=1) from exc

    payload = [opencode_session_payload(session) for session in sessions]
    if utility_json_requested(options):
        typer.echo(json.dumps(payload))
        return
    if not payload:
        typer.echo("no opencode sessions")
        return
    for entry in payload:
        typer.echo(f"{entry['session_id']} {entry['title']}")


def opencode_sessions_delete(
    *,
    ctx: typer.Context,
    session_id: str,
    yes: bool,
    options_from_context: Any,
    delete_opencode_session: Any,
    emit_error: Any,
    utility_json_requested: Any,
) -> None:
    options = options_from_context(ctx)
    if not yes:
        emit_error(
            "Refusing to delete OpenCode sessions without --yes.",
            json_output=utility_json_requested(options),
        )
        raise typer.Exit(code=1)
    try:
        delete_opencode_session(session_id)
    except HarnessError as exc:
        emit_error(str(exc), json_output=utility_json_requested(options))
        raise typer.Exit(code=1) from exc

    payload = {"deleted": True, "session_id": session_id}
    if utility_json_requested(options):
        typer.echo(json.dumps(payload))
        return
    typer.echo(f"deleted {session_id}")


def opencode_sessions_clear_harnessbridge(
    *,
    ctx: typer.Context,
    prefix: str | None,
    strict: bool,
    yes: bool,
    options_from_context: Any,
    resolved_opencode_title_prefix: Any,
    emit_error: Any,
    utility_json_requested: Any,
    clear_opencode_sessions: Any,
) -> None:
    options = options_from_context(ctx)
    try:
        resolved_prefix = prefix or resolved_opencode_title_prefix(options)
    except HarnessError as exc:
        emit_error(str(exc), json_output=utility_json_requested(options))
        raise typer.Exit(code=1) from exc
    if resolved_prefix is None:
        emit_error(
            "No OpenCode title prefix is configured; pass --prefix to clear "
            "explicitly.",
            json_output=utility_json_requested(options),
        )
        raise typer.Exit(code=1)
    clear_opencode_sessions(ctx, prefix=resolved_prefix, strict=strict, yes=yes)


def copilot_sessions_list(
    *,
    ctx: typer.Context,
    max_count: int | None,
    options_from_context: Any,
    list_copilot_sessions: Any,
    resolved_copilot_home: Any,
    emit_error: Any,
    utility_json_requested: Any,
    copilot_session_payload: Any,
) -> None:
    options = options_from_context(ctx)
    try:
        sessions = list_copilot_sessions(
            copilot_home=resolved_copilot_home(options),
            max_count=max_count,
        )
    except HarnessError as exc:
        emit_error(str(exc), json_output=utility_json_requested(options))
        raise typer.Exit(code=1) from exc

    payload = [copilot_session_payload(session) for session in sessions]
    if utility_json_requested(options):
        typer.echo(json.dumps(payload))
        return
    if not payload:
        typer.echo("no copilot sessions")
        return
    for entry in payload:
        typer.echo(f"{entry['session_id']} {entry['title']}")


def copilot_sessions_delete(
    *,
    ctx: typer.Context,
    session_id: str,
    yes: bool,
    options_from_context: Any,
    delete_copilot_session: Any,
    resolved_copilot_home: Any,
    emit_error: Any,
    utility_json_requested: Any,
) -> None:
    options = options_from_context(ctx)
    if not yes:
        emit_error(
            "Refusing to delete Copilot sessions without --yes.",
            json_output=utility_json_requested(options),
        )
        raise typer.Exit(code=1)
    try:
        delete_copilot_session(
            copilot_home=resolved_copilot_home(options),
            session_id=session_id,
        )
    except HarnessError as exc:
        emit_error(str(exc), json_output=utility_json_requested(options))
        raise typer.Exit(code=1) from exc

    payload = {"deleted": True, "session_id": session_id}
    if utility_json_requested(options):
        typer.echo(json.dumps(payload))
        return
    typer.echo(f"deleted {session_id}")


def copilot_sessions_clear_harnessbridge(
    *,
    ctx: typer.Context,
    prefix: str | None,
    strict: bool,
    yes: bool,
    options_from_context: Any,
    resolved_copilot_title_prefix: Any,
    emit_error: Any,
    utility_json_requested: Any,
    clear_copilot_sessions: Any,
) -> None:
    options = options_from_context(ctx)
    try:
        resolved_prefix = prefix or resolved_copilot_title_prefix(options)
    except HarnessError as exc:
        emit_error(str(exc), json_output=utility_json_requested(options))
        raise typer.Exit(code=1) from exc
    if resolved_prefix is None:
        emit_error(
            "No Copilot title prefix is configured; pass --prefix to clear explicitly.",
            json_output=utility_json_requested(options),
        )
        raise typer.Exit(code=1)
    clear_copilot_sessions(ctx, prefix=resolved_prefix, strict=strict, yes=yes)


def clear_opencode_sessions(
    *,
    ctx: typer.Context,
    prefix: str,
    strict: bool,
    yes: bool,
    options_from_context: Any,
    list_opencode_sessions: Any,
    delete_opencode_session: Any,
    opencode_session_matches_prefix: Any,
    utility_json_requested: Any,
    opencode_session_payload: Any,
    emit_error: Any,
) -> None:
    options = options_from_context(ctx)
    if not yes:
        emit_error(
            "Refusing to delete OpenCode sessions without --yes.",
            json_output=utility_json_requested(options),
        )
        raise typer.Exit(code=1)

    try:
        sessions = list_opencode_sessions()
    except HarnessError as exc:
        emit_error(str(exc), json_output=utility_json_requested(options))
        raise typer.Exit(code=1) from exc

    deleted: list[dict[str, object]] = []
    skipped: list[dict[str, object]] = []
    for session in sessions:
        payload = opencode_session_payload(session)
        if not opencode_session_matches_prefix(session, prefix=prefix, strict=strict):
            skipped.append(payload)
            continue
        try:
            delete_opencode_session(session.session_id)
        except HarnessError as exc:
            emit_error(str(exc), json_output=utility_json_requested(options))
            raise typer.Exit(code=1) from exc
        deleted.append(payload)

    payload = {
        "prefix": prefix,
        "strict": strict,
        "deleted": deleted,
        "skipped": skipped,
    }
    if utility_json_requested(options):
        typer.echo(json.dumps(payload))
        return
    typer.echo(
        f"deleted {len(deleted)} opencode session(s) for prefix {prefix!r}"
        + (" in strict mode" if strict else "")
    )
    for entry in deleted:
        typer.echo(f"- {entry['session_id']} {entry['title']}")
    if skipped:
        typer.echo(f"skipped {len(skipped)} session(s)")


def clear_copilot_sessions(
    *,
    ctx: typer.Context,
    prefix: str,
    strict: bool,
    yes: bool,
    options_from_context: Any,
    resolved_copilot_home: Any,
    list_copilot_sessions: Any,
    delete_copilot_session: Any,
    copilot_session_matches_prefix: Any,
    utility_json_requested: Any,
    copilot_session_payload: Any,
    emit_error: Any,
) -> None:
    options = options_from_context(ctx)
    if not yes:
        emit_error(
            "Refusing to delete Copilot sessions without --yes.",
            json_output=utility_json_requested(options),
        )
        raise typer.Exit(code=1)

    try:
        copilot_home = resolved_copilot_home(options)
        sessions = list_copilot_sessions(copilot_home=copilot_home)
    except HarnessError as exc:
        emit_error(str(exc), json_output=utility_json_requested(options))
        raise typer.Exit(code=1) from exc

    deleted: list[dict[str, object]] = []
    skipped: list[dict[str, object]] = []
    for session in sessions:
        payload = copilot_session_payload(session)
        if not copilot_session_matches_prefix(session, prefix=prefix, strict=strict):
            skipped.append(payload)
            continue
        try:
            delete_copilot_session(
                copilot_home=copilot_home, session_id=session.session_id
            )
        except HarnessError as exc:
            emit_error(str(exc), json_output=utility_json_requested(options))
            raise typer.Exit(code=1) from exc
        deleted.append(payload)

    payload = {
        "prefix": prefix,
        "strict": strict,
        "deleted": deleted,
        "skipped": skipped,
    }
    if utility_json_requested(options):
        typer.echo(json.dumps(payload))
        return
    typer.echo(
        f"deleted {len(deleted)} copilot session(s) for prefix {prefix!r}"
        + (" in strict mode" if strict else "")
    )
    for entry in deleted:
        typer.echo(f"- {entry['session_id']} {entry['title']}")
    if skipped:
        typer.echo(f"skipped {len(skipped)} session(s)")
