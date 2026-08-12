from __future__ import annotations

import sys
from pathlib import Path

import typer

from harnessbridge.cli.cli_options import (
    CLIOptions,
    effective_show_events,
    effective_verbosity,
    event_filter_set,
    requested_output_mode,
)
from harnessbridge.models import PreviewResult, RunResult, RunStatus
from harnessbridge.paths import display_path
from harnessbridge.rendering.json_payloads import render_payload_json
from harnessbridge.rendering.plain_emit import emit_human_result, emit_raw_result
from harnessbridge.rendering.plain_helpers import (
    best_result_text,
    render_result_body,
    render_result_markdown,
    stderr_output_text,
)
from harnessbridge.rendering.preview import render_preview_human, render_preview_json
from harnessbridge.rendering.rich_optional import rich_available
from harnessbridge.rendering.shell_command import extract_shell_command
from harnessbridge.runtime._internal_cli import (
    render_dry_run_human,
    runtime_config_from_result,
)
from harnessbridge.shell.state import ShellState
from harnessbridge.slash_prompts import SlashPromptDefinition


def render_toolbar(state: ShellState) -> str:
    cwd = display_path(state.options.cwd) if state.options.cwd is not None else "."
    thread = _thread_display(state)
    provider, model = _provider_model_display(state)
    return " | ".join(
        [
            f"harness={state.active_harness}",
            f"provider={provider}",
            f"model={model}",
            f"profile={state.options.config_profile or '-'}",
            f"cwd={cwd}",
            f"session={state.options.session_mode or '-'}",
            f"thread={thread}",
        ]
    )


def render_state(state: ShellState) -> str:
    lines = [
        f"harness: {state.active_harness}",
        f"profile: {state.options.config_profile or '-'}",
        f"provider: {_provider_model_display(state)[0]}",
        f"model: {_provider_model_display(state)[1]}",
        f"variant: {state.options.variant or '-'}",
        f"session-mode: {state.options.session_mode or '-'}",
        f"cwd: {_path_value(state.options.cwd)}",
        f"thread-id: {state.active_thread_id or '-'}",
        f"thread-name: {state.active_thread_name or '-'}",
        f"thread-file: {_thread_file_display(state)}",
        f"read-roots: {_list_value(state.options.read_roots)}",
        f"write-roots: {_list_value(state.options.write_roots)}",
        f"env: {_list_value(state.options.env_items)}",
        f"output: {requested_output_mode(state.options)}",
        f"verbosity: {state.options.verbosity}",
    ]
    if state.last_result is not None:
        lines.append(
            f"last-result: {state.last_result.harness} {state.last_result.status.value}"
        )
    return "\n".join(lines)


def render_prompt_list(definitions: tuple[SlashPromptDefinition, ...]) -> str:
    if not definitions:
        return "no prompts found"
    return "\n".join(
        f"/{definition.name} - {definition.description}" for definition in definitions
    )


def render_prompt_definition(definition: SlashPromptDefinition) -> str:
    lines = [f"/{definition.name}", ""]
    if definition.description:
        lines.append(f"description: {definition.description}")
    if definition.argument_hint:
        lines.append(f"argument-hint: {definition.argument_hint}")
    if definition.source_path is not None:
        lines.append(f"source: {definition.source_path}")
    lines.extend(["", definition.body.rstrip()])
    return "\n".join(lines).rstrip()


def emit_preview(preview: PreviewResult, *, options: CLIOptions) -> None:
    if requested_output_mode(options) == "json":
        typer.echo(render_payload_json(render_preview_json(preview)))
        return
    typer.echo(
        render_preview_human(
            preview,
            verbosity=effective_verbosity(options),
        ).rstrip()
    )


def emit_dry_run(payload: dict[str, object], *, options: CLIOptions) -> None:
    if requested_output_mode(options) == "json":
        typer.echo(render_payload_json(payload))
        return
    typer.echo(
        render_dry_run_human(payload, verbosity=effective_verbosity(options)).rstrip()
    )


def emit_run_result(result: RunResult, *, options: CLIOptions) -> None:
    output_mode = requested_output_mode(options)
    if output_mode == "quiet":
        return
    if output_mode == "json":
        from harnessbridge.utils import result_to_dict

        typer.echo(render_payload_json(result_to_dict(result)))
        return
    if output_mode == "human":
        emit_human_result(
            result,
            runtime_config_from_result(result),
            live_renderer=None,
            structured_output=bool(result.structured_output),
            show_events=effective_show_events(options),
            event_filter=event_filter_set(options),
            hide_stdout=options.hide_stdout,
            use_rich=_should_use_rich_output(options),
            verbosity=effective_verbosity(options),
            extra_notices=None,
        )
        return
    if output_mode == "markdown":
        typer.echo(
            render_result_markdown(
                result,
                runtime_config_from_result(result),
                live_renderer=None,
                structured_output=bool(result.structured_output),
                show_events=effective_show_events(options),
                event_filter=event_filter_set(options),
                hide_stdout=options.hide_stdout,
                verbosity=effective_verbosity(options),
                extra_notices=None,
            ).rstrip()
        )
        return
    if output_mode == "raw":
        emit_raw_result(result, None, hide_stdout=options.hide_stdout)
        return
    if output_mode == "final-message":
        _emit_shell_final_message_result(result, hide_stdout=options.hide_stdout)
        return
    if output_mode == "shell-command":
        text = best_result_text(result)
        if text is None:
            raise typer.Exit(code=1)
        typer.echo(extract_shell_command(text))
        return



def _emit_shell_final_message_result(result: RunResult, *, hide_stdout: bool) -> None:
    primary_output = render_result_body(result, None, hide_stdout=hide_stdout)
    if primary_output is not None:
        typer.echo(primary_output.rstrip())

    if result.status != RunStatus.SUCCEEDED:
        stderr_output = stderr_output_text(result, None)
        if stderr_output is not None:
            typer.echo(stderr_output.rstrip(), err=True)


def _provider_model_display(state: ShellState) -> tuple[str, str]:
    raw_model = state.options.model or ""
    provider = "-"
    model = raw_model or "-"
    if "/" in raw_model:
        provider_part, model_part = raw_model.split("/", 1)
        provider = provider_part or "-"
        model = model_part or "-"
    elif state.active_harness == "pi" and state.options.pi_provider:
        provider = state.options.pi_provider
    return provider, model


def _should_use_rich_output(options: CLIOptions) -> bool:
    if options.rich_output is not None:
        return options.rich_output
    return sys.stdout.isatty() and rich_available()


def _path_value(path: Path | None) -> str:
    if path is None:
        return "-"
    return display_path(path)


def _list_value(values: tuple[str, ...] | None) -> str:
    if not values:
        return "-"
    return ", ".join(values)


def _thread_display(state: ShellState) -> str:
    if state.active_thread_name:
        return state.active_thread_name
    if state.active_thread_id:
        return state.active_thread_id
    if state.options.thread_file is not None:
        prefix = "auto " if state.thread_auto else ""
        return prefix + display_path(state.options.thread_file)
    if state.thread_auto:
        return "auto"
    return "off"


def _thread_file_display(state: ShellState) -> str:
    if state.options.thread_file is not None:
        return display_path(state.options.thread_file)
    if state.thread_auto:
        return "auto"
    return "-"


__all__ = [
    "emit_dry_run",
    "emit_preview",
    "emit_run_result",
    "render_prompt_definition",
    "render_prompt_list",
    "render_state",
    "render_toolbar",
]
