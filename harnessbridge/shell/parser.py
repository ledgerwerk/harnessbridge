from __future__ import annotations

import shlex
from dataclasses import dataclass

from harnessbridge.adapters import supported_harnesses
from harnessbridge.errors import LaunchError


@dataclass(slots=True, frozen=True)
class ParsedShellCommand:
    verb: str
    harness: str | None = None
    args: tuple[str, ...] = ()
    raw: str = ""


def split_shell_words(text: str) -> tuple[tuple[str, ...], bool]:
    trailing_space = bool(text and text[-1].isspace())
    lexer = shlex.shlex(text, posix=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        tokens = tuple(lexer)
    except ValueError:
        tokens = tuple(part for part in text.strip().split() if part)
    return tokens, trailing_space


def parse_shell_line(raw: str) -> ParsedShellCommand:
    stripped = raw.strip()
    if not stripped:
        raise LaunchError("Enter a command.")
    tokens, _trailing_space = split_shell_words(stripped)
    if not tokens:
        raise LaunchError("Enter a command.")
    if tokens[0].startswith("/"):
        return ParsedShellCommand(verb="slash-prompt", args=tokens, raw=raw)
    harness_names = set(supported_harnesses())
    harness: str | None = None
    command_tokens = tokens
    if tokens[0] in harness_names:
        harness = tokens[0]
        command_tokens = tokens[1:]
    if not command_tokens:
        raise LaunchError("Expected a command after the harness name.")
    return ParsedShellCommand(
        verb=command_tokens[0],
        harness=harness,
        args=command_tokens[1:],
        raw=raw,
    )


__all__ = ["ParsedShellCommand", "parse_shell_line", "split_shell_words"]
