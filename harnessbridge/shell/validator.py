from __future__ import annotations

from prompt_toolkit.document import Document
from prompt_toolkit.validation import ValidationError, Validator

from harnessbridge.adapters import supported_harnesses
from harnessbridge.errors import LaunchError
from harnessbridge.shell.commands import prompt_request_from_command, resolve_setting
from harnessbridge.shell.parser import ParsedShellCommand, parse_shell_line
from harnessbridge.shell.state import ShellState


def validate_shell_command(  # noqa: C901
    state: ShellState,
    parsed: ParsedShellCommand,
) -> None:
    if parsed.verb in {"exit", "quit"}:
        if parsed.args:
            raise LaunchError(f"{parsed.verb} does not accept arguments.")
        return
    if parsed.verb == "slash-prompt":
        prompt_request_from_command(parsed, default_harness=state.active_harness)
        return
    if parsed.verb == "show":
        if parsed.args:
            raise LaunchError("show does not accept arguments.")
        return
    if parsed.verb == "use":
        if len(parsed.args) != 1 or parsed.args[0] not in supported_harnesses():
            raise LaunchError("use expects exactly one supported harness name.")
        return
    if parsed.verb in {"set", "unset", "add", "remove", "clear"}:
        target_harness = parsed.harness or state.active_harness
        if parsed.verb == "clear" and not parsed.args:
            return
        if not parsed.args:
            raise LaunchError(f"{parsed.verb} expects a setting name.")
        spec = resolve_setting(parsed.args[0], harness=target_harness)
        if parsed.verb in {"set", "add", "remove"} and len(parsed.args) < 2:
            raise LaunchError(f"{parsed.verb} {spec.name} expects a value.")
        if parsed.verb in {"unset", "clear"} and len(parsed.args) > 1:
            raise LaunchError(f"{parsed.verb} {spec.name} does not accept a value.")
        if parsed.verb in {"set", "add", "remove"}:
            from harnessbridge.shell.commands import _parse_value

            _parse_value(spec, " ".join(parsed.args[1:]).strip())
        return
    if parsed.verb in {"run", "prompt", "preview", "dry-run"}:
        prompt_request_from_command(parsed, default_harness=state.active_harness)
        return
    if parsed.verb in {"native", "interactive"}:
        return
    if parsed.verb == "prompts":
        if not parsed.args:
            raise LaunchError("prompts expects one of: list, show, test")
        action = parsed.args[0]
        if action not in {"list", "show", "test"}:
            raise LaunchError("prompts expects one of: list, show, test")
        if action == "list" and len(parsed.args) != 1:
            raise LaunchError("prompts list does not accept extra arguments.")
        if action in {"show", "test"} and len(parsed.args) < 2:
            raise LaunchError(f"prompts {action} expects a prompt name.")
        return
    raise LaunchError(f"Unknown command {parsed.verb!r}.")


def validate_shell_line(state: ShellState, line: str) -> None:
    parsed = parse_shell_line(line)
    validate_shell_command(state, parsed)


def build_prompt_toolkit_validator(state: ShellState) -> Validator:
    class _Validator(Validator):
        def validate(self, document: Document) -> None:
            text = document.text.strip()
            if not text:
                return
            try:
                validate_shell_line(state, text)
            except LaunchError as exc:
                raise ValidationError(
                    message=str(exc),
                    cursor_position=document.cursor_position,
                ) from exc

    return _Validator()


__all__ = [
    "build_prompt_toolkit_validator",
    "validate_shell_command",
    "validate_shell_line",
]
