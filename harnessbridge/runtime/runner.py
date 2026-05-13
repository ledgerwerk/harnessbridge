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
    codex_ephemeral: bool | None = None
    codex_sandbox: str | None = None
    codex_profile: str | None = None
    codex_add_dirs: tuple[str, ...] | None = None
    codex_config_overrides: dict[str, str] | None = None
    codex_dangerously_bypass_approvals_and_sandbox: bool | None = None
    copilot_permission_preset: str | None = None
    copilot_add_dirs: tuple[str, ...] | None = None
    copilot_allow_all_paths: bool | None = None
    copilot_allow_tools: tuple[str, ...] | None = None
    copilot_deny_tools: tuple[str, ...] | None = None
    copilot_allow_urls: tuple[str, ...] | None = None
    copilot_deny_urls: tuple[str, ...] | None = None
    copilot_allow_all_urls: bool | None = None
    copilot_continue: bool | None = None
    copilot_resume: str | None = None
    opencode_auto_title: bool | None = None
    opencode_title_prefix: str | None = None
    opencode_disable_prune: bool | None = None
    opencode_disable_autocompact: bool | None = None
    opencode_disable_claude_code_skills: bool | None = None
    opencode_disable_default_plugins: bool | None = None
    opencode_permission_json: str | None = None
    pi_provider: str | None = None
    pi_thinking: str | None = None
    pi_tools: tuple[str, ...] | None = None
    pi_no_tools: bool | None = None
    pi_no_session: bool | None = None
    pi_session_dir: str | None = None
    pi_continue: bool | None = None
    pi_resume: str | None = None
    pi_offline: bool | None = None
    capture_output: bool = True
    capture_strategy: CaptureStrategy | None = None
    max_stdout_bytes: int | None = None
    max_stderr_bytes: int | None = None
    max_combined_output_bytes: int | None = None
    collect_events: bool | None = None
    collect_usage: bool | None = None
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
            "codex_ephemeral": self.codex_ephemeral,
            "codex_sandbox": self.codex_sandbox,
            "codex_profile": self.codex_profile,
            "codex_add_dirs": self.codex_add_dirs,
            "codex_config_overrides": self.codex_config_overrides,
            "codex_dangerously_bypass_approvals_and_sandbox": (
                self.codex_dangerously_bypass_approvals_and_sandbox
            ),
            "copilot_permission_preset": self.copilot_permission_preset,
            "copilot_add_dirs": self.copilot_add_dirs,
            "copilot_allow_all_paths": self.copilot_allow_all_paths,
            "copilot_allow_tools": self.copilot_allow_tools,
            "copilot_deny_tools": self.copilot_deny_tools,
            "copilot_allow_urls": self.copilot_allow_urls,
            "copilot_deny_urls": self.copilot_deny_urls,
            "copilot_allow_all_urls": self.copilot_allow_all_urls,
            "copilot_continue": self.copilot_continue,
            "copilot_resume": self.copilot_resume,
            "opencode_auto_title": self.opencode_auto_title,
            "opencode_title_prefix": self.opencode_title_prefix,
            "opencode_disable_prune": self.opencode_disable_prune,
            "opencode_disable_autocompact": self.opencode_disable_autocompact,
            "opencode_disable_claude_code_skills": (
                self.opencode_disable_claude_code_skills
            ),
            "opencode_disable_default_plugins": (self.opencode_disable_default_plugins),
            "opencode_permission_json": self.opencode_permission_json,
            "pi_provider": self.pi_provider,
            "pi_thinking": self.pi_thinking,
            "pi_tools": self.pi_tools,
            "pi_no_tools": self.pi_no_tools,
            "pi_no_session": self.pi_no_session,
            "pi_session_dir": self.pi_session_dir,
            "pi_continue": self.pi_continue,
            "pi_resume": self.pi_resume,
            "pi_offline": self.pi_offline,
            "capture_output": self.capture_output,
            "capture_strategy": self.capture_strategy,
            "max_stdout_bytes": self.max_stdout_bytes,
            "max_stderr_bytes": self.max_stderr_bytes,
            "max_combined_output_bytes": self.max_combined_output_bytes,
            "collect_events": self.collect_events,
            "collect_usage": self.collect_usage,
            "stdout_transcript_path": self.stdout_transcript_path,
            "stderr_transcript_path": self.stderr_transcript_path,
            "event_transcript_path": self.event_transcript_path,
            "live_output": self.live_output,
        }
        values.update(overrides)
        return values
