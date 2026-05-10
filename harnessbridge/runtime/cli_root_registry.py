from __future__ import annotations

from collections.abc import Callable

import typer


def register_typer_surfaces(
    root_app: typer.Typer,
    surfaces: tuple[tuple[str, typer.Typer], ...],
) -> None:
    for name, surface_app in surfaces:
        root_app.add_typer(surface_app, name=name)


def register_runtime_kernel(
    root_app: typer.Typer,
    *,
    root_runtime_surfaces: tuple[tuple[str, typer.Typer], ...],
    register_runtime_commands: Callable[[typer.Typer], None],
) -> None:
    register_typer_surfaces(root_app, root_runtime_surfaces)
    register_runtime_commands(root_app)


def register_harness_session_surfaces(
    *,
    opencode_app: typer.Typer,
    opencode_sessions_app: typer.Typer,
    copilot_app: typer.Typer,
    copilot_sessions_app: typer.Typer,
) -> None:
    opencode_app.add_typer(opencode_sessions_app, name="sessions")
    copilot_app.add_typer(copilot_sessions_app, name="sessions")
