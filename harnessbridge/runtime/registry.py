from __future__ import annotations

import json
import logging
import os
import signal
import socket
import tempfile
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from harnessbridge.errors import HarnessError

logger = logging.getLogger(__name__)

REGISTRY_TERMINATE_GRACE_SECONDS = 2.0
REGISTRY_KILL_GRACE_SECONDS = 2.0


@dataclass(slots=True, frozen=True)
class RegisteredRun:
    run_id: str
    pid: int
    pgid: int
    parent_pid: int
    harness: str
    command: list[str]
    cwd: str | None
    started_at: str
    prompt_hash: str | None
    provider: str | None
    session_id: str | None
    session_title: str | None
    hostname: str
    registry_path: str


@dataclass(slots=True, frozen=True)
class ListedRun:
    run_id: str
    pid: int
    pgid: int
    parent_pid: int
    harness: str
    command: list[str]
    cwd: str | None
    started_at: str
    prompt_hash: str | None
    provider: str | None
    session_id: str | None
    session_title: str | None
    hostname: str
    registry_path: str
    state: Literal["running", "stale", "dead"]
    age_seconds: float | None


def register_active_run(
    *,
    pid: int,
    pgid: int,
    harness: str,
    command: list[str],
    cwd: str | None,
    prompt_hash: str | None,
    provider: str | None = None,
    session_id: str | None = None,
    session_title: str | None = None,
    started_at: datetime,
) -> RegisteredRun | None:
    try:
        runs_dir = runtime_runs_dir(create=True)
    except OSError:
        logger.exception("Failed to create runtime registry directory")
        return None
    run_id = uuid.uuid4().hex
    registry_path = runs_dir / f"{run_id}.json"
    parent_pid = os.getpid()
    started_at_iso = started_at.isoformat()
    hostname = socket.gethostname()
    payload = {
        "run_id": run_id,
        "pid": pid,
        "pgid": pgid,
        "parent_pid": parent_pid,
        "harness": harness,
        "command": command,
        "cwd": cwd,
        "started_at": started_at_iso,
        "prompt_hash": prompt_hash,
        "provider": provider,
        "session_id": session_id,
        "session_title": session_title,
        "hostname": hostname,
    }
    try:
        _write_registry_payload(registry_path, payload)
    except OSError:
        logger.exception("Failed to write runtime registry entry %s", registry_path)
        return None
    return RegisteredRun(
        run_id=run_id,
        pid=pid,
        pgid=pgid,
        parent_pid=parent_pid,
        harness=harness,
        command=list(command),
        cwd=cwd,
        started_at=started_at_iso,
        prompt_hash=prompt_hash,
        provider=provider,
        session_id=session_id,
        session_title=session_title,
        hostname=hostname,
        registry_path=str(registry_path),
    )


def unregister_active_run(registry_path: str | None) -> None:
    if registry_path is None:
        return
    path = Path(registry_path)
    try:
        path.unlink()
    except FileNotFoundError:
        return
    except OSError:
        logger.exception("Failed to remove runtime registry entry %s", path)


def list_registered_runs() -> list[ListedRun]:
    runs_dir = runtime_runs_dir(create=False)
    if not runs_dir.exists():
        return []
    listed: list[ListedRun] = []
    for path in sorted(runs_dir.glob("*.json")):
        run = _load_registered_run(path)
        if run is None:
            continue
        listed.append(_describe_registered_run(run))
    return listed


def get_registered_run(run_id: str) -> ListedRun | None:
    for run in list_registered_runs():
        if run.run_id == run_id:
            return run
    return None


def update_registered_run_metadata(run_id: str, **fields: object) -> None:
    path = runtime_runs_dir(create=False) / f"{run_id}.json"
    if not path.exists():
        return
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        logger.exception("Failed to read runtime registry entry %s", path)
        return
    if not isinstance(payload, dict):
        logger.warning("Ignoring non-object runtime registry entry %s", path)
        return
    for key in ("provider", "session_id", "session_title"):
        if key in fields:
            payload[key] = fields[key]
    try:
        _write_registry_payload(path, payload)
    except OSError:
        logger.exception("Failed to update runtime registry entry %s", path)


def stop_registered_run(
    run_id: str,
    *,
    terminate_grace_seconds: float = REGISTRY_TERMINATE_GRACE_SECONDS,
    kill_grace_seconds: float = REGISTRY_KILL_GRACE_SECONDS,
) -> dict[str, Any]:
    run = get_registered_run(run_id)
    if run is None:
        raise HarnessError(f"Unknown run id: {run_id}")
    stop_method = stop_registered_process_group(
        run.pgid,
        terminate_grace_seconds=terminate_grace_seconds,
        kill_grace_seconds=kill_grace_seconds,
    )
    refreshed = _refresh_listed_run(run)
    if refreshed.state == "dead":
        unregister_active_run(refreshed.registry_path)
    payload = asdict(refreshed)
    payload["stop_method"] = stop_method
    return payload


def cleanup_stale_runs(
    *,
    terminate_grace_seconds: float = REGISTRY_TERMINATE_GRACE_SECONDS,
    kill_grace_seconds: float = REGISTRY_KILL_GRACE_SECONDS,
) -> list[dict[str, Any]]:
    cleaned: list[dict[str, Any]] = []
    for run in list_registered_runs():
        if run.state == "running":
            continue
        stop_method = "exit"
        if run.state == "stale":
            stop_method = stop_registered_process_group(
                run.pgid,
                terminate_grace_seconds=terminate_grace_seconds,
                kill_grace_seconds=kill_grace_seconds,
            )
        refreshed = _refresh_listed_run(run)
        if refreshed.state == "dead":
            unregister_active_run(refreshed.registry_path)
        payload = asdict(refreshed)
        payload["stop_method"] = stop_method
        cleaned.append(payload)
    return cleaned


def runtime_runs_dir(*, create: bool) -> Path:
    base_dir = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    runs_dir = Path(base_dir).expanduser() / "harnessbridge" / "runs"
    if create:
        runs_dir.mkdir(parents=True, exist_ok=True)
    return runs_dir


def stop_registered_process_group(
    pgid: int,
    *,
    terminate_grace_seconds: float,
    kill_grace_seconds: float,
) -> Literal["exit", "sigterm", "sigkill"]:
    if not process_group_is_alive(pgid):
        return "exit"
    os.killpg(pgid, signal.SIGTERM)
    if _wait_for_process_group_exit(pgid, terminate_grace_seconds):
        return "sigterm"
    os.killpg(pgid, signal.SIGKILL)
    if _wait_for_process_group_exit(pgid, kill_grace_seconds):
        return "sigkill"
    raise HarnessError(f"Failed to stop process group {pgid}.")


def process_exists(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def process_group_is_alive(pgid: int) -> bool:
    if pgid <= 0:
        return False
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _wait_for_process_group_exit(pgid: int, timeout_seconds: float) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if not process_group_is_alive(pgid):
            return True
        time.sleep(0.05)
    return not process_group_is_alive(pgid)


def _describe_registered_run(run: RegisteredRun) -> ListedRun:
    pgid_alive = process_group_is_alive(run.pgid)
    pid_alive = process_exists(run.pid)
    parent_alive = process_exists(run.parent_pid)
    if pgid_alive and not parent_alive:
        state: Literal["running", "stale", "dead"] = "stale"
    elif pgid_alive or pid_alive:
        state = "running"
    else:
        state = "dead"
    return ListedRun(
        run_id=run.run_id,
        pid=run.pid,
        pgid=run.pgid,
        parent_pid=run.parent_pid,
        harness=run.harness,
        command=list(run.command),
        cwd=run.cwd,
        started_at=run.started_at,
        prompt_hash=run.prompt_hash,
        provider=run.provider,
        session_id=run.session_id,
        session_title=run.session_title,
        hostname=run.hostname,
        registry_path=run.registry_path,
        state=state,
        age_seconds=_age_seconds(run.started_at),
    )


def _refresh_listed_run(run: ListedRun) -> ListedRun:
    return _describe_registered_run(
        RegisteredRun(
            run_id=run.run_id,
            pid=run.pid,
            pgid=run.pgid,
            parent_pid=run.parent_pid,
            harness=run.harness,
            command=list(run.command),
            cwd=run.cwd,
            started_at=run.started_at,
            prompt_hash=run.prompt_hash,
            provider=run.provider,
            session_id=run.session_id,
            session_title=run.session_title,
            hostname=run.hostname,
            registry_path=run.registry_path,
        )
    )


def _load_registered_run(path: Path) -> RegisteredRun | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        logger.exception("Failed to read runtime registry entry %s", path)
        return None
    if not isinstance(payload, dict):
        logger.warning("Ignoring non-object runtime registry entry %s", path)
        return None
    try:
        command = payload["command"]
        if not isinstance(command, list) or not all(
            isinstance(part, str) for part in command
        ):
            raise ValueError("command must be a list of strings")
        return RegisteredRun(
            run_id=str(payload["run_id"]),
            pid=int(payload["pid"]),
            pgid=int(payload["pgid"]),
            parent_pid=int(payload["parent_pid"]),
            harness=str(payload["harness"]),
            command=list(command),
            cwd=str(payload["cwd"]) if payload.get("cwd") is not None else None,
            started_at=str(payload["started_at"]),
            prompt_hash=(
                str(payload["prompt_hash"])
                if payload.get("prompt_hash") is not None
                else None
            ),
            provider=(
                str(payload["provider"])
                if payload.get("provider") is not None
                else None
            ),
            session_id=(
                str(payload["session_id"])
                if payload.get("session_id") is not None
                else None
            ),
            session_title=(
                str(payload["session_title"])
                if payload.get("session_title") is not None
                else None
            ),
            hostname=str(payload["hostname"]),
            registry_path=str(path),
        )
    except (KeyError, TypeError, ValueError):
        logger.exception("Invalid runtime registry entry %s", path)
        return None


def _write_registry_payload(path: Path, payload: dict[str, Any]) -> None:
    temporary_path = path.with_suffix(".tmp")
    temporary_path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(path)


def _age_seconds(started_at: str) -> float | None:
    try:
        started = datetime.fromisoformat(started_at)
    except ValueError:
        return None
    return max(
        datetime.now(timezone.utc).timestamp() - started.timestamp(),
        0.0,
    )
