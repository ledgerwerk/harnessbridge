from __future__ import annotations

import os
import tempfile
from pathlib import Path

from harnessbridge.errors import LaunchError
from harnessbridge.adapters.base import Harness


def resolve_cwd(cwd: str | None, *, declared_from: Path | None = None) -> str | None:
    if cwd is None:
        return None
    path = Path(cwd).expanduser()
    if not path.is_absolute() and declared_from is not None:
        path = declared_from.parent / path
    path = path.resolve()
    if not path.exists() or not path.is_dir():
        raise LaunchError(f"Working directory does not exist: {cwd}")
    return str(path)


def resolve_done_file(
    cwd: str | None,
    done_file: str | None,
    *,
    declared_from: Path | None = None,
) -> str | None:
    if done_file is None:
        return None
    path = Path(done_file).expanduser()
    if not path.is_absolute():
        base_path = _relative_base_path(cwd, declared_from)
        path = base_path / path
    return str(path.resolve())


def resolve_prompt_template_file(
    cwd: str | None,
    prompt_template_file: str | None,
    *,
    declared_from: Path | None = None,
) -> str | None:
    if prompt_template_file is None:
        return None
    path = Path(prompt_template_file).expanduser()
    if not path.is_absolute():
        base_path = _relative_base_path(cwd, declared_from)
        path = base_path / path
    resolved_path = path.resolve()
    if not resolved_path.exists():
        raise LaunchError(
            f"Prompt template file does not exist: {prompt_template_file}"
        )
    if not resolved_path.is_file():
        raise LaunchError(f"Prompt template file is not a file: {resolved_path}")
    return str(resolved_path)


def resolve_workspace_roots(
    cwd: str | None,
    roots: tuple[str, ...] | None,
    *,
    declared_from: Path | None = None,
) -> tuple[str, ...]:
    if not roots:
        return ()
    resolved_roots: list[str] = []
    seen: set[str] = set()
    for root in roots:
        path = Path(root).expanduser()
        if not path.is_absolute():
            base_path = _relative_base_path(cwd, declared_from)
            path = base_path / path
        resolved_path = path.resolve()
        if not resolved_path.exists() or not resolved_path.is_dir():
            raise LaunchError(f"Workspace root does not exist: {root}")
        normalized = str(resolved_path)
        if normalized in seen:
            continue
        seen.add(normalized)
        resolved_roots.append(normalized)
    return tuple(resolved_roots)


def validate_done_file_path(done_file: str | None) -> None:
    if not done_file:
        return
    path = Path(done_file)
    if path.exists():
        raise LaunchError(f"done_file already exists: {done_file}")
    parent = path.parent
    if not parent.exists() or not parent.is_dir():
        raise LaunchError(f"done_file parent directory does not exist: {parent}")


def prepare_final_message_path(
    harness: Harness,
    structured_output: bool,
) -> str | None:
    if not structured_output or not harness.capabilities().supports_final_message_file:
        return None
    fd, path = tempfile.mkstemp(prefix="harnessbridge-", suffix="-final.txt")
    os.close(fd)
    Path(path).unlink(missing_ok=True)
    return path


def cleanup_file(path: str | None) -> None:
    if not path:
        return
    Path(path).unlink(missing_ok=True)


def _relative_base_path(cwd: str | None, declared_from: Path | None) -> Path:
    if declared_from is not None:
        return declared_from.parent
    if cwd is not None:
        return Path(cwd)
    return Path.cwd()
