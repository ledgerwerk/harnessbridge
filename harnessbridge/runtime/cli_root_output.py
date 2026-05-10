from __future__ import annotations

from typing import Any

from harnessbridge.cli.cli_options import CLIOptions


def should_use_rich_output(
    options: CLIOptions,
    output_mode: str,
    *,
    rich_available: Any,
    stdout: Any,
) -> bool:
    if output_mode != "human":
        return False
    if options.rich_output is not None:
        return options.rich_output
    return bool(rich_available() and stdout.isatty())


def opencode_session_payload(session: Any) -> dict[str, object]:
    return {
        "session_id": session.session_id,
        "title": session.title,
        "created": session.created,
        "updated": session.updated,
        "directory": session.directory,
        "raw_line": session.raw_line,
    }


def copilot_session_payload(session: Any) -> dict[str, object]:
    return {
        "session_id": session.session_id,
        "title": session.title,
        "path": session.path,
        "created": session.created,
        "modified": session.modified,
        "raw_line": session.raw_line,
    }
