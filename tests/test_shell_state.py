from __future__ import annotations

from pathlib import Path

from harnessbridge.paths import harnessbridge_home

from harnessbridge.cli.cli_options import CLIOptions
from harnessbridge.shell.commands import apply_state_mutation
from harnessbridge.shell.parser import parse_shell_line
from harnessbridge.shell.state import ShellState


def test_shell_state_add_write_root_maps_to_cli_options() -> None:
    state = ShellState.from_cli_options(CLIOptions.empty())

    apply_state_mutation(state, parse_shell_line("add write-root ."))

    assert state.options.write_roots == (".",)


def test_shell_state_provider_setting_updates_current_harness() -> None:
    state = ShellState.from_cli_options(CLIOptions.empty())

    apply_state_mutation(state, parse_shell_line("pi set provider openai"))

    assert state.active_harness == "pi"
    assert state.options.pi_provider == "openai"


def test_auto_thread_path_is_created_in_user_harnessbridge_home(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("HARNESSBRIDGE_HOME", str(tmp_path / "home"))
    state = ShellState.from_cli_options(CLIOptions.empty())
    state.update_option("cwd", tmp_path / "project")
    monkeypatch.chdir(tmp_path)

    thread_path = state.ensure_auto_thread_path()

    assert thread_path == harnessbridge_home() / "threads" / thread_path.name
    assert thread_path.exists() is False


def test_shell_defaults_to_final_message_output() -> None:
    state = ShellState.from_cli_options(CLIOptions.empty())

    assert state.options.output_mode == "final-message"
