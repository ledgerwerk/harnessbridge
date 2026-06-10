from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from typer.testing import CliRunner

from harnessbridge.cli.cli_options import CLIOptions
from harnessbridge.models import RunResult, RunStatus
from harnessbridge.runtime._internal_cli_root import app
from harnessbridge.shell.rendering import render_toolbar
from harnessbridge.shell.session import ShellServices, run_shell, execute_shell_line
from harnessbridge.shell.state import ShellState


def _make_runner() -> CliRunner:
    try:
        return CliRunner(mix_stderr=False)
    except TypeError:
        return CliRunner()


runner = _make_runner()


def test_shell_command_invokes_shell_runner_with_context_options(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_shell(options: CLIOptions) -> int:
        captured["options"] = options
        return 0

    monkeypatch.setattr(
        "harnessbridge.runtime._internal_cli_root._run_shell", fake_run_shell
    )

    result = runner.invoke(app, ["shell"])

    assert result.exit_code == 0
    assert isinstance(captured["options"], CLIOptions)


def test_bare_root_non_tty_prints_help_without_launching_shell(monkeypatch) -> None:
    monkeypatch.setattr(
        "harnessbridge.runtime._internal_cli_root._interactive_stdio_available",
        lambda: False,
    )
    monkeypatch.setattr(
        "harnessbridge.runtime._internal_cli_root._run_shell",
        lambda options: (_ for _ in ()).throw(AssertionError("shell should not start")),
    )

    result = runner.invoke(app, [])
    combined = result.stdout + getattr(result, "stderr", "")

    assert result.exit_code == 2
    assert "Interactive shell requires a TTY." in combined


def test_bare_root_tty_launches_shell(monkeypatch) -> None:
    monkeypatch.setattr(
        "harnessbridge.runtime._internal_cli_root._interactive_stdio_available",
        lambda: True,
    )
    monkeypatch.setattr(
        "harnessbridge.runtime._internal_cli_root._run_shell", lambda options: 7
    )

    result = runner.invoke(app, [])

    assert result.exit_code == 7


def test_run_shell_keeps_prompting_after_a_run() -> None:
    stateful_lines = iter(["pi run 'fix tests'", "exit"])
    observed: dict[str, object] = {"calls": 0}

    @dataclass
    class FakeSession:
        def prompt(self, prompt_text: str) -> str:
            return next(stateful_lines)

    def fake_run_prompt(
        options: CLIOptions,
        *,
        prompt_text: str,
        prompt_args: tuple[str, ...],
        harness: str | None,
    ) -> RunResult:
        observed["calls"] = int(observed["calls"]) + 1
        observed["harness"] = harness
        observed["prompt_text"] = prompt_text
        observed["thread_file"] = options.thread_file
        timestamp = datetime(2026, 6, 10, tzinfo=timezone.utc)
        return RunResult(
            harness=harness or "pi",
            status=RunStatus.SUCCEEDED,
            prompt=prompt_text,
            cwd="/repo",
            command=["pi", "-p", prompt_text],
            returncode=0,
            pid=123,
            started_at=timestamp,
            finished_at=timestamp,
            duration_seconds=0.0,
            completion_method="process_exit",
            stdout="done",
            stderr="",
            done_file=None,
            capture_strategy="full",
        )

    services = ShellServices(run_prompt=fake_run_prompt)

    exit_code = run_shell(
        CLIOptions.empty(),
        services=services,
        session_factory=lambda state: FakeSession(),
    )

    assert exit_code == 0
    assert observed["calls"] == 1
    assert observed["harness"] == "pi"
    assert observed["prompt_text"] == "fix tests"
    assert observed["thread_file"] is not None


def test_shell_prompt_default_is_body_only(capsys) -> None:
    sample = RunResult(
        harness="pi",
        status=RunStatus.SUCCEEDED,
        prompt="hi",
        cwd="/tmp/project",
        command=["pi"],
        returncode=0,
        pid=123,
        started_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        finished_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        duration_seconds=1.0,
        completion_method="process_exit",
        stdout="structured stdout",
        stderr="warning on stderr\n",
        done_file=None,
        final_message="final answer",
        resolved_model="provider/model",
    )

    services = ShellServices(run_prompt=lambda *_, **__: sample)
    state = ShellState.from_cli_options(CLIOptions.empty())

    execute_shell_line("prompt hi", state, services=services)

    captured = capsys.readouterr()
    assert captured.out == "final answer\n"
    assert captured.err == ""


def test_shell_debug_on_restores_human_result_rendering(capsys) -> None:
    sample = RunResult(
        harness="pi",
        status=RunStatus.SUCCEEDED,
        prompt="hi",
        cwd="/tmp/project",
        command=["pi"],
        returncode=0,
        pid=123,
        started_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        finished_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        duration_seconds=1.0,
        completion_method="process_exit",
        stdout="structured stdout",
        stderr="warning on stderr\n",
        done_file=None,
        final_message="final answer",
        resolved_model="provider/model",
    )

    services = ShellServices(run_prompt=lambda *_, **__: sample)
    state = ShellState.from_cli_options(CLIOptions.empty())

    execute_shell_line("set debug on", state, services=services)
    execute_shell_line("prompt hi", state, services=services)

    captured = capsys.readouterr()
    assert "SUCCESS  pi/provider/model" in captured.out
    assert "Run details:" in captured.out
    assert "Final output:" in captured.out
    assert "warning on stderr" in captured.err


def test_shell_toolbar_includes_provider_and_model_from_prefixed_model() -> None:
    state = ShellState.from_cli_options(CLIOptions.empty())
    state.update_option("model", "opencode-go/deepseek-v4-flash")

    toolbar = render_toolbar(state)

    assert "provider=opencode-go" in toolbar
    assert "model=deepseek-v4-flash" in toolbar
