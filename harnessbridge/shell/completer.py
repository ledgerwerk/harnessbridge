from __future__ import annotations

from collections.abc import Iterable, Iterator

from prompt_toolkit.completion import (
    CompleteEvent,
    Completer,
    Completion,
    PathCompleter,
)
from prompt_toolkit.document import Document

from harnessbridge.adapters import supported_harnesses
from harnessbridge.cli.cli_options import path_text
from harnessbridge.config import discover_profiles
from harnessbridge.runtime.run_services import list_prompts_from_cli_options
from harnessbridge.shell.commands import (
    ShellSettingSpec,
    resolve_setting,
    setting_names,
    supported_commands,
)
from harnessbridge.shell.parser import split_shell_words
from harnessbridge.shell.state import ShellState


def build_prompt_toolkit_completer(state: ShellState) -> Completer:
    class _Completer(Completer):
        def get_completions(
            self,
            document: Document,
            complete_event: CompleteEvent,
        ) -> Iterator[Completion]:
            del complete_event
            text = document.text_before_cursor
            stripped = text.lstrip()
            if stripped.startswith("/"):
                current = stripped[1:]
                for name in _prompt_names(state):
                    if name.startswith(current):
                        yield Completion(name, start_position=-len(current))
                return

            tokens, trailing_space = split_shell_words(text)
            current = "" if trailing_space or not tokens else tokens[-1]
            base_tokens = tokens if trailing_space or not tokens else tokens[:-1]
            start_position = -len(current)

            if not base_tokens and not tokens:
                yield from _yield_words(
                    supported_harnesses() + supported_commands(),
                    current="",
                    start_position=0,
                )
                return

            first = base_tokens[0] if base_tokens else (tokens[0] if tokens else "")
            if not base_tokens and first in supported_harnesses():
                yield from _yield_words(
                    supported_commands(),
                    current=current,
                    start_position=start_position,
                )
                return

            harness: str | None = None
            command_tokens = list(base_tokens)
            if command_tokens and command_tokens[0] in supported_harnesses():
                harness = command_tokens.pop(0)
            target_harness = harness or state.active_harness

            if not command_tokens:
                yield from _yield_words(
                    supported_commands(),
                    current=current,
                    start_position=start_position,
                )
                return

            verb = command_tokens[0]
            args = command_tokens[1:]

            if verb == "use":
                yield from _yield_words(
                    supported_harnesses(),
                    current=current,
                    start_position=start_position,
                )
                return
            if verb in {"set", "unset", "add", "remove", "clear"}:
                if not args:
                    yield from _yield_words(
                        setting_names(harness=target_harness),
                        current=current,
                        start_position=start_position,
                    )
                    return
                spec = resolve_setting(args[0], harness=target_harness)
                if len(args) == 1:
                    yield from _value_completions(
                        state,
                        spec,
                        current=current,
                        start_position=start_position,
                    )
                return
            if verb == "prompts":
                if not args:
                    yield from _yield_words(
                        ("list", "show", "test"),
                        current=current,
                        start_position=start_position,
                    )
                    return
                if args[0] in {"show", "test"} and len(args) == 1:
                    yield from _yield_words(
                        _prompt_names(state),
                        current=current,
                        start_position=start_position,
                    )
                return
            if verb in {"run", "prompt", "preview", "dry-run"} and current.startswith(
                "/"
            ):
                yield from _yield_words(
                    tuple(f"/{name}" for name in _prompt_names(state)),
                    current=current,
                    start_position=start_position,
                )

    return _Completer()


def _value_completions(
    state: ShellState,
    spec: ShellSettingSpec,
    *,
    current: str,
    start_position: int,
) -> Iterator[Completion]:
    kind = spec.kind
    values = spec.values
    name = spec.name
    if kind == "enum":
        yield from _yield_words(values, current=current, start_position=start_position)
        return
    if kind == "bool":
        yield from _yield_words(
            ("true", "false", "yes", "no", "on", "off"),
            current=current,
            start_position=start_position,
        )
        return
    if name == "profile":
        try:
            profiles = tuple(
                profile.name
                for profile in discover_profiles(
                    config_file=path_text(state.options.config_file)
                )
            )
        except Exception:
            return
        yield from _yield_words(
            profiles,
            current=current,
            start_position=start_position,
        )
        return
    if kind in {"path", "path_list"}:
        completer = PathCompleter(expanduser=True)
        yield from completer.get_completions(
            Document(text=current, cursor_position=len(current)),
            complete_event=CompleteEvent(),
        )


def _prompt_names(state: ShellState) -> tuple[str, ...]:
    try:
        return tuple(
            definition.name
            for definition in list_prompts_from_cli_options(state.options)
        )
    except Exception:
        return ()


def _yield_words(
    words: Iterable[str],
    *,
    current: str,
    start_position: int,
) -> Iterator[Completion]:
    for word in words:
        if word.startswith(current):
            yield Completion(word, start_position=start_position)


__all__ = ["build_prompt_toolkit_completer"]
