from __future__ import annotations

import errno
import subprocess
from collections.abc import Callable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from harnessbridge.runtime._internal_supervisor import PreparedRun


from harnessbridge.plugins.registry import get_plugin


def stdin_fallback_command_for_launch_error(
    *,
    harness_name: str,
    command: list[str],
    prompt: str,
    launch_error: OSError,
    prompt_stdin: str | None,
) -> list[str] | None:
    if launch_error.errno != errno.E2BIG or prompt_stdin is not None:
        return None
    fallback = get_plugin(harness_name).launch_error_fallback
    if fallback is None:
        return None
    return fallback(command=command, prompt=prompt)


def format_stdin_write_error(
    *,
    harness_name: str,
    exc: OSError,
    process: subprocess.Popen[str],
    stderr_tail_fn: Callable[[subprocess.Popen[str]], str | None],
) -> str:
    message = f"Failed to write prompt to {harness_name!r}: {exc}"
    details: list[str] = []
    returncode = process.poll()
    if returncode is not None:
        details.append(f"child exited early with code {returncode}")
        stderr_tail = stderr_tail_fn(process)
        if stderr_tail:
            details.append(f"stderr: {stderr_tail}")
    if not details:
        return message
    return message + ". " + " | ".join(details)


def stderr_tail(process: subprocess.Popen[str], *, max_chars: int = 800) -> str | None:
    if process.stderr is None:
        return None
    try:
        text = process.stderr.read()
    except (OSError, ValueError):
        return None
    if not text:
        return None
    compact = " ".join(text.strip().split())
    if not compact:
        return None
    if len(compact) <= max_chars:
        return compact
    return "..." + compact[-max_chars:]


def build_prepared_command(
    prepared: PreparedRun,
    *,
    live_output: bool,
) -> tuple[str | None, list[str]]:
    del live_output
    return prepared.final_message_path, list(prepared.command)
