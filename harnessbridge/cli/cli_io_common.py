from __future__ import annotations

import json
import os
import shlex
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import cast

import typer

from harnessbridge.errors import LaunchError


def emit_error(
    message: str,
    *,
    json_output: bool,
    render_json: Callable[[dict[str, object]], str],
) -> None:
    if json_output:
        typer.echo(render_json({"error": {"message": message}}))
        return
    typer.echo(message, err=True)


def edit_json_payload(payload: dict[str, object], *, label: str) -> dict[str, object]:
    return _edit_json_payload(payload, label=label, run_command=subprocess.run)


def _edit_json_payload(
    payload: dict[str, object],
    *,
    label: str,
    run_command: Callable[..., subprocess.CompletedProcess[object]],
) -> dict[str, object]:
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR")
    if not editor:
        raise LaunchError(f"Set VISUAL or EDITOR to use {label} edit.")
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            suffix=".json",
            delete=False,
        ) as handle:
            temp_path = Path(handle.name)
            handle.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
        completed = run_command(shlex.split(editor) + [str(temp_path)], check=False)
        if completed.returncode != 0:
            raise LaunchError(f"Editor exited with status {completed.returncode}.")
        text = temp_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise LaunchError(f"Failed to edit {label}: {exc}") from exc
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise LaunchError(f"Invalid JSON while editing {label}: {exc}") from exc
    if not isinstance(data, dict):
        raise LaunchError(f"Expected edited {label} payload to be a JSON object.")
    return cast(dict[str, object], data)
