from __future__ import annotations

from typing import Any


def emit_rich_result(
    *,
    heading: str,
    sections: list[tuple[str, str]],
    stderr_output: str | None,
) -> bool:
    rich_components = _load_rich()
    if rich_components is None:
        return False

    Console, Panel = rich_components
    console = Console()
    heading_style = "bold green"
    if "INTERRUPTED" in heading:
        heading_style = "bold yellow"
    elif "SUCCESS" not in heading:
        heading_style = "bold red"
    console.print(heading, style=heading_style)
    for title, body in sections:
        console.print(Panel(body.rstrip(), title=title, border_style="blue"))
    if stderr_output is not None:
        console.print(Panel(stderr_output.rstrip(), title="stderr", border_style="red"))
    return True


def rich_available() -> bool:
    return _load_rich() is not None


def _load_rich() -> tuple[type[Any], type[Any]] | None:
    try:
        from rich.console import Console
        from rich.panel import Panel
    except ModuleNotFoundError:
        return None
    return Console, Panel
