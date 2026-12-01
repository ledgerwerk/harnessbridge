from __future__ import annotations

import io
import subprocess
from collections.abc import Sequence
from pathlib import Path
from types import SimpleNamespace

import pytest

from harnessbridge.adapters.base import BaseHarness
from harnessbridge.client import HarnessClient, NativeLaunchRequest
from harnessbridge.models import RunStatus
from harnessbridge.runtime._internal_supervisor import run_once, run_stream

_SUPERVISOR_MODULE = "harnessbridge.runtime._internal_supervisor"


class FakeHarness(BaseHarness):
    name = "fake"
    executable = "fake-agent"

    def is_available(self) -> bool:
        return True

    def build_command(self, prompt: str, **kwargs: object) -> list[str]:
        del kwargs
        return [self.executable, prompt]

    def supports_interactive(self) -> bool:
        return True

    def build_interactive_command(
        self, messages: Sequence[str] = (), **kwargs: object
    ) -> list[str]:
        del kwargs
        return [self.executable, "--interactive", *messages]


class FakeProcess:
    def __init__(
        self,
        *,
        poll_results: list[int | None],
        stdout: str = "",
        stderr: str = "",
        wait_timeouts: int = 0,
    ) -> None:
        self.pid = 4321
        self._poll_results = list(poll_results)
        self._poll_index = 0
        self.stdout = io.StringIO(stdout)
        self.stderr = io.StringIO(stderr)
        self.stdin = None
        self.wait_timeouts = wait_timeouts
        self.returncode: int | None = None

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
        if self.wait_timeouts:
            self.wait_timeouts -= 1
            raise subprocess.TimeoutExpired(cmd=["fake-agent"], timeout=timeout or 0.0)
        if self.returncode is None:
            self.returncode = 0
        return self.returncode


@pytest.fixture
def fake_runtime(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(f"{_SUPERVISOR_MODULE}.get_harness", lambda name: FakeHarness())
    monkeypatch.setattr(
        "harnessbridge.config.resolver.get_plugin",
        lambda name: SimpleNamespace(config=None),
    )
    monkeypatch.setattr(
        f"{_SUPERVISOR_MODULE}.get_plugin",
        lambda name: SimpleNamespace(sessions_factory=None),
    )
    monkeypatch.setattr(
        "harnessbridge.runtime.supervisor_sessions.get_plugin",
        lambda name: SimpleNamespace(lifecycle=None),
    )


def test_core_supervisor_runs_fake_harness_and_captures_output(
    fake_runtime: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    process = FakeProcess(poll_results=[0], stdout="answer\n", stderr="warning\n")
    monkeypatch.setattr(
        f"{_SUPERVISOR_MODULE}.subprocess.Popen", lambda *args, **kwargs: process
    )

    result = run_once(harness="fake", prompt="inspect")

    assert result.status is RunStatus.SUCCEEDED
    assert result.command == ["fake-agent", "inspect"]
    assert result.stdout == "answer\n"
    assert result.stderr == "warning\n"


def test_core_supervisor_streams_output_before_final_result(
    fake_runtime: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    process = FakeProcess(poll_results=[0], stdout="streamed\n")
    monkeypatch.setattr(
        f"{_SUPERVISOR_MODULE}.subprocess.Popen", lambda *args, **kwargs: process
    )

    items = list(run_stream(harness="fake", prompt="stream"))

    assert items[-1].kind == "result"
    assert items[-1].result is not None
    assert items[-1].result.status is RunStatus.SUCCEEDED
    assert any(item.kind == "stdout" and item.text == "streamed\n" for item in items)


def test_core_supervisor_timeout_escalates_process_group_termination(
    fake_runtime: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    process = FakeProcess(poll_results=[None, None, None], wait_timeouts=1)
    monotonic_values = iter([0.0, 0.0, 0.05, 0.2])
    signals: list[int] = []
    monkeypatch.setattr(
        f"{_SUPERVISOR_MODULE}.subprocess.Popen", lambda *args, **kwargs: process
    )
    monkeypatch.setattr(
        f"{_SUPERVISOR_MODULE}.time.monotonic", lambda: next(monotonic_values)
    )
    monkeypatch.setattr(f"{_SUPERVISOR_MODULE}.time.sleep", lambda _: None)

    def kill_process_group(pid: int, sig: int) -> None:
        del pid
        signals.append(sig)
        process.returncode = -sig

    monkeypatch.setattr(f"{_SUPERVISOR_MODULE}.os.killpg", kill_process_group)

    result = run_once(harness="fake", prompt="timeout", timeout=0.1)

    assert result.status is RunStatus.TIMED_OUT
    assert result.completion_method == "timeout_then_sigkill"
    assert signals == [15, 9]


def test_core_supervisor_truncates_capture_and_writes_transcripts(
    fake_runtime: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    stdout = "line-1\nline-2\nline-3\n"
    process = FakeProcess(poll_results=[0], stdout=stdout, stderr="warning\n")
    stdout_path = tmp_path / "stdout.log"
    stderr_path = tmp_path / "stderr.log"
    monkeypatch.setattr(
        f"{_SUPERVISOR_MODULE}.subprocess.Popen", lambda *args, **kwargs: process
    )

    result = run_once(
        harness="fake",
        prompt="capture",
        capture_strategy="tail",
        max_stdout_bytes=7,
        stdout_transcript_path=str(stdout_path),
        stderr_transcript_path=str(stderr_path),
    )

    assert result.stdout_truncated is True
    assert result.stdout == "[harnessbridge output truncated]\nline-3\n"
    assert stdout_path.read_text(encoding="utf-8") == stdout
    assert stderr_path.read_text(encoding="utf-8") == "warning\n"


def test_native_launch_request_prepares_provider_neutral_interactive_command(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        "harnessbridge.config.resolver.get_plugin",
        lambda name: SimpleNamespace(config=None),
    )
    monkeypatch.setattr(
        "harnessbridge.runtime.native_launch.get_harness", lambda name: FakeHarness()
    )
    client = HarnessClient(harness="fake", cwd=tmp_path, session_mode="native")
    request = NativeLaunchRequest(
        messages=("inspect",),
        title="core smoke",
        extra_args=("--safe",),
    )

    prepared = client.prepare_interactive(request)

    assert prepared.argv == ["fake-agent", "--interactive", "inspect", "--safe"]
    assert prepared.harness == "fake"
