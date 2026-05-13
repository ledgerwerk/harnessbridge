from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from harnessbridge.errors import LaunchError
from harnessbridge.models import SessionCleanup, SessionMode


def persist_copilot_session_metadata(
    *,
    selected_harness: str,
    prepared: Any,
    runtime_config: Any,
    run_cwd: str | None,
    started_at: datetime,
    finished_at: datetime,
    prompt_hash: str,
    resolved_session_id: str | None,
    resolved_session_title: str | None,
    registered_run_id: str | None,
    default_copilot_home: Callable[[Path | None], Path | None],
    copilot_session_state_root: Callable[[Path | str], Path],
    newest_copilot_session_dir: Callable[..., Path | None],
    read_copilot_session_metadata: Callable[[Path | str], dict[str, Any] | None],
    write_copilot_session_metadata: Callable[[Path | str, dict[str, Any]], None],
    update_registered_run_metadata: Callable[..., None],
    logger: logging.Logger,
) -> tuple[str | None, str | None]:
    if selected_harness != "copilot":
        return resolved_session_id, resolved_session_title

    copilot_home = prepared.synthesized_harness_env.get("COPILOT_HOME")
    if copilot_home is None and prepared.resolved_primary_config_root is not None:
        derived_home = default_copilot_home(Path(prepared.resolved_primary_config_root))
        if derived_home is not None:
            copilot_home = str(derived_home)
    if copilot_home is None:
        return resolved_session_id, resolved_session_title

    session_dir = None
    if resolved_session_id is not None:
        candidate = copilot_session_state_root(copilot_home) / resolved_session_id
        if candidate.exists() and candidate.is_dir():
            session_dir = candidate
    if session_dir is None:
        session_dir = newest_copilot_session_dir(
            copilot_home=copilot_home,
            started_at=started_at.timestamp(),
            finished_at=finished_at.timestamp(),
        )
    if session_dir is None:
        return resolved_session_id, resolved_session_title

    session_id = resolved_session_id or session_dir.name
    existing_metadata = read_copilot_session_metadata(session_dir) or {}
    session_title = (
        resolved_session_title
        or (
            existing_metadata.get("title")
            if isinstance(existing_metadata.get("title"), str)
            else None
        )
        or prepared.session_title
    )
    metadata = dict(existing_metadata)
    metadata.update(
        {
            "session_id": session_id,
            "title": session_title,
            "created_by_harnessbridge": True,
            "prompt_hash": prompt_hash,
            "cwd": run_cwd,
            "model": runtime_config.model,
            "started_at": metadata.get("started_at") or started_at.isoformat(),
            "updated_at": finished_at.isoformat(),
        }
    )
    try:
        write_copilot_session_metadata(session_dir, metadata)
    except OSError:
        logger.exception(
            "Failed to persist Copilot session metadata for %s",
            session_dir,
        )

    if registered_run_id is not None:
        update: dict[str, str] = {"session_id": session_id}
        if session_title is not None:
            update["session_title"] = session_title
        update_registered_run_metadata(registered_run_id, **update)
    return session_id, session_title


def cleanup_native_session_for_harnessbridge_mode(
    *,
    selected_harness: str,
    session_mode: SessionMode,
    prepared: Any,
    resolved_session_id: str | None,
    default_copilot_home: Callable[[Path | None], Path | None],
    delete_opencode_session: Callable[[str], None],
    delete_copilot_session: Callable[..., None],
    logger: logging.Logger,
) -> SessionCleanup:
    cleanup = SessionCleanup(
        requested=session_mode == "harnessbridge",
        mode=session_mode,
        performed=False,
        deleted=False,
    )
    if session_mode != "harnessbridge":
        return cleanup
    if selected_harness == "opencode":
        if resolved_session_id is None:
            return cleanup
        try:
            delete_opencode_session(resolved_session_id)
        except LaunchError as exc:
            logger.exception(
                "Failed to delete OpenCode session %s for harnessbridge mode",
                resolved_session_id,
            )
            return SessionCleanup(
                requested=True,
                mode=session_mode,
                performed=True,
                deleted=False,
                warning=(
                    "failed to delete OpenCode session "
                    f"{resolved_session_id}: {exc}"
                ),
            )
        return SessionCleanup(
            requested=True,
            mode=session_mode,
            performed=True,
            deleted=True,
        )
    if selected_harness != "copilot":
        return cleanup

    copilot_home = prepared.synthesized_harness_env.get("COPILOT_HOME")
    if copilot_home is None and prepared.resolved_primary_config_root is not None:
        derived_home = default_copilot_home(Path(prepared.resolved_primary_config_root))
        if derived_home is not None:
            copilot_home = str(derived_home)
    if copilot_home is None or resolved_session_id is None:
        return cleanup
    try:
        delete_copilot_session(
            copilot_home=copilot_home,
            session_id=resolved_session_id,
        )
    except (LaunchError, OSError) as exc:
        logger.exception(
            "Failed to delete Copilot session %s for harnessbridge mode",
            resolved_session_id,
        )
        return SessionCleanup(
            requested=True,
            mode=session_mode,
            performed=True,
            deleted=False,
            warning=(
                "failed to delete Copilot session "
                f"{resolved_session_id}: {exc}"
            ),
        )
    return SessionCleanup(
        requested=True,
        mode=session_mode,
        performed=True,
        deleted=True,
    )
