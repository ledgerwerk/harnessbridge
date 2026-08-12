from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import typer

from harnessbridge.cli.cli_options import CLIOptions
from harnessbridge.errors import HarnessError, LaunchError
from harnessbridge.models import PreviewResult, RunResult
from harnessbridge.paths import harnessbridge_home
from harnessbridge.runtime.native_launch import PreparedNativeCommand
from harnessbridge.runtime.run_services import (
    PromptTestResult,
    dry_run_payload_from_cli_options,
    list_prompts_from_cli_options,
    prepare_native_from_cli_options,
    preview_from_cli_options,
    prompt_run_from_cli_options,
    run_native_command,
    show_prompt_from_cli_options,
    test_prompt_from_cli_options,
)
from harnessbridge.shell.commands import (
    apply_state_mutation,
    prompt_request_from_command,
)
from harnessbridge.shell.parser import ParsedShellCommand, parse_shell_line
from harnessbridge.shell.rendering import (
    emit_dry_run,
    emit_preview,
    emit_run_result,
    render_prompt_definition,
    render_prompt_list,
    render_state,
    render_toolbar,
)
from harnessbridge.shell.state import ShellState, cli_options_from_shell_state
from harnessbridge.shell.validator import validate_shell_command
from harnessbridge.slash_prompts import SlashPromptDefinition


class PromptLike(Protocol):
    def prompt(self, prompt_text: str) -> str: ...


class SessionFactory(Protocol):
    def __call__(self, state: ShellState) -> PromptLike: ...


@dataclass(slots=True)
class ShellServices:
    run_prompt: Callable[..., RunResult] = prompt_run_from_cli_options
    build_preview: Callable[..., PreviewResult] = preview_from_cli_options
    build_dry_run_payload: Callable[..., dict[str, object]] = (
        dry_run_payload_from_cli_options
    )
    prepare_native: Callable[..., PreparedNativeCommand] = (
        prepare_native_from_cli_options
    )
    run_native: Callable[[PreparedNativeCommand], int] = run_native_command
    list_prompts: Callable[..., tuple[SlashPromptDefinition, ...]] = (
        list_prompts_from_cli_options
    )
    show_prompt: Callable[..., SlashPromptDefinition] = show_prompt_from_cli_options
    test_prompt: Callable[..., PromptTestResult] = test_prompt_from_cli_options


class ShellExit(Exception):
    pass


def run_shell(
    initial_options: CLIOptions,
    *,
    thread_auto: bool | None = None,
    services: ShellServices | None = None,
    session_factory: SessionFactory | None = None,
) -> int:
    state = ShellState.from_cli_options(initial_options, thread_auto=thread_auto)
    resolved_services = services or ShellServices()
    prompt_session = (
        session_factory(state)
        if session_factory is not None
        else _default_prompt_session(state)
    )
    while True:
        try:
            line = prompt_session.prompt("hbridge> ")
        except (EOFError, KeyboardInterrupt):
            return 0
        try:
            execute_shell_line(line, state, services=resolved_services)
        except ShellExit:
            return 0
        except HarnessError as exc:
            typer.echo(str(exc), err=True)


def execute_shell_line(
    line: str,
    state: ShellState,
    *,
    services: ShellServices,
) -> None:
    if not line.strip():
        return
    parsed = parse_shell_line(line)
    validate_shell_command(state, parsed)
    if parsed.verb in {"exit", "quit"}:
        raise ShellExit()
    if parsed.verb == "show":
        typer.echo(render_state(state))
        return
    if parsed.verb in {"use", "set", "unset", "add", "remove", "clear"}:
        apply_state_mutation(state, parsed)
        return
    if parsed.verb == "prompts":
        _handle_prompts_command(state, parsed, services=services)
        return
    if parsed.verb in {"run", "prompt", "preview", "dry-run", "slash-prompt"}:
        harness, prompt_text, prompt_args = prompt_request_from_command(
            parsed,
            default_harness=state.active_harness,
        )
        if state.thread_auto:
            state.ensure_auto_thread_path()
        options = cli_options_from_shell_state(state, harness=harness)
        if parsed.verb == "preview":
            preview = services.build_preview(
                options,
                prompt_text=prompt_text,
                prompt_args=prompt_args,
                harness=harness,
            )
            state.record_preview(preview, harness=harness)
            emit_preview(preview, options=options)
            return
        if parsed.verb == "dry-run":
            payload = services.build_dry_run_payload(
                options,
                prompt_text=prompt_text,
                prompt_args=prompt_args,
                harness=harness,
            )
            emit_dry_run(payload, options=options)
            return
        result = services.run_prompt(
            options,
            prompt_text=prompt_text,
            prompt_args=prompt_args,
            harness=harness,
        )
        state.record_result(result, harness=harness)
        emit_run_result(result, options=options)
        return
    if parsed.verb in {"native", "interactive"}:
        harness = parsed.harness or state.active_harness
        options = cli_options_from_shell_state(state, harness=harness)
        prepared = services.prepare_native(
            options,
            harness=harness,
            messages=tuple(parsed.args),
        )
        services.run_native(prepared)
        state.set_active_harness(harness)
        return
    raise LaunchError(f"Unknown command {parsed.verb!r}.")


def _handle_prompts_command(
    state: ShellState,
    parsed: ParsedShellCommand,
    *,
    services: ShellServices,
) -> None:
    args = parsed.args
    action = args[0]
    if action == "list":
        definitions = services.list_prompts(state.options)
        typer.echo(render_prompt_list(definitions))
        return
    if action == "show":
        definition = services.show_prompt(state.options, name=args[1])
        typer.echo(render_prompt_definition(definition))
        return
    prompt_test = services.test_prompt(
        state.options,
        name=args[1],
        args=tuple(args[2:]),
    )
    typer.echo(render_prompt_definition(prompt_test.definition))
    typer.echo("")
    typer.echo(prompt_test.expansion.text.rstrip())


def _default_prompt_session(state: ShellState) -> PromptLike:
    try:
        from prompt_toolkit import PromptSession
        from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
        from prompt_toolkit.history import FileHistory
    except ModuleNotFoundError as exc:
        raise LaunchError(
            "Interactive shell requires prompt-toolkit. "
            'Install with: pip install "harnessbridge[shell]"'
        ) from exc

    from harnessbridge.shell.completer import build_prompt_toolkit_completer
    from harnessbridge.shell.validator import build_prompt_toolkit_validator

    history_path = harnessbridge_home() / "shell" / "history"
    history_path.parent.mkdir(parents=True, exist_ok=True)
    return PromptSession(
        history=FileHistory(str(history_path)),
        completer=build_prompt_toolkit_completer(state),
        validator=build_prompt_toolkit_validator(state),
        auto_suggest=AutoSuggestFromHistory(),
        complete_while_typing=True,
        bottom_toolbar=lambda: render_toolbar(state),
    )


__all__ = ["ShellExit", "ShellServices", "execute_shell_line", "run_shell"]
