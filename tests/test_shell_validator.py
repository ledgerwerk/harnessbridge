from __future__ import annotations

import pytest

from harnessbridge.cli.cli_options import CLIOptions
from harnessbridge.errors import LaunchError
from harnessbridge.shell.state import ShellState
from harnessbridge.shell.validator import validate_shell_line


def test_validator_rejects_wrong_provider_setting() -> None:
    state = ShellState.from_cli_options(CLIOptions.empty())
    state.set_active_harness("codex")

    with pytest.raises(LaunchError, match="provider is a pi setting"):
        validate_shell_line(state, "set provider openai")


def test_validator_rejects_invalid_enum_value() -> None:
    state = ShellState.from_cli_options(CLIOptions.empty())

    with pytest.raises(LaunchError, match="session-mode must be one of"):
        validate_shell_line(state, "set session-mode invalid")


def test_validator_rejects_invalid_env_assignment() -> None:
    state = ShellState.from_cli_options(CLIOptions.empty())

    with pytest.raises(LaunchError, match="env expects KEY=VALUE"):
        validate_shell_line(state, "set env INVALID")
