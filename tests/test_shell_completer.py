from __future__ import annotations

from pathlib import Path

from prompt_toolkit.completion import CompleteEvent
from prompt_toolkit.document import Document

from harnessbridge.cli.cli_options import CLIOptions
from harnessbridge.shell.completer import build_prompt_toolkit_completer
from harnessbridge.shell.state import ShellState


def _completion_texts(state: ShellState, text: str) -> list[str]:
    completer = build_prompt_toolkit_completer(state)
    completions = completer.get_completions(
        Document(text=text, cursor_position=len(text)),
        CompleteEvent(),
    )
    return [completion.text for completion in completions]


def test_completer_suggests_commands_and_harnesses() -> None:
    state = ShellState.from_cli_options(CLIOptions.empty())

    texts = _completion_texts(state, "")

    assert "pi" in texts
    assert "prompt" in texts


def test_completer_suggests_enum_values() -> None:
    state = ShellState.from_cli_options(CLIOptions.empty())

    texts = _completion_texts(state, "set session-mode ")

    assert "harnessbridge" in texts
    assert "native" in texts


def test_completer_suggests_profiles_and_slash_prompts(tmp_path: Path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text('default_harness = "pi"\n', encoding="utf-8")
    profiles_dir = tmp_path / "profiles"
    prompts_dir = tmp_path / "prompts"
    profiles_dir.mkdir()
    prompts_dir.mkdir()
    (profiles_dir / "review.toml").write_text("[harness.pi]\n", encoding="utf-8")
    (prompts_dir / "coverage.md").write_text("Add coverage.\n", encoding="utf-8")

    state = ShellState.from_cli_options(CLIOptions.empty())
    state.update_option("config_file", config_file)

    profile_texts = _completion_texts(state, "set profile ")
    prompt_texts = _completion_texts(state, "/co")

    assert "review" in profile_texts
    assert "coverage" in prompt_texts


def test_completer_suggests_paths(tmp_path: Path) -> None:
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    state = ShellState.from_cli_options(CLIOptions.empty())

    texts = _completion_texts(state, f"set cwd {tmp_path.as_posix()}/pro")

    assert "ject" in texts or any(text.endswith("project") for text in texts)
