from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from harnessbridge.models import (
    CaptureStrategy,
    PreviewResult,
    RunResult,
    RunStreamItem,
    SessionMode,
)
from harnessbridge.runtime._internal_supervisor import (
    PreparedRun,
    build_preview,
    prepare_run,
    run_once,
    run_stream,
)


@dataclass(slots=True)
class Runner:
    harness: str | None = None
    model: str | None = None
    agent_name: str | None = None
    variant: str | None = None
    session_mode: SessionMode | None = None
    disable_extensions: bool | None = None
    config_file: str | None = None
    cwd: str | None = None
    read_roots: tuple[str, ...] | None = None
    write_roots: tuple[str, ...] | None = None
    timeout: float | None = None
    done_file: str | None = None
    prompt_template_file: str | None = None
    thread_file: str | None = None
    thread_max_chars: int | None = None
    poll_interval_seconds: float | None = None
    terminate_grace_seconds: float | None = None
    kill_grace_seconds: float | None = None
    thread_join_timeout_seconds: float | None = None
    env: dict[str, str] | None = None
    title: str | None = None
    provider_options: dict[str, Any] | None = None
    capture_output: bool = True
    capture_strategy: CaptureStrategy | None = None
    max_stdout_bytes: int | None = None
    max_stderr_bytes: int | None = None
    max_combined_output_bytes: int | None = None
    collect_events: bool | None = None
    stdout_transcript_path: str | None = None
    stderr_transcript_path: str | None = None
    event_transcript_path: str | None = None
    live_output: bool = False

    def run(
        self,
        prompt: str,
        *,
        thread_file: str | None = None,
        thread_max_chars: int | None = None,
        **overrides: Any,
    ) -> RunResult:
        return run_once(
            prompt=prompt,
            **self._kwargs(
                thread_file=thread_file,
                thread_max_chars=thread_max_chars,
                **overrides,
            ),
        )

    def stream(
        self,
        prompt: str,
        *,
        thread_file: str | None = None,
        thread_max_chars: int | None = None,
        **overrides: Any,
    ) -> Iterator[RunStreamItem]:
        return run_stream(
            prompt=prompt,
            **self._kwargs(
                thread_file=thread_file,
                thread_max_chars=thread_max_chars,
                **overrides,
            ),
        )

    def prepare(
        self,
        prompt: str,
        *,
        thread_file: str | None = None,
        thread_max_chars: int | None = None,
        **overrides: Any,
    ) -> PreparedRun:
        return prepare_run(
            prompt=prompt,
            **self._kwargs(
                thread_file=thread_file,
                thread_max_chars=thread_max_chars,
                **overrides,
            ),
        )

    def preview(
        self,
        prompt: str,
        *,
        thread_file: str | None = None,
        thread_max_chars: int | None = None,
        **overrides: Any,
    ) -> PreviewResult:
        return build_preview(
            prompt=prompt,
            **self._kwargs(
                thread_file=thread_file,
                thread_max_chars=thread_max_chars,
                **overrides,
            ),
        )

    def _kwargs(self, **overrides: Any) -> dict[str, Any]:
        values: dict[str, Any] = {
            "harness": self.harness,
            "model": self.model,
            "agent_name": self.agent_name,
            "variant": self.variant,
            "session_mode": self.session_mode,
            "disable_extensions": self.disable_extensions,
            "config_file": self.config_file,
            "cwd": self.cwd,
            "read_roots": self.read_roots,
            "write_roots": self.write_roots,
            "timeout": self.timeout,
            "done_file": self.done_file,
            "prompt_template_file": self.prompt_template_file,
            "thread_file": self.thread_file,
            "thread_max_chars": self.thread_max_chars,
            "poll_interval_seconds": self.poll_interval_seconds,
            "terminate_grace_seconds": self.terminate_grace_seconds,
            "kill_grace_seconds": self.kill_grace_seconds,
            "thread_join_timeout_seconds": self.thread_join_timeout_seconds,
            "env": self.env,
            "title": self.title,
            "capture_output": self.capture_output,
            "capture_strategy": self.capture_strategy,
            "max_stdout_bytes": self.max_stdout_bytes,
            "max_stderr_bytes": self.max_stderr_bytes,
            "max_combined_output_bytes": self.max_combined_output_bytes,
            "collect_events": self.collect_events,
            "stdout_transcript_path": self.stdout_transcript_path,
            "stderr_transcript_path": self.stderr_transcript_path,
            "event_transcript_path": self.event_transcript_path,
            "live_output": self.live_output,
        }
        values["provider_options"] = self.provider_options
        values.update(overrides)
        return values
