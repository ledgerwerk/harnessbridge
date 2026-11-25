from __future__ import annotations

import errno
import io
import json
import logging
import signal
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from harnessbridge_codex.harness import CodexHarness
from harnessbridge_opencode.harness import OpenCodeHarness
from harnessbridge_pi.harness import PiHarness

from harnessbridge.adapters.base import BaseHarness
from harnessbridge.adapters.copilot import CopilotHarness
from harnessbridge.adapters.copilot_support import CopilotRuntimeConfig
from harnessbridge.config import ResolvedProvider, SessionLedgerConfig
from harnessbridge.errors import LaunchError
from harnessbridge.models import (
    HarnessbridgeSessionRef,
    RunStatus,
    RunStreamItem,
    SessionCleanup,
)
from harnessbridge.runtime import registry as runtime_registry
from harnessbridge.runtime._internal_supervisor import (
    build_child_env,
    build_dry_run_payload,
    build_preview,
    prepare_run,
    run_once,
    run_stream,
)
from harnessbridge.runtime.supervisor_sessions import (
    cleanup_native_session_for_harnessbridge_mode,
)

_SUP_MOD = "harnessbridge.runtime._internal_supervisor"


class FakeHarness(BaseHarness):
    name = "fake"
    executable = "fake-agent"

    def is_available(self) -> bool:
        return True

    def build_command(
        self,
        prompt: str,
        *,
        model: str | None = None,
        agent_name: str | None = None,
        variant: str | None = None,
        live_output: bool = False,
        structured_output: bool = False,
        final_message_path: str | None = None,
        session_title: str | None = None,
        extensions: object | None = None,
        cwd: str | None = None,
    ) -> list[str]:
        del (
            model,
            agent_name,
            variant,
            live_output,
            structured_output,
            final_message_path,
            session_title,
            extensions,
            cwd,
        )
        return ["fake-agent", prompt]

    def supports_native_completion(self) -> bool:
        return True

    def supports_structured_output(self) -> bool:
        return False

    def default_structured_output(self) -> bool:
        return False

    def supports_final_message_file(self) -> bool:
        return False

    def completion_hint(self) -> str | None:
        return None

    def parse_event_line(self, line: str) -> dict[str, Any] | None:
        del line
        return None

    def classify_terminal_event(self, event: dict[str, Any]) -> RunStatus | None:
        del event
        return None

    def inject_prompt_suffix(self, prompt: str, done_file: str | None) -> str:
        if not done_file:
            return prompt
        return f"{prompt}\n{done_file}"


class RecordingStdin:
    def __init__(self) -> None:
        self.value = ""
        self.closed = False

    def write(self, text: str) -> int:
        self.value += text
        return len(text)

    def close(self) -> None:
        self.closed = True


class BrokenPipeStdin(RecordingStdin):
    def write(self, text: str) -> int:
        del text
        raise BrokenPipeError(errno.EPIPE, "Broken pipe")


class FakeProcess:
    def __init__(
        self,
        *,
        poll_results: list[int | None],
        stdout: str = "stdout",
        stderr: str = "stderr",
        wait_timeouts: int = 0,
    ) -> None:
        self.pid = 4321
        self._poll_results = list(poll_results)
        self._poll_index = 0
        self.stdout_value = stdout
        self.stderr_value = stderr
        self.stdout = io.StringIO(stdout)
        self.stderr = io.StringIO(stderr)
        self.stdin = RecordingStdin()
        self.wait_timeouts = wait_timeouts
        self.returncode: int | None = None
        self.wait_calls: list[float | None] = []

    def poll(self) -> int | None:
        if self.returncode is not None:
            return self.returncode
        if self._poll_index >= len(self._poll_results):
            return None
        result = self._poll_results[self._poll_index]
        self._poll_index += 1
        if result is not None:
            self.returncode = result
        return result

    def wait(self, timeout: float | None = None) -> int:
        self.wait_calls.append(timeout)
        if self.wait_timeouts > 0:
            self.wait_timeouts -= 1
            raise subprocess.TimeoutExpired(cmd=["fake-agent"], timeout=timeout or 0.0)
        if self.returncode is None:
            self.returncode = 0
        return self.returncode


class StructuredFakeHarness(FakeHarness):
    def default_structured_output(self) -> bool:
        return True

    def supports_structured_output(self) -> bool:
        return True

    def supports_final_message_file(self) -> bool:
        return True

    def parse_event_line(self, line: str) -> dict[str, Any] | None:
        if not line.strip():
            return None
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            return None
        return event if isinstance(event, dict) else None

    def classify_terminal_event(self, event: dict[str, Any]) -> RunStatus | None:
        event_type = event.get("type")
        if event_type == "turn.completed":
            return RunStatus.SUCCEEDED

        if event_type in {"turn.failed", "error"}:
            return RunStatus.FAILED
        return None

    def build_command(
        self,
        prompt: str,
        *,
        model: str | None = None,
        agent_name: str | None = None,
        variant: str | None = None,
        live_output: bool = False,
        structured_output: bool = False,
        final_message_path: str | None = None,
        session_title: str | None = None,
        extensions: object | None = None,
        cwd: str | None = None,
    ) -> list[str]:
        del live_output, session_title, extensions, cwd
        command = ["fake-agent"]
        if model:
            command.extend(["--model", model])
        if agent_name:
            command.extend(["--agent", agent_name])
        if variant:
            command.extend(["--variant", variant])
        if structured_output:
            command.append("--json")
        if final_message_path:
            command.extend(["--output-last-message", final_message_path])
        command.append(prompt)
        return command


class StdinFakeHarness(FakeHarness):
    def build_command(
        self,
        prompt: str,
        *,
        model: str | None = None,
        agent_name: str | None = None,
        variant: str | None = None,
        live_output: bool = False,
        structured_output: bool = False,
        final_message_path: str | None = None,
        session_title: str | None = None,
        extensions: object | None = None,
        cwd: str | None = None,
    ) -> list[str]:
        del (
            prompt,
            model,
            agent_name,
            variant,
            live_output,
            structured_output,
            final_message_path,
            session_title,
            extensions,
            cwd,
        )
        return ["fake-agent", "-"]

    def prompt_via_stdin(self) -> bool:
        return True


class OpenCodeArgHarness(FakeHarness):
    name = "opencode"

    def build_command(
        self,
        prompt: str,
        *,
        model: str | None = None,
        agent_name: str | None = None,
        variant: str | None = None,
        live_output: bool = False,
        structured_output: bool = False,
        final_message_path: str | None = None,
        session_title: str | None = None,
        extensions: object | None = None,
        cwd: str | None = None,
    ) -> list[str]:
        del (
            model,
            agent_name,
            variant,
            live_output,
            final_message_path,
            session_title,
            extensions,
            cwd,
        )
        command = ["opencode", "run"]
        if structured_output:
            command.extend(["--format", "json"])
        command.append(prompt)
        return command


class AvailablePiHarness(PiHarness):
    def is_available(self) -> bool:
        return True


class FakeCapture:
    def __init__(
        self,
        *,
        terminal_status: RunStatus | None = None,
        terminal_event: dict[str, Any] | None = None,
        terminal_event_seen_at: float | None = None,
        stdout: str = "",
        stderr: str = "",
        event_count: int = 0,
        stdout_truncated: bool = False,
        stderr_truncated: bool = False,
    ) -> None:
        self._terminal_status = terminal_status
        self._terminal_event = terminal_event
        self._terminal_event_seen_at = terminal_event_seen_at
        self._stdout = stdout
        self._stderr = stderr
        self._event_count = event_count
        self._stdout_truncated = stdout_truncated
        self._stderr_truncated = stderr_truncated

    def snapshot_terminal_state(
        self,
    ) -> tuple[RunStatus | None, dict[str, Any] | None, float | None]:
        return self._terminal_status, self._terminal_event, self._terminal_event_seen_at

    def collected_output(self, capture_output: bool) -> tuple[str | None, str | None]:
        if not capture_output:
            return None, None
        return self._stdout, self._stderr

    def collected_events(self, collect_events: bool) -> None:
        del collect_events

    def byte_counts(self) -> tuple[int, int]:
        return (
            len(self._stdout.encode("utf-8")),
            len(self._stderr.encode("utf-8")),
        )

    def structured_event_count(self) -> int:
        return self._event_count

    def truncation_flags(self) -> tuple[bool, bool]:
        return self._stdout_truncated, self._stderr_truncated


def _resolved_runtime_context(**runtime_overrides: Any) -> object:
    primary_config_root = runtime_overrides.pop("primary_config_root", None)
    discovered_config_files = runtime_overrides.pop("discovered_config_files", ())
    extensions = runtime_overrides.pop("extensions", ResolvedProvider())
    selected_profile = runtime_overrides.pop("selected_profile", None)
    session_ledger = runtime_overrides.pop("session_ledger", SessionLedgerConfig())
    runtime_config = type(
        "ResolvedRuntimeConfig",
        (),
        {
            "harness": None,
            "model": None,
            "agent_name": None,
            "variant": None,
            "session_mode": "harnessbridge",
            "cwd": None,
            "timeout": None,
            "done_file": None,
            "prompt_template_file": None,
            "poll_interval_seconds": None,
            "terminate_grace_seconds": None,
            "kill_grace_seconds": None,
            "thread_join_timeout_seconds": None,
            "capture_strategy": None,
            "max_stdout_bytes": None,
            "max_stderr_bytes": None,
            "max_combined_output_bytes": None,
            "collect_events": None,
            "env": None,
            "json_output": None,
            **runtime_overrides,
        },
    )()
    return type(
        "RuntimeContext",
        (),
        {
            "primary_config_root": primary_config_root,
            "discovered_config_files": discovered_config_files,
            "merged_config": type(
                "MergedConfig",
                (),
                {"selected_profile": selected_profile, "layers": ()},
            )(),
            "runtime_config": runtime_config,
            "extensions": extensions,
            "session_ledger": session_ledger,
            "source_for": lambda self, key: None,
        },
    )()


def test_build_child_env_applies_policy(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    profiles_dir = tmp_path / "profiles"
    profiles_dir.mkdir()
    config_file.write_text(
        """
default_harness = "pi"

[default_profile]
pi = "readonly"
""".strip(),
        encoding="utf-8",
    )
    (profiles_dir / "readonly.toml").write_text(
        """
[harness.pi]
env_policy = "allowlist"
pass_env = ["PATH", "DROP_ME"]
unset_env = ["DROP_ME", "OPENAI_API_KEY"]
env = { OPENAI_API_KEY = "configured", NORMAL = "visible" }
""".strip(),
        encoding="utf-8",
    )
    prepared = prepare_run("hi", harness="pi", config_file=str(config_file))

    child_env = build_child_env(
        prepared,
        inherited_env={"PATH": "/bin", "DROP_ME": "drop", "OTHER": "ignored"},
    )

    assert child_env["PATH"] == "/bin"
    assert child_env["NORMAL"] == "visible"
    assert "OTHER" not in child_env
    assert "DROP_ME" not in child_env
    assert "OPENAI_API_KEY" not in child_env


@pytest.fixture
def fake_harness(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(f"{_SUP_MOD}.get_harness", lambda agent: FakeHarness())


def test_run_once_returns_success_on_normal_exit(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None
) -> None:
    process = FakeProcess(poll_results=[0])
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(harness="codex", prompt="fix it")

    assert result.status == RunStatus.SUCCEEDED
    assert result.completion_method == "process_exit"
    assert result.returncode == 0


def test_run_once_returns_launch_error_for_unsupported_agent() -> None:
    result = run_once(harness="bad", prompt="fix it")

    assert result.harness == "bad"
    assert result.status == RunStatus.LAUNCH_ERROR
    assert result.completion_method == "launch_error"
    assert result.command == []
    assert result.returncode is None
    assert result.pid is None
    assert "Unsupported harness 'bad'" in (result.stderr or "")


def test_run_once_returns_launch_error_when_harness_not_installed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class UnavailableHarness(FakeHarness):
        def is_available(self) -> bool:
            return False

    monkeypatch.setattr(f"{_SUP_MOD}.get_harness", lambda agent: UnavailableHarness())

    result = run_once(harness="codex", prompt="fix it")

    assert result.harness == "codex"
    assert result.status == RunStatus.LAUNCH_ERROR
    assert result.completion_method == "launch_error"
    assert result.command == []
    assert result.returncode is None
    assert result.pid is None
    assert "not installed or not available on PATH" in (result.stderr or "")


def test_run_once_returns_launch_error_when_process_cannot_start(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None
) -> None:
    def raise_oserror(*args, **kwargs):
        raise OSError("boom")

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", raise_oserror)

    result = run_once(harness="codex", prompt="fix it")

    assert result.harness == "codex"
    assert result.status == RunStatus.LAUNCH_ERROR
    assert result.completion_method == "launch_error"
    assert result.command == ["fake-agent", "fix it"]
    assert result.returncode is None
    assert result.pid is None
    assert result.stdout is None
    assert result.done_file is None
    assert "Failed to launch 'codex': boom" == result.stderr


def test_run_once_writes_prompt_via_stdin_when_harness_requests_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(poll_results=[0])
    captured_popen_kwargs: dict[str, Any] = {}

    monkeypatch.setattr(f"{_SUP_MOD}.get_harness", lambda agent: StdinFakeHarness())

    def fake_popen(*args, **kwargs):
        captured_popen_kwargs.update(kwargs)
        return process

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", fake_popen)

    result = run_once(harness="pi", prompt="fix it from stdin")

    assert result.status == RunStatus.SUCCEEDED
    assert result.command == ["fake-agent", "-"]
    assert captured_popen_kwargs["stdin"] == subprocess.PIPE
    assert process.stdin.value == "fix it from stdin"
    assert process.stdin.closed is True


def test_run_once_stdin_write_error_surfaces_child_exit_details(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(poll_results=[2], stderr="pi login required")
    process.stdin = BrokenPipeStdin()

    monkeypatch.setattr(f"{_SUP_MOD}.get_harness", lambda agent: StdinFakeHarness())
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(harness="pi", prompt="fix it from stdin")

    assert result.status == RunStatus.LAUNCH_ERROR
    assert result.completion_method == "launch_error"
    assert "Failed to write prompt to 'pi'" in (result.stderr or "")
    assert "child exited early with code 2" in (result.stderr or "")
    assert "pi login required" in (result.stderr or "")


def test_run_once_retries_opencode_with_stdin_after_e2big(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prompt = "x" * 100
    process = FakeProcess(poll_results=[0])
    popen_calls: list[dict[str, Any]] = []

    monkeypatch.setattr(f"{_SUP_MOD}.get_harness", lambda agent: OpenCodeArgHarness())

    def fake_popen(command, **kwargs):
        popen_calls.append({"command": list(command), "kwargs": dict(kwargs)})
        if len(popen_calls) == 1:
            raise OSError(errno.E2BIG, "Argument list too long")
        return process

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", fake_popen)

    result = run_once(harness="opencode", prompt=prompt)

    assert result.status == RunStatus.SUCCEEDED
    assert len(popen_calls) == 2
    assert popen_calls[0]["command"][-1] == prompt
    assert popen_calls[0]["kwargs"]["stdin"] is None
    assert popen_calls[1]["command"][-1] == "-"
    assert popen_calls[1]["kwargs"]["stdin"] == subprocess.PIPE
    assert process.stdin.value == prompt
    assert process.stdin.closed is True


def test_run_once_returns_timeout_when_process_exceeds_limit(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None
) -> None:
    process = FakeProcess(poll_results=[None, None, None], wait_timeouts=1)
    monotonic_values = iter([0.0, 0.0, 0.05, 0.2])
    signals: list[int] = []

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr(f"{_SUP_MOD}.time.monotonic", lambda: next(monotonic_values))
    monkeypatch.setattr(f"{_SUP_MOD}.time.sleep", lambda _: None)

    def fake_killpg(pid: int, sig: int) -> None:
        signals.append(sig)
        process.returncode = -sig

    monkeypatch.setattr(f"{_SUP_MOD}.os.killpg", fake_killpg)

    result = run_once(harness="codex", prompt="fix it", timeout=0.1)

    assert result.status == RunStatus.TIMED_OUT
    assert result.completion_method == "timeout_then_sigkill"
    assert signals == [15, 9]


def test_run_once_detects_done_file_creation(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None, tmp_path: Path
) -> None:
    process = FakeProcess(poll_results=[None, None, None])
    done_file = tmp_path / "done.json"
    signals: list[int] = []
    sleep_calls = {"count": 0}

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    def fake_sleep(_: float) -> None:
        sleep_calls["count"] += 1
        if sleep_calls["count"] == 1:
            done_file.write_text('{"status": "done"}', encoding="utf-8")

    monkeypatch.setattr(f"{_SUP_MOD}.time.sleep", fake_sleep)

    def fake_killpg(pid: int, sig: int) -> None:
        signals.append(sig)
        process.returncode = -sig

    monkeypatch.setattr(f"{_SUP_MOD}.os.killpg", fake_killpg)

    result = run_once(harness="codex", prompt="fix it", done_file=str(done_file))

    assert result.status == RunStatus.SUCCEEDED
    assert result.completion_method == "done_file_then_sigterm"
    assert result.done_file == str(done_file.resolve())
    assert signals == [15]


def test_run_once_passes_resolved_env_to_subprocess(
    monkeypatch: pytest.MonkeyPatch,
    fake_harness: None,
) -> None:
    process = FakeProcess(poll_results=[0])
    captured_env: dict[str, str] = {}

    monkeypatch.setattr(
        f"{_SUP_MOD}.resolve_runtime_context",
        lambda **kwargs: _resolved_runtime_context(
            harness="codex",
            env={"FROM_CONFIG": "config", "SHARED": "resolved"},
        ),
    )

    def fake_popen(*args, **kwargs):
        captured_env.update(kwargs["env"])
        return process

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", fake_popen)

    result = run_once(
        harness="codex",
        prompt="fix it",
        env={"FROM_CLI": "cli", "SHARED": "cli"},
    )

    assert result.status == RunStatus.SUCCEEDED
    assert captured_env["FROM_CONFIG"] == "config"
    assert captured_env["SHARED"] == "resolved"


def test_run_once_hard_kills_if_graceful_terminate_fails(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None, tmp_path: Path
) -> None:
    process = FakeProcess(poll_results=[None, None, None], wait_timeouts=1)
    done_file = tmp_path / "done.json"
    signals: list[int] = []

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr(f"{_SUP_MOD}._done_file_is_ready", lambda _: True)

    def fake_killpg(pid: int, sig: int) -> None:
        signals.append(sig)
        process.returncode = -sig

    monkeypatch.setattr(f"{_SUP_MOD}.os.killpg", fake_killpg)

    result = run_once(harness="codex", prompt="fix it", done_file=str(done_file))

    assert result.status == RunStatus.SUCCEEDED
    assert result.completion_method == "done_file_then_sigkill"
    assert signals == [15, 9]


def test_run_once_terminates_lingering_process_after_terminal_event(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(
        poll_results=[None, None], stdout='{"type": "turn.completed"}\n'
    )
    signals: list[int] = []

    monkeypatch.setattr(
        f"{_SUP_MOD}.get_harness", lambda agent: StructuredFakeHarness()
    )
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr(
        f"{_SUP_MOD}._start_capture_threads",
        lambda *args, **kwargs: (
            FakeCapture(
                terminal_status=RunStatus.SUCCEEDED,
                terminal_event={"type": "turn.completed"},
                terminal_event_seen_at=0.0,
                stdout='{"type": "turn.completed"}\n',
            ),
            [],
        ),
    )
    monkeypatch.setattr(f"{_SUP_MOD}.time.monotonic", lambda: 2.1)

    def fake_killpg(pid: int, sig: int) -> None:
        signals.append(sig)
        process.returncode = -sig

    monkeypatch.setattr(f"{_SUP_MOD}.os.killpg", fake_killpg)

    result = run_once(harness="codex", prompt="fix it")

    assert result.status == RunStatus.SUCCEEDED
    assert result.completion_method == "terminal_event_then_sigterm"
    assert result.terminal_event == {"type": "turn.completed"}
    assert signals == [15]


def test_run_once_marks_failure_terminal_event_as_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(poll_results=[None, None], stdout="")
    signals: list[int] = []

    monkeypatch.setattr(
        f"{_SUP_MOD}.get_harness", lambda agent: StructuredFakeHarness()
    )
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr(
        f"{_SUP_MOD}._start_capture_threads",
        lambda *args, **kwargs: (
            FakeCapture(
                terminal_status=RunStatus.FAILED,
                terminal_event={"type": "turn.failed", "message": "boom"},
                terminal_event_seen_at=0.0,
                stdout="",
            ),
            [],
        ),
    )
    monkeypatch.setattr(f"{_SUP_MOD}.time.monotonic", lambda: 2.1)

    def fake_killpg(pid: int, sig: int) -> None:
        signals.append(sig)
        process.returncode = -sig

    monkeypatch.setattr(f"{_SUP_MOD}.os.killpg", fake_killpg)

    result = run_once(harness="codex", prompt="fix it")

    assert result.status == RunStatus.FAILED
    assert result.completion_method == "terminal_event_then_sigterm"
    assert result.terminal_event == {"type": "turn.failed", "message": "boom"}
    assert signals == [15]


def test_run_once_reads_final_message_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    final_message_path = tmp_path / "final.txt"
    process = FakeProcess(poll_results=[0], stdout='{"type": "turn.completed"}\n')

    monkeypatch.setattr(
        f"{_SUP_MOD}.get_harness", lambda agent: StructuredFakeHarness()
    )
    monkeypatch.setattr(
        f"{_SUP_MOD}._prepare_final_message_path",
        lambda harness, structured_output: str(final_message_path),
    )

    def fake_popen(*args, **kwargs):
        final_message_path.write_text("completed summary\n", encoding="utf-8")
        return process

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", fake_popen)

    result = run_once(harness="codex", prompt="fix it")

    assert result.status == RunStatus.SUCCEEDED
    assert result.final_message == "completed summary\n"
    assert result.command[:2] == ["fake-agent", "--json"]
    assert result.structured_output is True
    assert result.output_preview == "completed summary"


def test_prepare_run_applies_template_before_done_file_suffix(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None, tmp_path: Path
) -> None:
    template_file = tmp_path / "prompt_template.md"
    done_file = tmp_path / "done.json"
    template_file.write_text("Header\n\n{{prompt}}\n", encoding="utf-8")

    prepared = prepare_run(
        harness="codex",
        prompt="fix it",
        prompt_template_file=str(template_file),
        done_file=str(done_file),
    )

    assert prepared.final_prompt == f"Header\n\nfix it\n\n{done_file.resolve()}"
    assert prepared.resolved_prompt_template_file == str(template_file.resolve())
    assert prepared.resolved_done_file == str(done_file.resolve())


def test_prepare_run_expands_slash_prompts_before_done_file_suffix(
    fake_harness: None,
    tmp_path: Path,
) -> None:
    config_file = tmp_path / "config.toml"
    prompts_dir = tmp_path / "prompts"
    done_file = tmp_path / "done.json"
    prompts_dir.mkdir()
    config_file.write_text('default_harness = "codex"\n', encoding="utf-8")
    (prompts_dir / "test.md").write_text(
        "---\ndescription: Run tests\n---\nExpanded body\n",
        encoding="utf-8",
    )

    prepared = prepare_run(
        prompt="/test",
        config_file=str(config_file),
        done_file=str(done_file),
    )

    assert prepared.prompt_after_slash_prompt_expansion == "Expanded body\n"
    assert prepared.final_prompt == f"Expanded body\n\n{done_file.resolve()}"
    assert [invocation.name for invocation in prepared.slash_prompt_invocations] == [
        "test"
    ]


def test_prepare_run_applies_external_prompt_args_to_top_level_slash_prompts(
    fake_harness: None,
    tmp_path: Path,
) -> None:
    config_file = tmp_path / "config.toml"
    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    config_file.write_text('default_harness = "codex"\n', encoding="utf-8")
    (prompts_dir / "coverage.md").write_text(
        "---\ndescription: coverage\n---\nIncrease coverage by adding $1 tests.\n",
        encoding="utf-8",
    )

    prepared = prepare_run(
        prompt="/coverage",
        prompt_args=("1",),
        config_file=str(config_file),
    )

    assert prepared.prompt_after_slash_prompt_expansion == (
        "Increase coverage by adding 1 tests.\n"
    )
    assert prepared.prompt_args == ("1",)
    assert prepared.slash_prompt_invocations[0].args == ("1",)


def test_prepare_run_wraps_thread_after_slash_prompt_expansion_before_done_file_suffix(
    fake_harness: None,
    tmp_path: Path,
) -> None:
    config_file = tmp_path / "config.toml"
    prompts_dir = tmp_path / "prompts"
    thread_file = tmp_path / "thread.md"
    done_file = tmp_path / "done.json"
    prompts_dir.mkdir()
    config_file.write_text('default_harness = "codex"\n', encoding="utf-8")
    (prompts_dir / "test.md").write_text(
        "---\ndescription: Run tests\n---\nExpanded body\n",
        encoding="utf-8",
    )
    thread_file.write_text(
        "## Turn 1\n\n### User\n\nold prompt\n\n### Assistant\n\nold answer\n",
        encoding="utf-8",
    )

    prepared = prepare_run(
        prompt="/test",
        config_file=str(config_file),
        thread_file=str(thread_file),
        done_file=str(done_file),
    )

    assert prepared.prompt_after_slash_prompt_expansion == "Expanded body\n"
    assert prepared.thread_prompt == "Expanded body\n"
    assert prepared.thread_file == str(thread_file.resolve())
    assert "## Turn 1" in prepared.final_prompt
    assert "# Current user request\n\nExpanded body\n" in prepared.final_prompt
    assert prepared.final_prompt.endswith(f"\n{done_file.resolve()}")


def test_prepare_run_can_take_harness_from_command_frontmatter(
    fake_harness: None,
    tmp_path: Path,
) -> None:
    config_file = tmp_path / "config.toml"
    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    config_file.write_text("", encoding="utf-8")
    (prompts_dir / "test.md").write_text(
        "---\ndescription: Run tests\nharness: codex\n---\nExpanded body\n",
        encoding="utf-8",
    )

    prepared = prepare_run(prompt="/test", config_file=str(config_file))

    assert prepared.runtime_config.harness == "codex"
    assert prepared.final_prompt == "Expanded body\n"


def test_prepare_run_re_resolves_harness_specific_model_from_command_harness(
    fake_harness: None,
    tmp_path: Path,
) -> None:
    config_file = tmp_path / "config.toml"
    prompts_dir = tmp_path / "prompts"
    profiles_dir = tmp_path / "profiles"
    prompts_dir.mkdir()
    profiles_dir.mkdir()
    config_file.write_text(
        "\n".join(
            [
                "[default_profile]",
                'codex = "review"',
            ]
        ),
        encoding="utf-8",
    )
    (profiles_dir / "review.toml").write_text(
        '[harness.codex]\nmodel = "gpt-5"\n',
        encoding="utf-8",
    )
    (prompts_dir / "test.md").write_text(
        "---\ndescription: Run tests\nharness: codex\n---\nExpanded body\n",
        encoding="utf-8",
    )

    prepared = prepare_run(prompt="/test", config_file=str(config_file))

    assert prepared.runtime_config.harness == "codex"
    assert prepared.runtime_config.model == "gpt-5"
    assert prepared.resolved_value_sources["harness"].origin == "slash_prompt"
    assert prepared.resolved_value_sources["model"].origin == "config"


def test_run_once_applies_prompt_template_file(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None, tmp_path: Path
) -> None:
    process = FakeProcess(poll_results=[0])
    template_file = tmp_path / "prompt_template.md"
    template_file.write_text("# Task\n\n{{prompt}}\n", encoding="utf-8")

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(
        harness="codex",
        prompt="fix it",
        prompt_template_file=str(template_file),
    )

    assert result.command == ["fake-agent", "# Task\n\nfix it\n"]
    assert result.prompt == "# Task\n\nfix it\n"


def test_build_dry_run_payload_includes_thread_metadata(
    fake_harness: None,
    tmp_path: Path,
) -> None:
    thread_file = tmp_path / "thread.md"
    thread_file.write_text("abcdef", encoding="utf-8")

    prepared = prepare_run(
        harness="codex",
        prompt="fix it",
        thread_file=str(thread_file),
        thread_max_chars=4,
    )
    payload = build_dry_run_payload(prepared, original_prompt="fix it")

    assert payload["thread"] == {
        "file": str(thread_file.resolve()),
        "exists": True,
        "original_chars": 6,
        "included_chars": 4,
        "truncated": True,
    }


def test_build_dry_run_payload_includes_prompt_arguments(
    fake_harness: None,
    tmp_path: Path,
) -> None:
    config_file = tmp_path / "config.toml"
    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    config_file.write_text('default_harness = "codex"\n', encoding="utf-8")
    (prompts_dir / "coverage.md").write_text(
        "---\ndescription: coverage\n---\nIncrease coverage by adding $1 tests.\n",
        encoding="utf-8",
    )

    prepared = prepare_run(
        harness="codex",
        prompt="/coverage",
        prompt_args=("1",),
        config_file=str(config_file),
    )
    payload = build_dry_run_payload(prepared, original_prompt="/coverage")

    assert payload["prompt"]["arguments"] == ["1"]
    assert payload["prepared"]["slash_prompt_invocations"][0]["args"] == ["1"]


def test_build_dry_run_payload_includes_session_ledger_config(
    fake_harness: None,
    tmp_path: Path,
) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "codex"',
                "",
                "[session_ledger]",
                "store_prompts = false",
            ]
        ),
        encoding="utf-8",
    )

    prepared = prepare_run(
        harness="codex",
        prompt="fix it",
        config_file=str(config_file),
    )
    payload = build_dry_run_payload(prepared, original_prompt="fix it")

    assert payload["config"]["session_ledger"] == {
        "enabled": True,
        "store_prompts": False,
        "store_assistant_text": True,
    }


def test_run_once_rejects_template_without_placeholder(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None, tmp_path: Path
) -> None:
    template_file = tmp_path / "prompt_template.md"
    template_file.write_text("# Task\n\nNo placeholder here.\n", encoding="utf-8")

    result = run_once(
        harness="codex",
        prompt="fix it",
        prompt_template_file=str(template_file),
    )

    assert result.status == RunStatus.LAUNCH_ERROR
    assert result.completion_method == "launch_error"
    assert result.command == []
    assert "must contain {{prompt}} or %PROMPT%" in (result.stderr or "")


def test_run_once_resolves_relative_prompt_template_file_against_cwd(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    process = FakeProcess(poll_results=[0])
    template_file = tmp_path / "prompt_template.md"
    template_file.write_text("Wrapped: %PROMPT%", encoding="utf-8")

    monkeypatch.setattr(
        f"{_SUP_MOD}.resolve_runtime_context",
        lambda **kwargs: _resolved_runtime_context(
            harness="codex",
            cwd=str(tmp_path),
            prompt_template_file="prompt_template.md",
        ),
    )
    monkeypatch.setattr(f"{_SUP_MOD}.get_harness", lambda agent: FakeHarness())
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(prompt="fix it")

    assert result.prompt == "Wrapped: fix it"


def test_run_once_applies_template_before_done_file_suffix(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None, tmp_path: Path
) -> None:
    process = FakeProcess(poll_results=[0])
    template_file = tmp_path / "prompt_template.md"
    done_file = tmp_path / "done.json"
    template_file.write_text("Header\n\n{{prompt}}\n", encoding="utf-8")

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(
        harness="codex",
        prompt="fix it",
        prompt_template_file=str(template_file),
        done_file=str(done_file),
    )

    assert result.prompt == f"Header\n\nfix it\n\n{done_file.resolve()}"


def test_run_once_with_thread_appends_after_success(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None, tmp_path: Path
) -> None:
    process = FakeProcess(poll_results=[0], stdout="assistant reply")
    thread_file = tmp_path / ".hbridge" / "threads" / "demo.md"

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(
        harness="codex",
        prompt="fix it",
        thread_file=str(thread_file),
    )

    assert result.status == RunStatus.SUCCEEDED
    content = thread_file.read_text(encoding="utf-8")
    assert "## Turn 1" in content
    assert "### User\n\nfix it" in content
    assert "### Assistant\n\nassistant reply" in content


def test_second_run_with_thread_loads_previous_content_into_prompt(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None, tmp_path: Path
) -> None:
    processes = iter(
        [
            FakeProcess(poll_results=[0], stdout="first reply"),
            FakeProcess(poll_results=[0], stdout="second reply"),
        ]
    )
    thread_file = tmp_path / "thread.md"

    monkeypatch.setattr(
        f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: next(processes)
    )

    first = run_once(
        harness="codex",
        prompt="first prompt",
        thread_file=str(thread_file),
    )
    second = run_once(
        harness="codex",
        prompt="second prompt",
        thread_file=str(thread_file),
    )

    assert first.status == RunStatus.SUCCEEDED
    assert "first reply" in second.command[1]
    assert "# Previous thread" in second.command[1]
    assert "# Current user request\n\nsecond prompt" in second.command[1]
    assert "## Turn 2" in thread_file.read_text(encoding="utf-8")


def test_existing_thread_content_does_not_expand_slash_prompts(
    fake_harness: None,
    tmp_path: Path,
) -> None:
    config_file = tmp_path / "config.toml"
    prompts_dir = tmp_path / "prompts"
    thread_file = tmp_path / "thread.md"
    prompts_dir.mkdir()
    config_file.write_text('default_harness = "codex"\n', encoding="utf-8")
    (prompts_dir / "test.md").write_text(
        "---\ndescription: Run tests\n---\nExpanded body\n",
        encoding="utf-8",
    )
    thread_file.write_text(
        "## Turn 1\n\n### User\n\n/test literal\n\n### Assistant\n\nok\n",
        encoding="utf-8",
    )

    prepared = prepare_run(
        prompt="/test",
        config_file=str(config_file),
        thread_file=str(thread_file),
    )

    assert "/test literal" in prepared.final_prompt
    assert "# Current user request\n\nExpanded body\n" in prepared.final_prompt


def test_append_thread_failure_becomes_runtime_warning(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None, tmp_path: Path
) -> None:
    process = FakeProcess(poll_results=[0], stdout="assistant reply")

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr(
        f"{_SUP_MOD}.append_thread_turn",
        lambda *args, **kwargs: (_ for _ in ()).throw(LaunchError("append failed")),
    )

    result = run_once(
        harness="codex",
        prompt="fix it",
        thread_file=str(tmp_path / "thread.md"),
    )

    assert result.status == RunStatus.SUCCEEDED
    assert result.runtime_warnings == ["append failed"]


def test_run_once_attaches_harnessbridge_session_and_nonfatal_ledger_warnings(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None
) -> None:
    process = FakeProcess(poll_results=[0], stdout="assistant reply")

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr(
        f"{_SUP_MOD}.write_run_session_ledger",
        lambda *args, **kwargs: HarnessbridgeSessionRef(
            id="hb_20260513T160000Z_abc12345",
            path="/tmp/hb.jsonl",
            index_path=None,
        ),
    )

    result = run_once(harness="codex", prompt="fix it")

    assert result.status == RunStatus.SUCCEEDED
    assert result.harnessbridge_session is not None
    assert result.harnessbridge_session.id == "hb_20260513T160000Z_abc12345"
    assert result.runtime_warnings == ["failed to append harnessbridge session index"]


def test_run_once_treats_ledger_write_failure_as_runtime_warning(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None
) -> None:
    process = FakeProcess(poll_results=[0], stdout="assistant reply")

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr(
        f"{_SUP_MOD}.write_run_session_ledger",
        lambda *args, **kwargs: (_ for _ in ()).throw(OSError("disk full")),
    )

    result = run_once(harness="codex", prompt="fix it")

    assert result.status == RunStatus.SUCCEEDED
    assert result.harnessbridge_session is None
    assert result.runtime_warnings == [
        "failed to write harnessbridge session ledger: disk full"
    ]


def test_launch_error_does_not_append_thread_file(tmp_path: Path) -> None:
    thread_file = tmp_path / "thread.md"

    result = run_once(harness="bad", prompt="fix it", thread_file=str(thread_file))

    assert result.status == RunStatus.LAUNCH_ERROR
    assert not thread_file.exists()


def test_run_once_returns_launch_error_for_command_runtime_conflict(
    fake_harness: None,
    tmp_path: Path,
) -> None:
    config_file = tmp_path / "config.toml"
    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    config_file.write_text('default_harness = "codex"\n', encoding="utf-8")
    (prompts_dir / "test.md").write_text(
        "---\ndescription: Run tests\nharness: opencode\n---\nExpanded body\n",
        encoding="utf-8",
    )

    result = run_once(prompt="/test", config_file=str(config_file))

    assert result.status == RunStatus.LAUNCH_ERROR
    assert "Prompt '/test'" in (result.stderr or "")
    assert "resolved harness is 'codex'" in (result.stderr or "")


def test_prepare_run_resolves_config_relative_paths_from_declaring_file(
    monkeypatch: pytest.MonkeyPatch,
    fake_harness: None,
    tmp_path: Path,
) -> None:
    config_root = tmp_path / "config-root"
    workspace = config_root / "workspace"
    templates_dir = config_root / "templates"
    artifacts_dir = config_root / "artifacts"
    config_file = config_root / "config.toml"
    workspace.mkdir(parents=True)
    templates_dir.mkdir(parents=True)
    artifacts_dir.mkdir(parents=True)
    template_file = templates_dir / "review.md"
    template_file.write_text("Wrapped: {{prompt}}", encoding="utf-8")

    monkeypatch.setattr(
        f"{_SUP_MOD}.resolve_runtime_context",
        lambda **kwargs: (
            lambda ctx: type(
                "RuntimeContext",
                (),
                {
                    "runtime_config": ctx.runtime_config,
                    "primary_config_root": ctx.primary_config_root,
                    "discovered_config_files": ctx.discovered_config_files,
                    "merged_config": ctx.merged_config,
                    "extensions": ctx.extensions,
                    "session_ledger": ctx.session_ledger,
                    "source_for": lambda self, key: config_file,
                },
            )()
        )(
            _resolved_runtime_context(
                harness="codex",
                cwd="workspace",
                prompt_template_file="templates/review.md",
                done_file="artifacts/done.json",
                primary_config_root=config_root,
                discovered_config_files=(config_file,),
            )
        ),
    )

    prepared = prepare_run(prompt="fix it")

    assert prepared.run_cwd == str(workspace.resolve())
    assert prepared.resolved_prompt_template_file == str(template_file.resolve())
    assert prepared.resolved_done_file == str((artifacts_dir / "done.json").resolve())
    assert prepared.final_prompt == (
        f"Wrapped: fix it\n{(artifacts_dir / 'done.json').resolve()}"
    )


def test_build_preview_matches_execution_command_construction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(poll_results=[0], stdout='{"type": "turn.completed"}\n')

    monkeypatch.setattr(
        f"{_SUP_MOD}.get_harness", lambda agent: StructuredFakeHarness()
    )
    monkeypatch.setattr(
        f"{_SUP_MOD}._prepare_final_message_path",
        lambda harness, structured_output: "/tmp/preview-final.txt",
    )
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    preview = build_preview(
        harness="codex",
        prompt="fix it",
        model="gpt-5",
        variant="high",
    )
    result = run_once(
        harness="codex",
        prompt="fix it",
        model="gpt-5",
        variant="high",
    )

    assert preview.command == result.command
    assert preview.command_display == (
        "fake-agent --model gpt-5 --variant high --json "
        "--output-last-message /tmp/preview-final.txt 'fix it'"
    )
    assert preview.final_message_path == "/tmp/preview-final.txt"
    assert preview.structured_output is True


def test_build_preview_records_prompt_metadata(
    monkeypatch: pytest.MonkeyPatch,
    fake_harness: None,
    tmp_path: Path,
) -> None:
    template_file = tmp_path / "prompt_template.md"
    done_file = tmp_path / "done.json"
    template_file.write_text("Header\n\n{{prompt}}\n", encoding="utf-8")

    preview = build_preview(
        harness="codex",
        prompt="fix it",
        prompt_template_file=str(template_file),
        done_file=str(done_file),
    )

    assert preview.original_prompt == "fix it"
    assert preview.final_prompt == f"Header\n\nfix it\n\n{done_file.resolve()}"
    assert preview.original_chars == len("fix it")
    assert preview.final_chars == len(preview.final_prompt)
    assert preview.templated is True
    assert preview.done_file_suffix_injected is True
    assert preview.prompt_hash
    assert preview.prompt_preview == preview.final_prompt


def test_build_preview_records_workspace_roots(
    fake_harness: None,
    tmp_path: Path,
) -> None:
    read_root = tmp_path / "read-root"
    write_root = tmp_path / "write-root"
    read_root.mkdir()
    write_root.mkdir()

    preview = build_preview(
        harness="codex",
        prompt="fix it",
        cwd=str(tmp_path),
        read_roots=("read-root",),
        write_roots=("write-root",),
    )

    assert preview.read_roots == [str(read_root.resolve())]
    assert preview.write_roots == [str(write_root.resolve())]


def test_build_preview_records_slash_prompt_invocations(
    fake_harness: None,
    tmp_path: Path,
) -> None:
    config_file = tmp_path / "config.toml"
    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    config_file.write_text('default_harness = "codex"\n', encoding="utf-8")
    (prompts_dir / "review.md").write_text(
        "---\ndescription: Review files\nagent: review\n---\nReview:\n$@\n",
        encoding="utf-8",
    )

    preview = build_preview(
        prompt="/review harnessbridge/cli.py",
        config_file=str(config_file),
    )

    assert preview.prompt_after_template == "/review harnessbridge/cli.py"
    assert (
        preview.prompt_after_slash_prompt_expansion == "Review:\nharnessbridge/cli.py\n"
    )
    assert [invocation.name for invocation in preview.slash_prompt_invocations] == [
        "review"
    ]
    assert preview.prompt_arguments == ()
    assert preview.resolved_agent_name == "review"


def test_builtin_structured_harnesses_use_json_without_live_or_collect_usage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class AvailableCodexHarness(CodexHarness):
        def is_available(self) -> bool:
            return True

    class AvailableOpenCodeHarness(OpenCodeHarness):
        def is_available(self) -> bool:
            return True

    class AvailableCopilotHarness(CopilotHarness):
        def is_available(self) -> bool:
            return True

    harnesses = {
        "pi": AvailablePiHarness(),
        "codex": AvailableCodexHarness(),
        "opencode": AvailableOpenCodeHarness(),
        "copilot": AvailableCopilotHarness(),
    }
    monkeypatch.setattr(f"{_SUP_MOD}.get_harness", lambda agent: harnesses[agent])

    pi_preview = build_preview(harness="pi", prompt="run pytest", live_output=False)
    codex_preview = build_preview(
        harness="codex",
        prompt="run pytest",
        live_output=False,
    )
    opencode_preview = build_preview(
        harness="opencode",
        prompt="run pytest",
        live_output=False,
    )
    copilot_preview = build_preview(
        harness="copilot",
        prompt="run pytest",
        live_output=False,
    )

    assert pi_preview.structured_output is True
    assert "--mode json" in pi_preview.command_display
    assert "--json" in codex_preview.command_display
    assert "--format json" in opencode_preview.command_display
    assert "--output-format json" in copilot_preview.command_display


def test_run_once_merges_synthesized_harness_env_before_runtime_env(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    config_root = tmp_path / "config-root"
    harness_root = config_root / "harnesses" / "codex"
    config_root.mkdir()
    harness_root.mkdir(parents=True)
    config_file = config_root / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "codex"',
                "",
                "[default_profile]",
                'codex = "review"',
            ]
        ),
        encoding="utf-8",
    )
    (config_root / "profiles").mkdir()
    (config_root / "profiles" / "review.toml").write_text(
        '[harness.codex]\nenv = { FROM_CONFIG = "config", SHARED = "config" }\n',
        encoding="utf-8",
    )
    process = FakeProcess(poll_results=[0])
    captured_env: dict[str, str] = {}

    class EnvHarness(FakeHarness):
        name = "codex"

        def config_env(self, *, primary_config_root: Path | None) -> dict[str, str]:
            assert primary_config_root == config_root.resolve()
            return {"CODEX_HOME": str(harness_root), "SHARED": "synthetic"}

    monkeypatch.setattr(f"{_SUP_MOD}.get_harness", lambda agent: EnvHarness())

    def fake_popen(*args, **kwargs):
        captured_env.update(kwargs["env"])
        return process

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", fake_popen)

    result = run_once(
        prompt="fix it",
        config_file=str(config_file),
        env={"FROM_CLI": "cli", "SHARED": "cli"},
    )

    assert result.status == RunStatus.SUCCEEDED
    assert captured_env["CODEX_HOME"] == str(harness_root)
    assert captured_env["FROM_CONFIG"] == "config"
    assert captured_env["FROM_CLI"] == "cli"
    assert captured_env["SHARED"] == "cli"


def test_run_once_invokes_live_callbacks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(
        poll_results=[0], stdout='{"type": "turn.completed"}\n', stderr="warn\n"
    )
    stdout_lines: list[str] = []
    stderr_lines: list[str] = []
    events: list[dict[str, Any]] = []

    monkeypatch.setattr(
        f"{_SUP_MOD}.get_harness", lambda agent: StructuredFakeHarness()
    )
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(
        harness="codex",
        prompt="fix it",
        live_output=True,
        on_stdout_line=stdout_lines.append,
        on_stderr_line=stderr_lines.append,
        on_event=lambda event, raw_line: events.append(event),
    )

    assert result.status == RunStatus.SUCCEEDED
    assert stdout_lines == ['{"type": "turn.completed"}\n']
    assert stderr_lines == ["warn\n"]
    assert events == [{"type": "turn.completed"}]


def test_run_once_truncates_large_stdout_tail(
    monkeypatch: pytest.MonkeyPatch,
    fake_harness: None,
) -> None:
    process = FakeProcess(poll_results=[0], stdout="line-1\nline-2\nline-3\n")

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(
        harness="codex",
        prompt="fix it",
        capture_strategy="tail",
        max_stdout_bytes=7,
    )

    assert result.stdout == "[harnessbridge output truncated]\nline-3\n"
    assert result.stdout_truncated is True
    assert result.stderr_truncated is False
    assert result.capture_strategy == "tail"
    assert result.stdout_bytes == len(b"line-1\nline-2\nline-3\n")
    assert result.runtime_warnings == ["stdout truncated at 21 bytes by capture policy"]


def test_run_once_truncates_large_stderr_tail(
    monkeypatch: pytest.MonkeyPatch,
    fake_harness: None,
) -> None:
    process = FakeProcess(
        poll_results=[0],
        stdout="",
        stderr="warn-1\nwarn-2\nwarn-3\n",
    )

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(
        harness="codex",
        prompt="fix it",
        capture_strategy="tail",
        max_stderr_bytes=7,
    )

    assert result.stderr == "[harnessbridge output truncated]\nwarn-3\n"
    assert result.stdout_truncated is False
    assert result.stderr_truncated is True
    assert result.capture_strategy == "tail"
    assert result.stderr_bytes == len(b"warn-1\nwarn-2\nwarn-3\n")
    assert result.runtime_warnings == ["stderr truncated at 21 bytes by capture policy"]


def test_run_once_keeps_live_callbacks_when_capture_is_capped(
    monkeypatch: pytest.MonkeyPatch,
    fake_harness: None,
) -> None:
    process = FakeProcess(poll_results=[0], stdout="a\nb\nc\n")
    stdout_lines: list[str] = []

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(
        harness="codex",
        prompt="fix it",
        capture_strategy="tail",
        max_stdout_bytes=2,
        on_stdout_line=stdout_lines.append,
    )

    assert stdout_lines == ["a\n", "b\n", "c\n"]
    assert result.stdout == "[harnessbridge output truncated]\nc\n"


def test_run_once_collects_event_transcript_when_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(
        poll_results=[0],
        stdout='{"type": "turn.completed"}\n',
        stderr="warn\n",
    )

    monkeypatch.setattr(
        f"{_SUP_MOD}.get_harness", lambda agent: StructuredFakeHarness()
    )
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(harness="codex", prompt="fix it", collect_events=True)

    assert result.events is not None
    assert [event.source for event in result.events] == ["stdout", "event", "stderr"]
    assert result.events[0].raw_line == '{"type": "turn.completed"}\n'
    assert result.events[1].event == {"type": "turn.completed"}
    assert result.events[2].raw_line == "warn\n"
    assert result.event_count == 1


def test_run_once_collects_pi_usage_from_default_json_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(
        poll_results=[0],
        stdout=(
            '{"type":"turn_end","usage":{"input_tokens":177,'
            '"output_tokens":47,"cache_read_input_tokens":4736}}\n'
        ),
    )

    monkeypatch.setattr(f"{_SUP_MOD}.get_harness", lambda agent: AvailablePiHarness())
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(harness="pi", prompt="fix it")

    assert result.structured_output is True
    assert result.events is None
    assert result.usage is not None
    assert result.usage.input_tokens == 177
    assert result.usage.output_tokens == 47
    assert result.usage.cache_read_tokens == 4736
    assert result.usage.total_tokens == 4960
    assert result.usage_source == "turn_end"
    assert result.usage_raw is not None


def test_run_once_collects_codex_usage_from_turn_completed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(
        poll_results=[0],
        stdout=(
            '{"type":"turn.completed","usage":{"input_tokens":19944,'
            '"cached_input_tokens":3456,"output_tokens":5,'
            '"reasoning_output_tokens":0}}\n'
        ),
    )
    harness = StructuredFakeHarness()
    harness.name = "codex"

    monkeypatch.setattr(f"{_SUP_MOD}.get_harness", lambda agent: harness)
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(harness="codex", prompt="fix it")

    assert result.usage is not None
    assert result.usage.input_tokens == 19944
    assert result.usage.cache_read_tokens == 3456
    assert result.usage.output_tokens == 5
    assert result.usage.reasoning_tokens == 0
    assert result.usage.total_tokens == 19949
    assert result.usage_source == "turn.completed"
    assert result.usage_raw == {
        "input_tokens": 19944,
        "cached_input_tokens": 3456,
        "output_tokens": 5,
        "reasoning_output_tokens": 0,
    }


def test_run_once_collects_opencode_usage_from_step_finish(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(
        poll_results=[0],
        stdout=(
            '{"type":"step_finish","part":{"type":"step-finish","tokens":'
            '{"total":18400,"input":16629,"output":107,"reasoning":0,'
            '"cache":{"write":0,"read":1664}},"cost":0}}\n'
        ),
    )
    harness = StructuredFakeHarness()
    harness.name = "opencode"

    monkeypatch.setattr(f"{_SUP_MOD}.get_harness", lambda agent: harness)
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(harness="opencode", prompt="fix it")

    assert result.usage is not None
    assert result.usage.input_tokens == 16629
    assert result.usage.output_tokens == 107
    assert result.usage.reasoning_tokens == 0
    assert result.usage.cache_read_tokens == 1664
    assert result.usage.cache_write_tokens == 0
    assert result.usage.total_tokens == 18400
    assert result.usage.cost is not None
    assert result.usage.cost.total == 0.0
    assert result.usage_source == "step_finish"
    assert result.usage_raw == {
        "tokens": {
            "total": 18400,
            "input": 16629,
            "output": 107,
            "reasoning": 0,
            "cache": {"write": 0, "read": 1664},
        },
        "cost": 0,
    }


def test_run_once_preserves_copilot_usage_raw_from_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(
        poll_results=[0],
        stdout=(
            '{"type":"result","usage":{"premiumRequests":1,'
            '"totalApiDurationMs":2738,"sessionDurationMs":6977,'
            '"codeChanges":{"linesAdded":0,"linesRemoved":0,'
            '"filesModified":[]}}}\n'
        ),
    )
    harness = StructuredFakeHarness()
    harness.name = "copilot"

    monkeypatch.setattr(f"{_SUP_MOD}.get_harness", lambda agent: harness)
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(harness="copilot", prompt="fix it")

    assert result.usage is None
    assert result.usage_source == "result"
    assert result.usage_raw == {
        "premiumRequests": 1,
        "totalApiDurationMs": 2738,
        "sessionDurationMs": 6977,
        "codeChanges": {
            "linesAdded": 0,
            "linesRemoved": 0,
            "filesModified": [],
        },
    }


def test_run_once_normalizes_opencode_assistant_text_from_text_event(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(
        poll_results=[0],
        stdout='{"type":"text","part":{"type":"text","text":"Hi from OpenCode"}}\n',
    )
    harness = StructuredFakeHarness()
    harness.name = "opencode"

    monkeypatch.setattr(f"{_SUP_MOD}.get_harness", lambda agent: harness)
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(harness="opencode", prompt="fix it")

    assert result.assistant_frames is not None
    assert result.assistant_frames[-1].text == "Hi from OpenCode"
    assert result.best_text == "Hi from OpenCode"


def test_run_once_normalizes_codex_assistant_text_from_item_completed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(
        poll_results=[0],
        stdout=(
            '{"type":"item.completed","item":{"id":"item_0","type":"agent_message",'
            '"text":"hi from codex"}}\n'
            '{"type":"turn.completed"}\n'
        ),
    )
    harness = StructuredFakeHarness()
    harness.name = "codex"

    monkeypatch.setattr(f"{_SUP_MOD}.get_harness", lambda agent: harness)
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(harness="codex", prompt="fix it")

    assert result.assistant_frames is not None
    assert result.assistant_frames[-1].text == "hi from codex"
    assert result.best_text == "hi from codex"


def test_run_once_normalizes_copilot_assistant_text_from_assistant_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(
        poll_results=[0],
        stdout='{"type":"assistant.message","data":{"content":"hi from copilot"}}\n',
    )
    harness = StructuredFakeHarness()
    harness.name = "copilot"

    monkeypatch.setattr(f"{_SUP_MOD}.get_harness", lambda agent: harness)
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(harness="copilot", prompt="fix it")

    assert result.assistant_frames is not None
    assert result.assistant_frames[-1].text == "hi from copilot"
    assert result.best_text == "hi from copilot"


def test_run_once_records_resolved_runtime_details(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(poll_results=[0], stdout='{"type": "turn.completed"}\n')

    monkeypatch.setattr(
        f"{_SUP_MOD}.get_harness", lambda agent: StructuredFakeHarness()
    )
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(
        harness="codex",
        prompt="fix it",
        model="gpt-5",
        agent_name="review",
        variant="high",
    )

    assert result.resolved_model == "gpt-5"
    assert result.resolved_agent_name == "review"
    assert result.resolved_variant == "high"
    assert result.resolved_prompt_template_file is None
    assert result.structured_output is True
    assert result.prompt_hash is not None
    assert result.prompt_preview == "fix it"
    assert result.env_keys_applied is None
    assert result.final_message_path_used is True
    assert len(result.prompt_hash) == 64


def test_run_once_uses_best_available_text_for_output_preview(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(poll_results=[None, None], stdout="")
    signals: list[int] = []

    monkeypatch.setattr(
        f"{_SUP_MOD}.get_harness", lambda agent: StructuredFakeHarness()
    )
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr(
        f"{_SUP_MOD}._start_capture_threads",
        lambda *args, **kwargs: (
            FakeCapture(
                terminal_status=RunStatus.FAILED,
                terminal_event={"type": "turn.failed", "message": "boom"},
                terminal_event_seen_at=0.0,
                stdout="",
            ),
            [],
        ),
    )
    monkeypatch.setattr(f"{_SUP_MOD}.time.monotonic", lambda: 2.1)

    def fake_killpg(pid: int, sig: int) -> None:
        signals.append(sig)
        process.returncode = -sig

    monkeypatch.setattr(f"{_SUP_MOD}.os.killpg", fake_killpg)

    result = run_once(harness="codex", prompt="fix it")

    assert result.status == RunStatus.FAILED
    assert result.output_preview == "boom"
    assert signals == [15]


def test_run_once_keeps_output_preview_available_without_token_estimation(
    monkeypatch: pytest.MonkeyPatch,
    fake_harness: None,
) -> None:
    process = FakeProcess(poll_results=[0], stdout="done\n", stderr="")

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(harness="codex", prompt="fix it")

    assert result.status == RunStatus.SUCCEEDED
    assert result.output_preview == "done"


def test_run_once_writes_transcripts(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    process = FakeProcess(
        poll_results=[0],
        stdout='{"type": "turn.completed"}\n',
        stderr="warn\n",
    )
    stdout_file = tmp_path / "stdout.log"
    stderr_file = tmp_path / "stderr.log"
    event_file = tmp_path / "events.jsonl"

    monkeypatch.setattr(
        f"{_SUP_MOD}.get_harness", lambda agent: StructuredFakeHarness()
    )
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(
        harness="codex",
        prompt="fix it",
        stdout_transcript_path=str(stdout_file),
        stderr_transcript_path=str(stderr_file),
        event_transcript_path=str(event_file),
    )

    assert stdout_file.read_text(encoding="utf-8") == '{"type": "turn.completed"}\n'
    assert stderr_file.read_text(encoding="utf-8") == "warn\n"
    event_lines = [
        json.loads(line) for line in event_file.read_text(encoding="utf-8").splitlines()
    ]
    assert event_lines[0]["kind"] == "state"
    assert event_lines[0]["state"] == "starting"
    assert any(line.get("state") == "running" for line in event_lines)
    assert any(line.get("kind") == "event" for line in event_lines)
    assert event_lines[-1]["state"] == "finished"
    assert result.final_message_path_used is True
    assert result.stdout_transcript_path == str(stdout_file)
    assert result.stderr_transcript_path == str(stderr_file)
    assert result.event_transcript_path == str(event_file)


def test_run_once_leaves_event_transcript_disabled_by_default(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None
) -> None:
    process = FakeProcess(poll_results=[0], stdout="hello\n")

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(harness="codex", prompt="fix it")

    assert result.events is None


def test_run_stream_yields_stdout_then_final_result(
    monkeypatch: pytest.MonkeyPatch,
    fake_harness: None,
) -> None:
    process = FakeProcess(poll_results=[0], stdout="hello\n", stderr="")

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    items = list(run_stream(harness="codex", prompt="fix it"))

    assert [item.kind for item in items] == [
        "state",
        "state",
        "stdout",
        "state",
        "result",
    ]
    assert [item.state for item in items if item.kind == "state"] == [
        "starting",
        "running",
        "finished",
    ]
    assert items[2].text == "hello\n"
    assert items[4].result is not None
    assert items[4].result.status == RunStatus.SUCCEEDED


def test_run_stream_yields_structured_event_items(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(
        poll_results=[0],
        stdout='{"type": "turn.completed"}\n',
        stderr="",
    )

    monkeypatch.setattr(
        f"{_SUP_MOD}.get_harness", lambda agent: StructuredFakeHarness()
    )
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    items = list(run_stream(harness="codex", prompt="fix it"))

    assert [item.kind for item in items] == [
        "state",
        "state",
        "stdout",
        "event",
        "state",
        "state",
        "result",
    ]
    assert items[3].event == {"type": "turn.completed"}
    assert [item.state for item in items if item.kind == "state"] == [
        "starting",
        "running",
        "terminal_event_seen",
        "finished",
    ]
    assert items[6].result is not None


def test_run_stream_does_not_wrap_run_once(
    monkeypatch: pytest.MonkeyPatch,
    fake_harness: None,
) -> None:
    process = FakeProcess(poll_results=[0], stdout="hello\n", stderr="")

    monkeypatch.setattr(
        f"{_SUP_MOD}.run_once",
        lambda **kwargs: (_ for _ in ()).throw(
            AssertionError("run_once should not be used")
        ),
    )
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    items = list(run_stream(harness="codex", prompt="fix it"))

    assert [item.kind for item in items] == [
        "state",
        "state",
        "stdout",
        "state",
        "result",
    ]


def test_run_stream_emits_terminal_event_state_before_clean_shutdown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(
        poll_results=[None, None],
        stdout='{"type": "turn.completed"}\n',
    )
    monotonic_values = iter([0.0, 0.0, 2.1])

    monkeypatch.setattr(
        f"{_SUP_MOD}.get_harness", lambda agent: StructuredFakeHarness()
    )
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr(
        f"{_SUP_MOD}._start_capture_threads",
        lambda *args, **kwargs: (
            FakeCapture(
                terminal_status=RunStatus.SUCCEEDED,
                terminal_event={"type": "turn.completed"},
                terminal_event_seen_at=0.0,
                stdout='{"type": "turn.completed"}\n',
                event_count=1,
            ),
            [],
        ),
    )
    monkeypatch.setattr(f"{_SUP_MOD}.time.monotonic", lambda: next(monotonic_values))
    monkeypatch.setattr(f"{_SUP_MOD}.time.sleep", lambda _: None)

    def fake_killpg(pid: int, sig: int) -> None:
        del pid
        process.returncode = -sig

    monkeypatch.setattr(f"{_SUP_MOD}.os.killpg", fake_killpg)

    items = list(run_stream(harness="codex", prompt="fix it"))

    assert [item.state for item in items if item.kind == "state"] == [
        "starting",
        "running",
        "terminal_event_seen",
        "stopping",
        "finished",
    ]
    assert items[-1].result is not None
    assert items[-1].result.completion_method == "terminal_event_then_sigterm"


def test_run_once_marks_terminal_event_then_process_exit_distinctly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(
        poll_results=[None, 0],
        stdout='{"type": "turn.completed"}\n',
    )
    monotonic_values = iter([0.0, 0.5])

    monkeypatch.setattr(
        f"{_SUP_MOD}.get_harness", lambda agent: StructuredFakeHarness()
    )
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr(
        f"{_SUP_MOD}._start_capture_threads",
        lambda *args, **kwargs: (
            FakeCapture(
                terminal_status=RunStatus.SUCCEEDED,
                terminal_event={"type": "turn.completed"},
                terminal_event_seen_at=0.0,
                stdout='{"type": "turn.completed"}\n',
                event_count=1,
            ),
            [],
        ),
    )
    monkeypatch.setattr(f"{_SUP_MOD}.time.monotonic", lambda: next(monotonic_values))
    monkeypatch.setattr(f"{_SUP_MOD}.time.sleep", lambda _: None)

    result = run_once(harness="codex", prompt="fix it")

    assert result.status == RunStatus.SUCCEEDED
    assert result.completion_method == "terminal_event_then_exit"


def test_run_once_forces_structured_output_in_live_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(poll_results=[0])

    monkeypatch.setattr(
        f"{_SUP_MOD}.get_harness", lambda agent: StructuredFakeHarness()
    )
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(harness="codex", prompt="fix it", live_output=True)

    assert "--json" in result.command


def test_run_once_uses_configured_harness_and_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(poll_results=[0])

    monkeypatch.setattr(
        f"{_SUP_MOD}.resolve_runtime_context",
        lambda **kwargs: _resolved_runtime_context(
            harness="codex",
            model="gpt-4",
            agent_name="build",
            variant="high",
        ),
    )
    monkeypatch.setattr(
        f"{_SUP_MOD}.get_harness", lambda agent: StructuredFakeHarness()
    )
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(prompt="fix it")

    assert result.harness == "codex"
    assert result.command[:7] == [
        "fake-agent",
        "--model",
        "gpt-4",
        "--agent",
        "build",
        "--variant",
        "high",
    ]


def test_run_once_uses_configured_cwd_and_timeout(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    process = FakeProcess(poll_results=[None, None, None])
    captured_popen_kwargs: dict[str, Any] = {}
    captured_finalize_kwargs: dict[str, Any] = {}
    captured_stop_kwargs: dict[str, Any] = {}
    sleep_calls: list[float] = []

    monkeypatch.setattr(
        f"{_SUP_MOD}.resolve_runtime_context",
        lambda **kwargs: _resolved_runtime_context(
            harness="codex",
            cwd=str(tmp_path),
            timeout=15.0,
            poll_interval_seconds=0.25,
            terminate_grace_seconds=3.0,
            kill_grace_seconds=4.0,
            thread_join_timeout_seconds=6.0,
        ),
    )
    monkeypatch.setattr(f"{_SUP_MOD}.get_harness", lambda agent: FakeHarness())

    def fake_popen(*args, **kwargs):
        captured_popen_kwargs.update(kwargs)
        return process

    def fake_finalize_capture(*args, **kwargs):
        captured_finalize_kwargs.update(kwargs)
        return "stdout", "stderr"

    monotonic_values = iter([0.0, 0.0, 15.0])

    def fake_stop_process_group(
        process_obj: FakeProcess,
        *,
        terminate_grace_seconds: float,
        kill_grace_seconds: float,
    ) -> str:
        captured_stop_kwargs["terminate_grace_seconds"] = terminate_grace_seconds
        captured_stop_kwargs["kill_grace_seconds"] = kill_grace_seconds
        process_obj.returncode = -15
        return "sigterm"

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", fake_popen)
    monkeypatch.setattr(
        f"{_SUP_MOD}._finalize_capture",
        fake_finalize_capture,
    )
    monkeypatch.setattr(
        f"{_SUP_MOD}._stop_process_group",
        fake_stop_process_group,
    )
    monkeypatch.setattr(
        f"{_SUP_MOD}.time.monotonic",
        lambda: next(monotonic_values),
    )
    monkeypatch.setattr(
        f"{_SUP_MOD}.time.sleep",
        lambda seconds: sleep_calls.append(seconds),
    )

    result = run_once(prompt="fix it")

    assert result.harness == "codex"
    assert captured_popen_kwargs["cwd"] == str(tmp_path.resolve())
    assert result.status == RunStatus.TIMED_OUT
    assert result.completion_method == "timeout_then_sigterm"
    assert sleep_calls == [0.25]
    assert captured_stop_kwargs["terminate_grace_seconds"] == 3.0
    assert captured_stop_kwargs["kill_grace_seconds"] == 4.0
    assert captured_finalize_kwargs["thread_join_timeout_seconds"] == 6.0


def test_run_once_uses_configured_done_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    process = FakeProcess(poll_results=[0])
    done_file = tmp_path / "done.json"

    monkeypatch.setattr(
        f"{_SUP_MOD}.resolve_runtime_context",
        lambda **kwargs: _resolved_runtime_context(
            harness="codex",
            cwd=str(tmp_path),
            done_file=str(done_file),
        ),
    )
    monkeypatch.setattr(f"{_SUP_MOD}.get_harness", lambda agent: FakeHarness())
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    result = run_once(prompt="fix it")

    assert result.done_file == str(done_file.resolve())
    assert str(done_file.resolve()) in result.prompt


def test_run_once_returns_interrupted_result_on_keyboard_interrupt(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None
) -> None:
    process = FakeProcess(poll_results=[None, None])
    stop_calls: list[tuple[float, float]] = []

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    def raise_keyboard_interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    def fake_stop_process_group(
        process_obj: FakeProcess,
        *,
        terminate_grace_seconds: float,
        kill_grace_seconds: float,
    ) -> str:
        stop_calls.append((terminate_grace_seconds, kill_grace_seconds))
        process_obj.returncode = -15
        return "sigterm"

    monkeypatch.setattr(
        f"{_SUP_MOD}._monitor_run_until_completion",
        raise_keyboard_interrupt,
    )
    monkeypatch.setattr(
        f"{_SUP_MOD}._stop_process_group",
        fake_stop_process_group,
    )

    result = run_once(harness="codex", prompt="fix it")

    assert result.status == RunStatus.INTERRUPTED
    assert result.completion_method == "keyboard_interrupt_then_sigterm"
    assert stop_calls == [(2.0, 2.0)]


def test_registry_entry_written_and_removed_on_clean_shutdown(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None, tmp_path: Path
) -> None:
    process = FakeProcess(poll_results=[0])

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    def fake_monitor(*args, **kwargs):
        registry_files = list((tmp_path / "harnessbridge" / "runs").glob("*.json"))
        assert len(registry_files) == 1
        payload = json.loads(registry_files[0].read_text(encoding="utf-8"))
        assert payload["pid"] == process.pid
        assert payload["pgid"] == process.pid
        assert payload["harness"] == "codex"
        if False:  # pragma: no cover - keeps generator semantics for yield from
            yield None
        return (RunStatus.SUCCEEDED, "process_exit")

    monkeypatch.setattr(
        f"{_SUP_MOD}._monitor_run_until_completion",
        fake_monitor,
    )

    result = run_once(harness="codex", prompt="fix it")

    assert result.status == RunStatus.SUCCEEDED
    assert list((tmp_path / "harnessbridge" / "runs").glob("*.json")) == []


def test_runtime_runs_dir_defaults_to_tempdir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    monkeypatch.setattr(runtime_registry.tempfile, "gettempdir", lambda: str(tmp_path))

    assert runtime_registry.runtime_runs_dir(create=False) == (
        tmp_path / "harnessbridge" / "runs"
    )


def test_register_active_run_skips_registry_when_runs_dir_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_permission_error(*, create: bool) -> Path:
        assert create is True
        raise PermissionError("denied")

    monkeypatch.setattr(runtime_registry, "runtime_runs_dir", raise_permission_error)

    registered = runtime_registry.register_active_run(
        pid=123,
        pgid=123,
        harness="codex",
        command=["codex", "exec"],
        cwd=None,
        prompt_hash=None,
        started_at=datetime(2026, 4, 17, tzinfo=timezone.utc),
    )

    assert registered is None


def test_registry_entry_removed_on_handled_interrupt(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None, tmp_path: Path
) -> None:
    process = FakeProcess(poll_results=[None, None])

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr(
        f"{_SUP_MOD}._monitor_run_until_completion",
        lambda *args, **kwargs: (_ for _ in ()).throw(KeyboardInterrupt),
    )
    monkeypatch.setattr(
        f"{_SUP_MOD}._stop_process_group",
        lambda process_obj, **kwargs: "sigterm",
    )

    result = run_once(harness="codex", prompt="fix it")

    assert result.status == RunStatus.INTERRUPTED
    assert list((tmp_path / "harnessbridge" / "runs").glob("*.json")) == []


def test_run_once_cleans_up_when_finalize_capture_is_interrupted(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None
) -> None:
    process = FakeProcess(poll_results=[None, None])
    stop_methods: list[str] = []

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    def fake_monitor(*args, **kwargs):
        if False:  # pragma: no cover - keeps generator semantics for yield from
            yield None
        return (RunStatus.SUCCEEDED, "process_exit")

    monkeypatch.setattr(
        f"{_SUP_MOD}._monitor_run_until_completion",
        fake_monitor,
    )

    def fake_finalize_capture(*args, **kwargs):
        raise KeyboardInterrupt

    def fake_stop_process_group(
        process_obj: FakeProcess,
        *,
        terminate_grace_seconds: float,
        kill_grace_seconds: float,
    ) -> str:
        del terminate_grace_seconds, kill_grace_seconds
        process_obj.returncode = -9
        stop_methods.append("sigkill")
        return "sigkill"

    monkeypatch.setattr(
        f"{_SUP_MOD}._finalize_capture",
        fake_finalize_capture,
    )
    monkeypatch.setattr(
        f"{_SUP_MOD}._stop_process_group",
        fake_stop_process_group,
    )

    result = run_once(harness="codex", prompt="fix it")

    assert result.status == RunStatus.INTERRUPTED
    assert result.completion_method == "keyboard_interrupt_then_sigkill"
    assert stop_methods == ["sigkill"]


def test_run_stream_close_stops_process_group(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None
) -> None:
    process = FakeProcess(poll_results=[None, None])
    stop_methods: list[str] = []

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    def fake_monitor(*args, **kwargs):
        yield RunStreamItem(
            timestamp=datetime(2026, 4, 17, tzinfo=timezone.utc),
            kind="state",
            state="running",
        )
        raise AssertionError("close should interrupt before completion")

    def fake_start_capture_threads(*args, **kwargs):
        return FakeCapture(stdout="partial"), []

    def fake_stop_process_group(
        process_obj: FakeProcess,
        *,
        terminate_grace_seconds: float,
        kill_grace_seconds: float,
    ) -> str:
        del terminate_grace_seconds, kill_grace_seconds
        process_obj.returncode = -15
        stop_methods.append("sigterm")
        return "sigterm"

    monkeypatch.setattr(
        f"{_SUP_MOD}._monitor_run_until_completion",
        fake_monitor,
    )
    monkeypatch.setattr(
        f"{_SUP_MOD}._start_capture_threads",
        fake_start_capture_threads,
    )
    monkeypatch.setattr(
        f"{_SUP_MOD}._stop_process_group",
        fake_stop_process_group,
    )

    stream = run_stream(harness="codex", prompt="fix it")
    next(stream)
    stream.close()

    assert stop_methods == ["sigterm"]


def test_run_once_cleans_up_before_reraising_unexpected_monitor_error(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None
) -> None:
    process = FakeProcess(poll_results=[None, None])
    stop_methods: list[str] = []

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    def raise_runtime_error(*args, **kwargs):
        raise RuntimeError("monitor failed")

    def fake_stop_process_group(
        process_obj: FakeProcess,
        *,
        terminate_grace_seconds: float,
        kill_grace_seconds: float,
    ) -> str:
        del terminate_grace_seconds, kill_grace_seconds
        process_obj.returncode = -15
        stop_methods.append("sigterm")
        return "sigterm"

    monkeypatch.setattr(
        f"{_SUP_MOD}._monitor_run_until_completion",
        raise_runtime_error,
    )
    monkeypatch.setattr(
        f"{_SUP_MOD}._stop_process_group",
        fake_stop_process_group,
    )

    with pytest.raises(RuntimeError, match="monitor failed"):
        run_once(harness="codex", prompt="fix it")

    assert stop_methods == ["sigterm"]


def test_registry_entry_remains_when_cleanup_fails(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None, tmp_path: Path
) -> None:
    process = FakeProcess(poll_results=[None, None])

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)

    def raise_runtime_error(*args, **kwargs):
        raise RuntimeError("monitor failed")

    def fail_stop_process_group(*args, **kwargs):
        raise RuntimeError("cleanup failed")

    monkeypatch.setattr(
        f"{_SUP_MOD}._monitor_run_until_completion",
        raise_runtime_error,
    )
    monkeypatch.setattr(
        f"{_SUP_MOD}._stop_process_group",
        fail_stop_process_group,
    )

    with pytest.raises(RuntimeError, match="monitor failed"):
        run_once(harness="codex", prompt="fix it")

    registry_files = list((tmp_path / "harnessbridge" / "runs").glob("*.json"))
    assert len(registry_files) == 1


def test_run_once_returns_interrupted_result_for_sigterm_handler(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None
) -> None:
    process = FakeProcess(poll_results=[None, None])
    installed_handlers: dict[int, object] = {}
    previous_handler = object()
    stop_methods: list[str] = []

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr(
        f"{_SUP_MOD}.signal.getsignal",
        lambda sig: previous_handler,
    )

    def fake_signal(sig: int, handler: object) -> object:
        installed_handlers[sig] = handler
        return handler

    def fake_monitor(*args, **kwargs):
        handler = installed_handlers[signal.SIGTERM]
        assert callable(handler)
        handler(signal.SIGTERM, None)
        if False:  # pragma: no cover - keeps generator semantics for yield from
            yield None
        return (RunStatus.SUCCEEDED, "process_exit")

    def fake_stop_process_group(
        process_obj: FakeProcess,
        *,
        terminate_grace_seconds: float,
        kill_grace_seconds: float,
    ) -> str:
        del terminate_grace_seconds, kill_grace_seconds
        process_obj.returncode = -15
        stop_methods.append("sigterm")
        return "sigterm"

    monkeypatch.setattr(f"{_SUP_MOD}.signal.signal", fake_signal)
    monkeypatch.setattr(
        f"{_SUP_MOD}._monitor_run_until_completion",
        fake_monitor,
    )
    monkeypatch.setattr(
        f"{_SUP_MOD}._stop_process_group",
        fake_stop_process_group,
    )

    result = run_once(harness="codex", prompt="fix it")

    assert result.status == RunStatus.INTERRUPTED
    assert result.completion_method == "sigterm_then_sigterm"
    assert stop_methods == ["sigterm"]


def test_run_once_passes_parent_death_preexec_fn(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None
) -> None:
    process = FakeProcess(poll_results=[0])
    captured_popen_kwargs: dict[str, object] = {}

    def fake_popen(*args, **kwargs):
        captured_popen_kwargs.update(kwargs)
        return process

    def preexec_marker() -> None:
        return None

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", fake_popen)
    monkeypatch.setattr(
        f"{_SUP_MOD}._parent_death_preexec_fn",
        lambda: preexec_marker,
    )

    result = run_once(harness="codex", prompt="fix it")

    assert result.status == RunStatus.SUCCEEDED
    assert captured_popen_kwargs["preexec_fn"] is preexec_marker


def test_signal_handlers_are_restored_after_run(
    monkeypatch: pytest.MonkeyPatch, fake_harness: None
) -> None:
    process = FakeProcess(poll_results=[0])
    installed_handlers: dict[int, object] = {}
    restored_handlers: dict[int, object] = {}
    previous_handler = object()

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr(
        f"{_SUP_MOD}.signal.getsignal",
        lambda sig: previous_handler,
    )

    def fake_signal(sig: int, handler: object) -> object:
        if handler is previous_handler:
            restored_handlers[sig] = handler
        else:
            installed_handlers[sig] = handler
        return handler

    monkeypatch.setattr(f"{_SUP_MOD}.signal.signal", fake_signal)

    result = run_once(harness="codex", prompt="fix it")

    assert result.status == RunStatus.SUCCEEDED
    assert signal.SIGINT in installed_handlers
    assert signal.SIGTERM in installed_handlers
    assert signal.SIGINT in restored_handlers
    assert signal.SIGTERM in restored_handlers
    sighup = getattr(signal, "SIGHUP", None)
    if sighup is not None:
        assert sighup in installed_handlers
        assert sighup in restored_handlers


def test_run_once_discovers_copilot_session_and_writes_metadata(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    class AvailableCopilotHarness(CopilotHarness):
        def is_available(self) -> bool:
            return True

    process = FakeProcess(poll_results=[0])
    harness_root = tmp_path / "harnesses" / "copilot"
    session_dir = harness_root / "session-state" / "session-123"
    session_dir.mkdir(parents=True)

    monkeypatch.setattr(
        f"{_SUP_MOD}.resolve_runtime_context",
        lambda **kwargs: _resolved_runtime_context(
            harness="copilot",
            model="gpt-5",
            primary_config_root=tmp_path,
            extensions=ResolvedProvider(name="copilot", config=CopilotRuntimeConfig()),
        ),
    )
    monkeypatch.setattr(
        f"{_SUP_MOD}.get_harness", lambda agent: AvailableCopilotHarness()
    )
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr(
        f"{_SUP_MOD}._newest_copilot_session_dir",
        lambda **kwargs: session_dir,
    )
    deleted: list[tuple[str, str]] = []

    def fake_delete_session(*, copilot_home: str, session_id: str) -> None:
        deleted.append((copilot_home, session_id))

    monkeypatch.setattr(
        f"{_SUP_MOD}._delete_copilot_session",
        fake_delete_session,
    )

    result = run_once(harness="copilot", prompt="fix it")

    metadata_path = session_dir / ".harnessbridge-session.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))

    assert result.status == RunStatus.SUCCEEDED
    assert result.session_id == "session-123"
    assert result.session_title is not None
    assert result.session_cleanup is not None
    assert result.session_cleanup.deleted is True
    assert metadata["session_id"] == "session-123"
    assert metadata["title"] == result.session_title
    assert metadata["created_by_harnessbridge"] is True
    assert metadata["model"] == "gpt-5"
    assert deleted == [(str(harness_root), "session-123")]


def test_run_once_ignores_copilot_metadata_write_failures(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    class AvailableCopilotHarness(CopilotHarness):
        def is_available(self) -> bool:
            return True

    process = FakeProcess(poll_results=[0])
    harness_root = tmp_path / "harnesses" / "copilot"
    session_dir = harness_root / "session-state" / "session-123"
    session_dir.mkdir(parents=True)

    monkeypatch.setattr(
        f"{_SUP_MOD}.resolve_runtime_context",
        lambda **kwargs: _resolved_runtime_context(
            harness="copilot",
            primary_config_root=tmp_path,
            extensions=ResolvedProvider(name="copilot", config=CopilotRuntimeConfig()),
        ),
    )
    monkeypatch.setattr(
        f"{_SUP_MOD}.get_harness", lambda agent: AvailableCopilotHarness()
    )
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr(
        f"{_SUP_MOD}._newest_copilot_session_dir",
        lambda **kwargs: session_dir,
    )

    def fail_write(*args, **kwargs) -> None:
        raise OSError("boom")

    monkeypatch.setattr(
        f"{_SUP_MOD}._write_copilot_session_metadata",
        fail_write,
    )

    result = run_once(harness="copilot", prompt="fix it")

    assert result.status == RunStatus.SUCCEEDED
    assert result.session_id == "session-123"


def test_cleanup_native_session_for_harnessbridge_mode_deletes_opencode_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deleted: list[str] = []
    monkeypatch.setattr(
        "harnessbridge_opencode.lifecycle.delete_session",
        lambda session_id: deleted.append(session_id),
    )
    prepared = type(
        "Prepared",
        (),
        {
            "synthesized_harness_env": {},
            "resolved_primary_config_root": None,
        },
    )()

    cleanup = cleanup_native_session_for_harnessbridge_mode(
        selected_harness="opencode",
        session_mode="harnessbridge",
        prepared=prepared,
        resolved_session_id="ses_123",
        default_copilot_home=lambda root: root,

        delete_copilot_session=lambda **kwargs: None,
        logger=logging.getLogger(__name__),
    )

    assert deleted == ["ses_123"]
    assert cleanup == SessionCleanup(
        requested=True,
        mode="harnessbridge",
        performed=True,
        deleted=True,
    )


def test_cleanup_native_session_hbridge_warns_on_opencode_delete_fail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prepared = type(
        "Prepared",
        (),
        {
            "synthesized_harness_env": {},
            "resolved_primary_config_root": None,
        },
    )()

    def fail_delete(session_id: str) -> None:
        raise LaunchError(session_id)

    monkeypatch.setattr("harnessbridge_opencode.lifecycle.delete_session", fail_delete)
    cleanup = cleanup_native_session_for_harnessbridge_mode(
        selected_harness="opencode",
        session_mode="harnessbridge",
        prepared=prepared,
        resolved_session_id="ses_123",
        default_copilot_home=lambda root: root,

        delete_copilot_session=lambda **kwargs: None,
        logger=logging.getLogger(__name__),
    )

    assert cleanup.requested is True
    assert cleanup.performed is True
    assert cleanup.deleted is False
    assert cleanup.warning is not None
    assert "ses_123" in cleanup.warning


def test_cleanup_native_session_for_harnessbridge_mode_derives_copilot_home(
    tmp_path: Path,
) -> None:
    deleted: list[tuple[str, str]] = []
    prepared = type(
        "Prepared",
        (),
        {
            "synthesized_harness_env": {},
            "resolved_primary_config_root": str(tmp_path),
        },
    )()

    cleanup = cleanup_native_session_for_harnessbridge_mode(
        selected_harness="copilot",
        session_mode="harnessbridge",
        prepared=prepared,
        resolved_session_id="session-123",
        default_copilot_home=lambda root: root / "harnesses" / "copilot",

        delete_copilot_session=lambda **kwargs: deleted.append(
            (kwargs["copilot_home"], kwargs["session_id"])
        ),
        logger=logging.getLogger(__name__),
    )

    assert deleted == [(str(tmp_path / "harnesses" / "copilot"), "session-123")]
    assert cleanup.deleted is True


def test_cleanup_native_session_for_harnessbridge_mode_skips_native_runs() -> None:
    deleted: list[str] = []
    prepared = type(
        "Prepared",
        (),
        {
            "synthesized_harness_env": {},
            "resolved_primary_config_root": None,
        },
    )()

    cleanup = cleanup_native_session_for_harnessbridge_mode(
        selected_harness="opencode",
        session_mode="native",
        prepared=prepared,
        resolved_session_id="ses_123",
        default_copilot_home=lambda root: root,

        delete_copilot_session=lambda **kwargs: None,
        logger=logging.getLogger(__name__),
    )

    assert deleted == []
    assert cleanup == SessionCleanup(
        requested=False,
        mode="native",
        performed=False,
        deleted=False,
    )


def test_run_once_runs_copilot_cleanup_after_metadata_persistence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class AvailableCopilotHarness(CopilotHarness):
        def is_available(self) -> bool:
            return True

    process = FakeProcess(poll_results=[0])
    call_order: list[str] = []

    monkeypatch.setattr(
        f"{_SUP_MOD}.resolve_runtime_context",
        lambda **kwargs: _resolved_runtime_context(
            harness="copilot",
            extensions=ResolvedProvider(name="copilot", config=CopilotRuntimeConfig()),
        ),
    )
    monkeypatch.setattr(
        f"{_SUP_MOD}.get_harness", lambda agent: AvailableCopilotHarness()
    )
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr(
        f"{_SUP_MOD}._persist_copilot_session_metadata",
        lambda **kwargs: (
            call_order.append("persist") or ("session-123", "copilot title")
        ),
    )
    monkeypatch.setattr(
        f"{_SUP_MOD}._cleanup_native_session_for_harnessbridge_mode",
        lambda **kwargs: (
            call_order.append("cleanup")
            or SessionCleanup(
                requested=True,
                mode="harnessbridge",
                performed=True,
                deleted=True,
            )
        ),
    )

    result = run_once(harness="copilot", prompt="fix it")

    assert call_order == ["persist", "cleanup"]
    assert result.session_cleanup is not None
    assert result.session_cleanup.deleted is True


def test_run_once_appends_session_cleanup_warning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = FakeProcess(poll_results=[0])

    monkeypatch.setattr(
        f"{_SUP_MOD}.resolve_runtime_context",
        lambda **kwargs: _resolved_runtime_context(harness="codex"),
    )
    monkeypatch.setattr(f"{_SUP_MOD}.get_harness", lambda agent: FakeHarness())
    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", lambda *args, **kwargs: process)
    monkeypatch.setattr(
        f"{_SUP_MOD}._cleanup_native_session_for_harnessbridge_mode",
        lambda **kwargs: SessionCleanup(
            requested=True,
            mode="harnessbridge",
            performed=True,
            deleted=False,
            warning="cleanup failed",
        ),
    )

    result = run_once(harness="codex", prompt="fix it")

    assert result.session_cleanup is not None
    assert result.session_cleanup.warning == "cleanup failed"
    assert result.runtime_warnings is not None
    assert "cleanup failed" in result.runtime_warnings
