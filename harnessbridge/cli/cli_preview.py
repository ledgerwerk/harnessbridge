from __future__ import annotations

from typing import Annotated, cast

import typer

from harnessbridge.cli.cli_io_common import (
    emit_error as _common_emit_error,
)
from harnessbridge.cli.cli_options import (
    effective_verbosity,
    json_requested,
    options_from_context,
)
from harnessbridge.errors import HarnessError
from harnessbridge.rendering.json_payloads import render_payload_json
from harnessbridge.rendering.preview import render_preview_human, render_preview_json
from harnessbridge.runtime._internal_supervisor import build_preview
from harnessbridge.utils import read_prompt_sources

preview_app = typer.Typer(
    add_completion=False,
    help="Inspect the resolved dry-run preview without launching an agent.",
)
_PREVIEW_SHELL_META_KEY = "preview_shell"


@preview_app.callback()
def preview_callback(
    ctx: typer.Context,
    shell: Annotated[
        bool,
        typer.Option(
            "--shell",
            help="Print only the resolved shell command.",
        ),
    ] = False,
) -> None:
    ctx.meta[_PREVIEW_SHELL_META_KEY] = shell


@preview_app.command("run")
def preview_run_command(
    ctx: typer.Context,
    prompt: Annotated[str, typer.Argument(..., help="Prompt text to preview.")],
) -> None:
    preview_prompt(ctx, prompt_text=prompt)


@preview_app.command("prompt", hidden=True)
def preview_prompt_command(
    ctx: typer.Context,
    prompt: Annotated[str, typer.Argument(..., help="Prompt text to preview.")],
) -> None:
    preview_prompt(ctx, prompt_text=prompt)


@preview_app.command("file")
def preview_file_command(
    ctx: typer.Context,
    files: Annotated[
        list[str],
        typer.Argument(
            ...,
            help=(
                "One or more files whose contents become the prompt. Use '-' for stdin."
            ),
        ),
    ],
) -> None:
    preview_prompt(ctx, prompt_text=read_prompt_sources(files))


def preview_prompt(
    ctx: typer.Context,
    *,
    prompt_text: str,
    harness: str | None = None,
) -> None:
    options = options_from_context(ctx)
    try:
        preview = build_preview(
            prompt=prompt_text,
            live_output=options.live_output,
            **options.prepare_kwargs(harness=harness),
        )
    except HarnessError as exc:
        _emit_error(str(exc), json_output=json_requested(options))
        raise typer.Exit(code=1) from exc

    if json_requested(options):
        if _preview_shell_requested(ctx):
            _emit_error(
                "preview --shell cannot be combined with JSON output.",
                json_output=False,
            )
            raise typer.Exit(code=2)
        typer.echo(render_payload_json(render_preview_json(preview)))
    elif _preview_shell_requested(ctx):
        typer.echo(preview.command_display)
    else:
        typer.echo(
            render_preview_human(preview, verbosity=effective_verbosity(options))
        )


def _emit_error(message: str, *, json_output: bool) -> None:
    _common_emit_error(
        message,
        json_output=json_output,
        render_json=lambda payload: render_payload_json(payload),
    )


def _preview_shell_requested(ctx: typer.Context) -> bool:
    current: typer.Context | None = ctx
    while current is not None:
        if _PREVIEW_SHELL_META_KEY in current.meta:
            return bool(current.meta[_PREVIEW_SHELL_META_KEY])
        current = cast(typer.Context | None, current.parent)
    return False
