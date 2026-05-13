from __future__ import annotations

import json
import logging
import os
import queue
import shlex
import signal
import subprocess
import threading
import time as _time
from collections.abc import Callable, Generator, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from types import FrameType
from typing import Literal

from harnessbridge.adapters import get_harness
from harnessbridge.adapters.base import Harness
from harnessbridge.adapters.copilot_sessions import (
    default_copilot_home as _default_copilot_home,
)
from harnessbridge.adapters.copilot_sessions import (
    delete_session as _delete_copilot_session,
)
from harnessbridge.adapters.copilot_sessions import (
    newest_session_dir as _newest_copilot_session_dir,
)
from harnessbridge.adapters.copilot_sessions import (
    read_session_metadata as _read_copilot_session_metadata,
)
from harnessbridge.adapters.copilot_sessions import (
    session_state_root as _copilot_session_state_root,
)
from harnessbridge.adapters.copilot_sessions import (
    write_session_metadata as _write_copilot_session_metadata,
)
from harnessbridge.adapters.opencode_sessions import (
    delete_session as _delete_opencode_session,
)
from harnessbridge.commands import (
    CommandInvocation,
    CommandRuntimeOverride,
    ExpandedCommandsResult,
    discover_command_files,
    expand_slash_commands,
)
from harnessbridge.config import (
    HarnessExtensions,
    ResolvedRuntimeContext,
    RuntimeConfig,
    SessionLedgerConfig,
    provider_settings_payload,
    resolve_runtime_context,
    value_source_to_dict,
)
from harnessbridge.config.resolution import ResolvedValueSource
from harnessbridge.errors import (
    HarnessNotInstalledError,
    InvalidPromptError,
    LaunchError,
    UnsupportedHarnessError,
)
from harnessbridge.models import (
    CaptureStrategy,
    PreviewResult,
    RunResult,
    RunStatus,
    RunStreamItem,
    RuntimeEventPayload,
    SessionCleanup,
    SessionMode,
)
from harnessbridge.runtime import supervisor_launch_helpers as _launch_helpers
from harnessbridge.runtime.capture import (
    RuntimeCapture,
    TranscriptWriter,
)
from harnessbridge.runtime.capture import (
    build_capture_policy as _build_capture_policy,
)
from harnessbridge.runtime.capture import (
    close_transcript_writer as _close_transcript_writer,
)
from harnessbridge.runtime.capture import (
    open_transcript_writer as _open_transcript_writer,
)
from harnessbridge.runtime.capture import (
    start_capture_threads as _start_capture_threads,
)
from harnessbridge.runtime.monitor import RuntimeState as _RuntimeState
from harnessbridge.runtime.monitor import (
    done_file_is_ready as _runtime_done_file_is_ready,
)
from harnessbridge.runtime.monitor import (
    monitor_run_until_completion as _runtime_monitor_run_until_completion,
)
from harnessbridge.runtime.monitor import (
    signal_process_group as _runtime_signal_process_group,
)
from harnessbridge.runtime.monitor import (
    stop_process_group as _runtime_stop_process_group,
)
from harnessbridge.runtime.registry import (
    register_active_run as _register_active_run,
)
from harnessbridge.runtime.registry import (
    unregister_active_run as _unregister_active_run,
)
from harnessbridge.runtime.registry import (
    update_registered_run_metadata as _update_registered_run_metadata,
)
from harnessbridge.runtime.supervisor_capture import CollectedExecutionData
from harnessbridge.runtime.supervisor_capture import (
    collect_execution_data as _runtime_collect_execution_data,
)
from harnessbridge.runtime.supervisor_capture import (
    collect_execution_data_best_effort as _runtime_collect_execution_data_best_effort,
)
from harnessbridge.runtime.supervisor_capture import (
    empty_collected_execution_data as _empty_collected_execution_data,
)
from harnessbridge.runtime.supervisor_metadata import (
    env_keys as _env_keys,
)
from harnessbridge.runtime.supervisor_metadata import (
    estimate_prompt_tokens as _estimate_prompt_tokens,
)
from harnessbridge.runtime.supervisor_metadata import (
    prompt_hash as _prompt_hash,
)
from harnessbridge.runtime.supervisor_metadata import (
    prompt_preview as _prompt_preview,
)
from harnessbridge.runtime.supervisor_metadata import (
    runtime_setting as _runtime_setting,
)
from harnessbridge.runtime.supervisor_metadata import (
    runtime_warnings as _runtime_warnings,
)
from harnessbridge.runtime.supervisor_paths import (
    cleanup_file as _cleanup_file,
)
from harnessbridge.runtime.supervisor_paths import (
    prepare_final_message_path as _prepare_final_message_path,
)
from harnessbridge.runtime.supervisor_paths import (
    resolve_cwd as _resolve_cwd,
)
from harnessbridge.runtime.supervisor_paths import (
    resolve_done_file as _resolve_done_file,
)
from harnessbridge.runtime.supervisor_paths import (
    resolve_prompt_template_file as _resolve_prompt_template_file,
)
from harnessbridge.runtime.supervisor_paths import (
    resolve_workspace_roots as _resolve_workspace_roots,
)
from harnessbridge.runtime.supervisor_paths import (
    validate_done_file_path as _validate_done_file_path,
)
from harnessbridge.runtime.supervisor_results import (
    launch_error_result as _launch_error_result,
)
from harnessbridge.runtime.supervisor_sessions import (
    cleanup_transient_session as _cleanup_transient_session_impl,
)
from harnessbridge.runtime.supervisor_sessions import (
    persist_copilot_session_metadata as _persist_copilot_session_metadata_impl,
)
from harnessbridge.runtime.supervisor_signals import (
    RunInterrupted as _BaseRunInterrupted,
)
from harnessbridge.runtime.supervisor_signals import (
    install_active_run_signal_handlers as _install_active_run_signal_handlers_impl,
)
from harnessbridge.runtime.supervisor_signals import (
    interrupted_completion_method as _interrupted_completion_method_impl,
)
from harnessbridge.runtime.supervisor_signals import (
    parent_death_preexec_fn as _parent_death_preexec_fn_impl,
)
from harnessbridge.runtime.supervisor_signals import (
    signal_reason as _signal_reason_impl,
)
from harnessbridge.session_ledger import write_run_session_ledger
from harnessbridge.threads import (
    DEFAULT_THREAD_MAX_CHARS,
    append_thread_turn,
    build_thread_prompt,
    load_thread_context,
    resolve_thread_path,
)
from harnessbridge.utils import apply_prompt_template, read_prompt_template_file

logger = logging.getLogger(__name__)

time = _time

MONITOR_INTERVAL_SECONDS = 0.1
TERMINATE_GRACE_SECONDS = 2.0
KILL_GRACE_SECONDS = 2.0
THREAD_JOIN_TIMEOUT_SECONDS = 5.0
SignalHandler = Callable[[int, FrameType | None], object] | int | None


class _RunInterrupted(_BaseRunInterrupted):
    pass


@dataclass(slots=True, frozen=True)
class PreparedRun:
    runtime_config: RuntimeConfig
    session_ledger_config: SessionLedgerConfig
    harness_extensions: HarnessExtensions
    harness: Harness
    run_cwd: str | None
    resolved_done_file: str | None
    resolved_prompt_template_file: str | None
    final_prompt: str
    session_title: str | None
    structured_output: bool
    final_message_path: str | None
    command: list[str]
    command_display: str
    resolved_config_files: tuple[str, ...]
    resolved_primary_config_root: str | None
    resolved_config_profile: str | None
    resolved_value_sources: dict[str, ResolvedValueSource]
    synthesized_harness_env: dict[str, str]
    synthesized_provider_env: dict[str, str]
    prompt_after_template: str
    prompt_after_command_expansion: str
    expanded_commands: tuple[CommandInvocation, ...]
    thread_file: str | None = None
    thread_exists: bool = False
    thread_original_chars: int | None = None
    thread_context_chars: int | None = None
    thread_context_truncated: bool = False
    thread_prompt: str | None = None
    resolved_read_roots: tuple[str, ...] = ()
    resolved_write_roots: tuple[str, ...] = ()


@dataclass(slots=True, frozen=True)
class RunExecutionContext:
    started_at: datetime
    selected_harness: str
    final_prompt: str
    run_cwd: str | None


def _execute_run(  # noqa: C901
    prompt: str | None = None,
    *,
    harness: str | None = None,
    model: str | None = None,
    agent_name: str | None = None,
    variant: str | None = None,
    session_mode: SessionMode | None = None,
    disable_extensions: bool | None = None,
    config_file: str | None = None,
    config_profile: str | None = None,
    cwd: str | None = None,
    read_roots: tuple[str, ...] | None = None,
    write_roots: tuple[str, ...] | None = None,
    timeout: float | None = None,
    done_file: str | None = None,
    prompt_template_file: str | None = None,
    thread_file: str | None = None,
    thread_max_chars: int | None = None,
    poll_interval_seconds: float | None = None,
    terminate_grace_seconds: float | None = None,
    kill_grace_seconds: float | None = None,
    thread_join_timeout_seconds: float | None = None,
    env: dict[str, str] | None = None,
    title: str | None = None,
    codex_ephemeral: bool | None = None,
    codex_sandbox: str | None = None,
    codex_profile: str | None = None,
    codex_add_dirs: tuple[str, ...] | None = None,
    codex_config_overrides: dict[str, str] | None = None,
    codex_dangerously_bypass_approvals_and_sandbox: bool | None = None,
    copilot_permission_preset: str | None = None,
    copilot_add_dirs: tuple[str, ...] | None = None,
    copilot_allow_all_paths: bool | None = None,
    copilot_allow_tools: tuple[str, ...] | None = None,
    copilot_deny_tools: tuple[str, ...] | None = None,
    copilot_allow_urls: tuple[str, ...] | None = None,
    copilot_deny_urls: tuple[str, ...] | None = None,
    copilot_allow_all_urls: bool | None = None,
    copilot_continue: bool | None = None,
    copilot_resume: str | None = None,
    opencode_auto_title: bool | None = None,
    opencode_title_prefix: str | None = None,
    opencode_disable_prune: bool | None = None,
    opencode_disable_autocompact: bool | None = None,
    opencode_disable_claude_code_skills: bool | None = None,
    opencode_disable_default_plugins: bool | None = None,
    opencode_permission_json: str | None = None,
    pi_provider: str | None = None,
    pi_thinking: str | None = None,
    pi_tools: tuple[str, ...] | None = None,
    pi_no_tools: bool | None = None,
    pi_no_session: bool | None = None,
    pi_session_dir: str | None = None,
    pi_continue: bool | None = None,
    pi_resume: str | None = None,
    pi_offline: bool | None = None,
    custom_profile: str | None = None,
    capture_output: bool = True,
    capture_strategy: CaptureStrategy | None = None,
    max_stdout_bytes: int | None = None,
    max_stderr_bytes: int | None = None,
    max_combined_output_bytes: int | None = None,
    collect_events: bool | None = None,
    stdout_transcript_path: str | None = None,
    stderr_transcript_path: str | None = None,
    event_transcript_path: str | None = None,
    live_output: bool = False,
    on_stdout_line: Callable[[str], None] | None = None,
    on_stderr_line: Callable[[str], None] | None = None,
    on_event: Callable[[RuntimeEventPayload, str], None] | None = None,
) -> Iterator[RunStreamItem]:
    started_at = datetime.now(timezone.utc)
    selected_harness = harness or "unknown"
    final_prompt = prompt or ""
    run_cwd = cwd
    resolved_done_file = done_file
    command: list[str] = []
    runtime_config: RuntimeConfig | None = None
    structured_output = False
    synthesized_harness_env: dict[str, str] = {}
    synthesized_provider_env: dict[str, str] = {}
    resolved_capture_strategy: CaptureStrategy | None = capture_strategy
    resolved_poll_interval_seconds = MONITOR_INTERVAL_SECONDS
    resolved_terminate_grace_seconds = TERMINATE_GRACE_SECONDS
    resolved_kill_grace_seconds = KILL_GRACE_SECONDS
    resolved_thread_join_timeout_seconds = THREAD_JOIN_TIMEOUT_SECONDS
    item_queue: queue.Queue[RunStreamItem] = queue.Queue()
    stdout_writer: TranscriptWriter | None = None
    stderr_writer: TranscriptWriter | None = None
    event_writer: TranscriptWriter | None = None
    runtime_state = _RuntimeState.STARTING
    emitted_states: set[_RuntimeState] = set()
    resolved_prompt_template_file: str | None = None
    final_message_path: str | None = None
    execution_context = RunExecutionContext(
        started_at=started_at,
        selected_harness=selected_harness,
        final_prompt=final_prompt,
        run_cwd=run_cwd,
    )
    prompt_hash_value = _prompt_hash(execution_context.final_prompt)
    resolved_session_id: str | None = None
    resolved_session_title: str | None = None
    provider_metadata_payload: dict[str, object] | None = None
    registered_run_id: str | None = None
    event_harness: Harness | None = None
    prepared: PreparedRun | None = None

    def set_runtime_state(state: _RuntimeState) -> None:
        nonlocal runtime_state
        runtime_state = state
        if state not in emitted_states:
            emitted_states.add(state)
            item_queue.put(
                RunStreamItem(
                    timestamp=datetime.now(timezone.utc),
                    kind="state",
                    state=state.value,
                )
            )
        if event_writer is not None:
            event_writer.write(
                json.dumps(
                    {
                        "ts": datetime.now(timezone.utc).isoformat(),
                        "kind": "state",
                        "state": state.value,
                    }
                )
                + "\n"
            )

    def queue_stdout(line: str) -> None:
        item_queue.put(
            RunStreamItem(
                timestamp=datetime.now(timezone.utc),
                kind="stdout",
                text=line,
                raw_line=line,
            )
        )

    def queue_stderr(line: str) -> None:
        item_queue.put(
            RunStreamItem(
                timestamp=datetime.now(timezone.utc),
                kind="stderr",
                text=line,
                raw_line=line,
            )
        )

    def queue_event(event: RuntimeEventPayload, raw_line: str) -> None:
        item_queue.put(
            RunStreamItem(
                timestamp=datetime.now(timezone.utc),
                kind="event",
                raw_line=raw_line,
                event=event,
            )
        )

    def emit_stdout(line: str) -> None:
        queue_stdout(line)
        if stdout_writer is not None:
            stdout_writer.write(line)
        if on_stdout_line is not None:
            on_stdout_line(line)

    def emit_stderr(line: str) -> None:
        queue_stderr(line)
        if stderr_writer is not None:
            stderr_writer.write(line)
        if on_stderr_line is not None:
            on_stderr_line(line)

    def emit_event(event: RuntimeEventPayload, raw_line: str) -> None:
        nonlocal resolved_session_id, resolved_session_title
        queue_event(event, raw_line)
        if event_writer is not None:
            event_writer.write(
                json.dumps(
                    {
                        "ts": datetime.now(timezone.utc).isoformat(),
                        "kind": "event",
                        "raw_line": raw_line,
                        "event": event,
                    }
                )
                + "\n"
            )
        if on_event is not None:
            on_event(event, raw_line)
        if event_harness is not None:
            update = event_harness.session_update_from_event(event)
            if "session_id" in update:
                resolved_session_id = update["session_id"]
            if "session_title" in update:
                resolved_session_title = update["session_title"]
            if update and registered_run_id is not None:
                _update_registered_run_metadata(registered_run_id, **update)

    try:
        if os.name != "posix":
            raise LaunchError("harnessbridge v1 supports Linux and macOS only.")
        try:
            stdout_writer = _open_transcript_writer(stdout_transcript_path)
            stderr_writer = _open_transcript_writer(stderr_transcript_path)
            event_writer = _open_transcript_writer(event_transcript_path)
        except LaunchError:
            _close_transcript_writer(stdout_writer)
            _close_transcript_writer(stderr_writer)
            _close_transcript_writer(event_writer)
            raise
        set_runtime_state(_RuntimeState.STARTING)
        prepared = prepare_run(
            prompt=prompt,
            harness=harness,
            model=model,
            agent_name=agent_name,
            variant=variant,
            session_mode=session_mode,
            disable_extensions=disable_extensions,
            config_file=config_file,
            config_profile=config_profile,
            cwd=cwd,
            read_roots=read_roots,
            write_roots=write_roots,
            timeout=timeout,
            done_file=done_file,
            prompt_template_file=prompt_template_file,
            thread_file=thread_file,
            thread_max_chars=thread_max_chars,
            poll_interval_seconds=poll_interval_seconds,
            terminate_grace_seconds=terminate_grace_seconds,
            kill_grace_seconds=kill_grace_seconds,
            thread_join_timeout_seconds=thread_join_timeout_seconds,
            capture_strategy=capture_strategy,
            max_stdout_bytes=max_stdout_bytes,
            max_stderr_bytes=max_stderr_bytes,
            max_combined_output_bytes=max_combined_output_bytes,
            collect_events=collect_events,
            env=env,
            title=title,
            codex_ephemeral=codex_ephemeral,
            copilot_permission_preset=copilot_permission_preset,
            copilot_add_dirs=copilot_add_dirs,
            copilot_allow_all_paths=copilot_allow_all_paths,
            copilot_allow_tools=copilot_allow_tools,
            copilot_deny_tools=copilot_deny_tools,
            copilot_allow_urls=copilot_allow_urls,
            copilot_deny_urls=copilot_deny_urls,
            copilot_allow_all_urls=copilot_allow_all_urls,
            copilot_continue=copilot_continue,
            copilot_resume=copilot_resume,
            opencode_auto_title=opencode_auto_title,
            opencode_title_prefix=opencode_title_prefix,
            opencode_disable_prune=opencode_disable_prune,
            opencode_disable_autocompact=opencode_disable_autocompact,
            opencode_disable_claude_code_skills=opencode_disable_claude_code_skills,
            opencode_disable_default_plugins=opencode_disable_default_plugins,
            opencode_permission_json=opencode_permission_json,
            pi_provider=pi_provider,
            pi_thinking=pi_thinking,
            pi_tools=pi_tools,
            pi_no_tools=pi_no_tools,
            pi_no_session=pi_no_session,
            pi_session_dir=pi_session_dir,
            pi_continue=pi_continue,
            pi_resume=pi_resume,
            pi_offline=pi_offline,
            custom_profile=custom_profile,
            live_output=live_output,
        )
        runtime_config = prepared.runtime_config
        resolved_session_title = prepared.session_title
        event_harness = prepared.harness
        provider_metadata_payload = prepared.harness.provider_metadata(
            extensions=prepared.harness_extensions
        )
        selected_harness = runtime_config.harness or selected_harness
        harness_impl = prepared.harness
        final_prompt = prepared.final_prompt
        run_cwd = prepared.run_cwd
        execution_context = RunExecutionContext(
            started_at=started_at,
            selected_harness=selected_harness,
            final_prompt=final_prompt,
            run_cwd=run_cwd,
        )
        prompt_hash_value = _prompt_hash(execution_context.final_prompt)
        resolved_done_file = prepared.resolved_done_file
        resolved_prompt_template_file = prepared.resolved_prompt_template_file
        synthesized_harness_env = prepared.synthesized_harness_env
        synthesized_provider_env = prepared.synthesized_provider_env
        resolved_poll_interval_seconds = _runtime_setting(
            runtime_config,
            "poll_interval_seconds",
            MONITOR_INTERVAL_SECONDS,
        )
        resolved_terminate_grace_seconds = _runtime_setting(
            runtime_config,
            "terminate_grace_seconds",
            TERMINATE_GRACE_SECONDS,
        )
        resolved_kill_grace_seconds = _runtime_setting(
            runtime_config,
            "kill_grace_seconds",
            KILL_GRACE_SECONDS,
        )
        resolved_thread_join_timeout_seconds = _runtime_setting(
            runtime_config,
            "thread_join_timeout_seconds",
            THREAD_JOIN_TIMEOUT_SECONDS,
        )
        resolved_capture_strategy = (
            getattr(runtime_config, "capture_strategy", None) or "full"
        )
        if not harness_impl.is_available():
            raise HarnessNotInstalledError(
                f"{selected_harness!r} is not installed or not available on PATH."
            )

        structured_output = prepared.structured_output
        resolved_capture_strategy_value: CaptureStrategy = (
            resolved_capture_strategy or "full"
        )
        capture_policy = _build_capture_policy(
            strategy=resolved_capture_strategy_value,
            max_stdout_bytes=getattr(runtime_config, "max_stdout_bytes", None),
            max_stderr_bytes=getattr(runtime_config, "max_stderr_bytes", None),
            max_combined_output_bytes=getattr(
                runtime_config,
                "max_combined_output_bytes",
                None,
            ),
        )
        resolved_capture_strategy = resolved_capture_strategy_value
        final_message_path = prepared.final_message_path
        command = list(prepared.command)
    except (UnsupportedHarnessError, HarnessNotInstalledError, LaunchError) as exc:
        yield RunStreamItem(
            timestamp=datetime.now(timezone.utc),
            kind="result",
            result=_launch_error_result(
                harness=selected_harness,
                prompt=final_prompt,
                cwd=run_cwd,
                command=command,
                done_file=resolved_done_file,
                started_at=started_at,
                error=exc,
                capture_strategy=resolved_capture_strategy,
                structured_output=structured_output,
                resolved_model=(
                    runtime_config.model if runtime_config is not None else model
                ),
                resolved_agent_name=(
                    runtime_config.agent_name
                    if runtime_config is not None
                    else agent_name
                ),
                resolved_variant=(
                    runtime_config.variant if runtime_config is not None else variant
                ),
                resolved_session_mode=(
                    runtime_config.session_mode
                    if runtime_config is not None
                    else (session_mode or "transient")
                ),
                resolved_prompt_template_file=resolved_prompt_template_file,
                prompt_preview=_prompt_preview(final_prompt),
                env_keys_applied=_env_keys(
                    runtime_config,
                    synthesized_env=synthesized_harness_env,
                    provider_env=synthesized_provider_env,
                ),
                final_message_path_used=bool(final_message_path),
                stdout_transcript_path=stdout_transcript_path,
                stderr_transcript_path=stderr_transcript_path,
                event_transcript_path=event_transcript_path,
                prompt_hash=prompt_hash_value,
                read_roots=(
                    list(prepared.resolved_read_roots)
                    if prepared is not None and prepared.resolved_read_roots
                    else None
                ),
                write_roots=(
                    list(prepared.resolved_write_roots)
                    if prepared is not None and prepared.resolved_write_roots
                    else None
                ),
            ),
        )
        return

    assert prepared is not None
    child_env = build_child_env(prepared)
    effective_collect_events = bool(getattr(runtime_config, "collect_events", None))

    stdout_target = (
        subprocess.PIPE
        if capture_output
        or effective_collect_events
        or structured_output
        or on_stdout_line is not None
        or on_event is not None
        else subprocess.DEVNULL
    )
    stderr_target = (
        subprocess.PIPE
        if capture_output or effective_collect_events or on_stderr_line is not None
        else subprocess.DEVNULL
    )
    prompt_stdin = final_prompt if harness_impl.prompt_via_stdin() else None
    stdin_target = subprocess.PIPE if prompt_stdin is not None else None
    process: subprocess.Popen[str] | None = None
    try:
        process = subprocess.Popen(
            command,
            cwd=run_cwd,
            env=child_env,
            stdin=stdin_target,
            stdout=stdout_target,
            stderr=stderr_target,
            text=True,
            bufsize=1,
            start_new_session=True,
            preexec_fn=_parent_death_preexec_fn(),
        )
    except OSError as exc:
        fallback_command = _stdin_fallback_command_for_launch_error(
            harness_name=selected_harness,
            command=command,
            prompt=final_prompt,
            launch_error=exc,
            prompt_stdin=prompt_stdin,
        )
        if fallback_command is not None:
            try:
                process = subprocess.Popen(
                    fallback_command,
                    cwd=run_cwd,
                    env=child_env,
                    stdin=subprocess.PIPE,
                    stdout=stdout_target,
                    stderr=stderr_target,
                    text=True,
                    bufsize=1,
                    start_new_session=True,
                    preexec_fn=_parent_death_preexec_fn(),
                )
            except OSError:
                process = None
            else:
                command = fallback_command
                prompt_stdin = final_prompt
                stdin_target = subprocess.PIPE
        if process is None:
            _cleanup_file(final_message_path)
            yield RunStreamItem(
                timestamp=datetime.now(timezone.utc),
                kind="result",
                result=_launch_error_result(
                    harness=selected_harness,
                    prompt=final_prompt,
                    cwd=run_cwd,
                    command=command,
                    done_file=resolved_done_file,
                    started_at=started_at,
                    error=LaunchError(f"Failed to launch {selected_harness!r}: {exc}"),
                    capture_strategy=resolved_capture_strategy,
                    structured_output=structured_output,
                    resolved_model=runtime_config.model,
                    resolved_agent_name=runtime_config.agent_name,
                    resolved_variant=runtime_config.variant,
                    resolved_session_mode=runtime_config.session_mode,
                    resolved_prompt_template_file=resolved_prompt_template_file,
                    prompt_preview=_prompt_preview(final_prompt),
                    env_keys_applied=_env_keys(
                        runtime_config,
                        synthesized_env=synthesized_harness_env,
                        provider_env=synthesized_provider_env,
                    ),
                    final_message_path_used=bool(final_message_path),
                    stdout_transcript_path=stdout_transcript_path,
                    stderr_transcript_path=stderr_transcript_path,
                    event_transcript_path=event_transcript_path,
                    prompt_hash=prompt_hash_value,
                    read_roots=(
                        list(prepared.resolved_read_roots)
                        if prepared is not None and prepared.resolved_read_roots
                        else None
                    ),
                    write_roots=(
                        list(prepared.resolved_write_roots)
                        if prepared is not None and prepared.resolved_write_roots
                        else None
                    ),
                ),
            )
            return

    try:
        if prompt_stdin is not None and process.stdin is not None:
            process.stdin.write(prompt_stdin)
            process.stdin.close()
    except OSError as exc:
        _cleanup_file(final_message_path)
        try:
            _stop_process_group(
                process,
                terminate_grace_seconds=resolved_terminate_grace_seconds,
                kill_grace_seconds=resolved_kill_grace_seconds,
            )
        except Exception:
            logger.exception("Failed to stop child process after stdin write error")
        yield RunStreamItem(
            timestamp=datetime.now(timezone.utc),
            kind="result",
            result=_launch_error_result(
                harness=selected_harness,
                prompt=final_prompt,
                cwd=run_cwd,
                command=command,
                done_file=resolved_done_file,
                started_at=started_at,
                error=LaunchError(
                    _format_stdin_write_error(
                        harness_name=selected_harness,
                        exc=exc,
                        process=process,
                    )
                ),
                capture_strategy=resolved_capture_strategy,
                structured_output=structured_output,
                resolved_model=runtime_config.model,
                resolved_agent_name=runtime_config.agent_name,
                resolved_variant=runtime_config.variant,
                resolved_session_mode=runtime_config.session_mode,
                resolved_prompt_template_file=resolved_prompt_template_file,
                prompt_preview=_prompt_preview(final_prompt),
                env_keys_applied=_env_keys(
                    runtime_config,
                    synthesized_env=synthesized_harness_env,
                    provider_env=synthesized_provider_env,
                ),
                final_message_path_used=bool(final_message_path),
                stdout_transcript_path=stdout_transcript_path,
                stderr_transcript_path=stderr_transcript_path,
                event_transcript_path=event_transcript_path,
                prompt_hash=prompt_hash_value,
                read_roots=(
                    list(prepared.resolved_read_roots)
                    if prepared is not None and prepared.resolved_read_roots
                    else None
                ),
                write_roots=(
                    list(prepared.resolved_write_roots)
                    if prepared is not None and prepared.resolved_write_roots
                    else None
                ),
            ),
        )
        return

    logger.debug("Started %s with pid=%s", selected_harness, process.pid)
    registered_run_path: str | None = None
    remove_registered_run = False
    try:
        process_group_id = os.getpgid(process.pid)
    except ProcessLookupError:
        process_group_id = process.pid
    registered_run = _register_active_run(
        pid=process.pid,
        pgid=process_group_id,
        harness=selected_harness,
        command=command,
        cwd=run_cwd,
        prompt_hash=prompt_hash_value,
        provider=(
            selected_harness if selected_harness in {"opencode", "copilot"} else None
        ),
        session_title=prepared.session_title,
        started_at=started_at,
    )
    if registered_run is not None:
        registered_run_id = registered_run.run_id
        registered_run_path = registered_run.registry_path
    capture: RuntimeCapture | None = None
    threads: list[threading.Thread] = []
    collected = _empty_collected_execution_data()
    status: RunStatus
    completion_method: str | None

    cleanup_attempted = False

    def cleanup_child_on_abort() -> Literal["exit", "sigterm", "sigkill"] | None:
        nonlocal cleanup_attempted
        if cleanup_attempted:
            return None
        cleanup_attempted = True
        if process.poll() is not None:
            return "exit"
        try:
            set_runtime_state(_RuntimeState.STOPPING)
            return _stop_process_group(
                process,
                terminate_grace_seconds=resolved_terminate_grace_seconds,
                kill_grace_seconds=resolved_kill_grace_seconds,
            )
        except Exception:
            logger.exception(
                "Failed to stop child process group during interruption cleanup"
            )
            return None

    try:
        with _install_active_run_signal_handlers():
            set_runtime_state(_RuntimeState.RUNNING)
            capture, threads = _start_capture_threads(
                process,
                harness_impl,
                capture_policy=capture_policy,
                structured_output=structured_output,
                collect_events=effective_collect_events,
                on_stdout_line=emit_stdout,
                on_stderr_line=emit_stderr,
                on_event=emit_event,
            )
            try:
                status, completion_method = yield from _monitor_run_until_completion(
                    process,
                    capture,
                    item_queue=item_queue,
                    timeout=runtime_config.timeout,
                    done_file=prepared.resolved_done_file,
                    poll_interval_seconds=resolved_poll_interval_seconds,
                    terminate_grace_seconds=resolved_terminate_grace_seconds,
                    kill_grace_seconds=resolved_kill_grace_seconds,
                    set_runtime_state=set_runtime_state,
                    current_runtime_state=lambda: runtime_state,
                )
                collected = _collect_execution_data(
                    capture,
                    threads,
                    capture_output,
                    collect_events=effective_collect_events,
                    final_message_path=final_message_path,
                    thread_join_timeout_seconds=resolved_thread_join_timeout_seconds,
                )
            except _RunInterrupted as exc:
                stop_method = cleanup_child_on_abort()
                collected = _collect_execution_data_best_effort(
                    capture,
                    threads,
                    capture_output,
                    collect_events=effective_collect_events,
                    final_message_path=final_message_path,
                    thread_join_timeout_seconds=resolved_thread_join_timeout_seconds,
                )
                status = RunStatus.INTERRUPTED
                completion_method = _interrupted_completion_method(
                    exc.reason,
                    stop_method,
                )
                remove_registered_run = _should_unregister_run(process, stop_method)
            except KeyboardInterrupt:
                stop_method = cleanup_child_on_abort()
                collected = _collect_execution_data_best_effort(
                    capture,
                    threads,
                    capture_output,
                    collect_events=effective_collect_events,
                    final_message_path=final_message_path,
                    thread_join_timeout_seconds=resolved_thread_join_timeout_seconds,
                )
                status = RunStatus.INTERRUPTED
                completion_method = _interrupted_completion_method(
                    "keyboard_interrupt",
                    stop_method,
                )
                remove_registered_run = _should_unregister_run(process, stop_method)
            except GeneratorExit:
                stop_method = cleanup_child_on_abort()
                remove_registered_run = _should_unregister_run(process, stop_method)
                raise
            except BaseException:
                stop_method = cleanup_child_on_abort()
                remove_registered_run = _should_unregister_run(process, stop_method)
                raise
        remove_registered_run = True
    finally:
        set_runtime_state(_RuntimeState.FINISHED)
        finished_at = datetime.now(timezone.utc)
        _cleanup_file(final_message_path)
        _close_transcript_writer(stdout_writer)
        _close_transcript_writer(stderr_writer)
        _close_transcript_writer(event_writer)
        if remove_registered_run:
            _unregister_active_run(registered_run_path)

    yield from _drain_stream_items(item_queue)

    resolved_session_id, resolved_session_title = _persist_copilot_session_metadata(
        selected_harness=selected_harness,
        prepared=prepared,
        runtime_config=runtime_config,
        run_cwd=run_cwd,
        started_at=started_at,
        finished_at=finished_at,
        prompt_hash=prompt_hash_value,
        resolved_session_id=resolved_session_id,
        resolved_session_title=resolved_session_title,
        registered_run_id=registered_run_id,
    )
    session_cleanup = _cleanup_transient_session(
        selected_harness=selected_harness,
        session_mode=runtime_config.session_mode,
        prepared=prepared,
        resolved_session_id=resolved_session_id,
    )
    runtime_warnings = _runtime_warnings(
        stdout_truncated=collected.stdout_truncated,
        stderr_truncated=collected.stderr_truncated,
        stdout_bytes=collected.stdout_bytes,
        stderr_bytes=collected.stderr_bytes,
        final_message_path_used=bool(final_message_path),
        final_message=collected.final_message,
    )
    if session_cleanup.warning is not None:
        runtime_warnings = [*(runtime_warnings or []), session_cleanup.warning]

    duration_seconds = finished_at.timestamp() - started_at.timestamp()
    result = RunResult(
        harness=selected_harness,
        status=status,
        prompt=final_prompt,
        cwd=run_cwd,
        command=command,
        returncode=process.returncode,
        pid=process.pid,
        started_at=started_at,
        finished_at=finished_at,
        duration_seconds=duration_seconds,
        completion_method=completion_method,
        stdout=collected.stdout,
        stderr=collected.stderr,
        done_file=resolved_done_file,
        final_message=collected.final_message,
        session_id=resolved_session_id,
        session_title=resolved_session_title,
        session_cleanup=session_cleanup,
        provider_metadata=provider_metadata_payload,
        terminal_event=collected.terminal_event,
        assistant_frames=collected.assistant_frames,
        usage=collected.usage,
        usage_raw=collected.usage_raw,
        usage_source=collected.usage_source,
        events=collected.events,
        event_count=collected.event_count,
        stdout_bytes=collected.stdout_bytes,
        stderr_bytes=collected.stderr_bytes,
        runtime_warnings=runtime_warnings,
        stdout_truncated=collected.stdout_truncated,
        stderr_truncated=collected.stderr_truncated,
        capture_strategy=resolved_capture_strategy,
        structured_output=structured_output,
        resolved_model=runtime_config.model,
        resolved_agent_name=runtime_config.agent_name,
        resolved_variant=runtime_config.variant,
        resolved_session_mode=runtime_config.session_mode,
        resolved_prompt_template_file=resolved_prompt_template_file,
        resolved_config_files=list(prepared.resolved_config_files),
        resolved_primary_config_root=prepared.resolved_primary_config_root,
        resolved_value_sources=_prepared_value_sources(prepared),
        prompt_hash=prompt_hash_value,
        prompt_preview=_prompt_preview(final_prompt),
        prompt_after_template=prepared.prompt_after_template,
        prompt_after_command_expansion=prepared.prompt_after_command_expansion,
        expanded_commands=prepared.expanded_commands,
        command_display=prepared.command_display,
        env_keys_applied=_env_keys(
            runtime_config,
            synthesized_env=synthesized_harness_env,
            provider_env=synthesized_provider_env,
        ),
        final_message_path_used=bool(final_message_path),
        stdout_transcript_path=stdout_transcript_path,
        stderr_transcript_path=stderr_transcript_path,
        event_transcript_path=event_transcript_path,
        read_roots=list(prepared.resolved_read_roots) or None,
        write_roots=list(prepared.resolved_write_roots) or None,
    )
    result = _with_result_text_metadata(result)
    if prepared.session_ledger_config.enabled:
        export_for_toktrail = _should_export_for_toktrail(
            session_ledger=prepared.session_ledger_config,
            session_mode=result.resolved_session_mode,
        )
        try:
            session_ref = write_run_session_ledger(
                result,
                store_prompts=prepared.session_ledger_config.store_prompts,
                store_assistant_text=prepared.session_ledger_config.store_assistant_text,
                export_for_toktrail=export_for_toktrail,
            )
        except OSError as exc:
            warnings = [
                *(result.runtime_warnings or []),
                f"failed to write harnessbridge session ledger: {exc}",
            ]
            result = replace(result, runtime_warnings=warnings or None)
        else:
            warnings = list(result.runtime_warnings or [])
            if session_ref.index_path is None:
                warnings.append("failed to append harnessbridge session index")
            if export_for_toktrail and session_ref.toktrail_path is None:
                warnings.append(
                    "failed to export harnessbridge session ledger for toktrail"
                )
            result = replace(
                result,
                runtime_warnings=warnings or None,
                harnessbridge_session=session_ref,
            )
    if prepared.thread_file is not None and result.status is not RunStatus.LAUNCH_ERROR:
        try:
            append_thread_turn(
                prepared.thread_file,
                result=result,
                user_prompt=prepared.thread_prompt
                or prepared.prompt_after_command_expansion,
                assistant_text=result.best_text,
            )
        except LaunchError as exc:
            result = replace(
                result,
                runtime_warnings=[*(result.runtime_warnings or []), str(exc)],
            )
    yield RunStreamItem(
        timestamp=datetime.now(timezone.utc),
        kind="result",
        result=result,
    )


def _drain_stream_items(
    item_queue: queue.Queue[RunStreamItem],
) -> Iterator[RunStreamItem]:
    while True:
        try:
            yield item_queue.get_nowait()
        except queue.Empty:
            return


def _with_result_text_metadata(result: RunResult) -> RunResult:
    output_text = result.best_text
    output_preview = (
        _compact_preview(output_text, limit=120) if output_text is not None else None
    )
    return replace(
        result,
        output_preview=output_preview or None,
    )


def _should_export_for_toktrail(
    *,
    session_ledger: SessionLedgerConfig,
    session_mode: SessionMode | None,
) -> bool:
    if not session_ledger.export_for_toktrail:
        return False
    if session_ledger.toktrail_scope == "off":
        return False
    if session_ledger.toktrail_scope == "all":
        return True
    return session_mode == "transient"


def _compact_preview(text: str, *, limit: int = 120) -> str:
    normalized = " ".join(text.split())
    if len(normalized) <= limit:
        return normalized
    if limit <= 3:
        return "." * limit
    return normalized[: limit - 3] + "..."


def _monitor_run_until_completion(
    process: subprocess.Popen[str],
    capture: RuntimeCapture,
    *,
    item_queue: queue.Queue[RunStreamItem],
    timeout: float | None,
    done_file: str | None,
    poll_interval_seconds: float,
    terminate_grace_seconds: float,
    kill_grace_seconds: float,
    set_runtime_state: Callable[[_RuntimeState], None],
    current_runtime_state: Callable[[], _RuntimeState],
) -> Generator[RunStreamItem, None, tuple[RunStatus, str]]:
    return (
        yield from _runtime_monitor_run_until_completion(
            process,
            capture,
            item_queue=item_queue,
            timeout=timeout,
            done_file=done_file,
            poll_interval_seconds=poll_interval_seconds,
            terminate_grace_seconds=terminate_grace_seconds,
            kill_grace_seconds=kill_grace_seconds,
            set_runtime_state=set_runtime_state,
            current_runtime_state=current_runtime_state,
            drain_stream_items=_drain_stream_items,
            stop_process_group=_stop_process_group,
            done_file_is_ready=_done_file_is_ready,
        )
    )


def run_once(
    prompt: str | None = None,
    *,
    harness: str | None = None,
    model: str | None = None,
    agent_name: str | None = None,
    variant: str | None = None,
    session_mode: SessionMode | None = None,
    disable_extensions: bool | None = None,
    config_file: str | None = None,
    config_profile: str | None = None,
    cwd: str | None = None,
    read_roots: tuple[str, ...] | None = None,
    write_roots: tuple[str, ...] | None = None,
    timeout: float | None = None,
    done_file: str | None = None,
    prompt_template_file: str | None = None,
    thread_file: str | None = None,
    thread_max_chars: int | None = None,
    poll_interval_seconds: float | None = None,
    terminate_grace_seconds: float | None = None,
    kill_grace_seconds: float | None = None,
    thread_join_timeout_seconds: float | None = None,
    env: dict[str, str] | None = None,
    title: str | None = None,
    codex_ephemeral: bool | None = None,
    codex_sandbox: str | None = None,
    codex_profile: str | None = None,
    codex_add_dirs: tuple[str, ...] | None = None,
    codex_config_overrides: dict[str, str] | None = None,
    codex_dangerously_bypass_approvals_and_sandbox: bool | None = None,
    copilot_permission_preset: str | None = None,
    copilot_add_dirs: tuple[str, ...] | None = None,
    copilot_allow_all_paths: bool | None = None,
    copilot_allow_tools: tuple[str, ...] | None = None,
    copilot_deny_tools: tuple[str, ...] | None = None,
    copilot_allow_urls: tuple[str, ...] | None = None,
    copilot_deny_urls: tuple[str, ...] | None = None,
    copilot_allow_all_urls: bool | None = None,
    copilot_continue: bool | None = None,
    copilot_resume: str | None = None,
    opencode_auto_title: bool | None = None,
    opencode_title_prefix: str | None = None,
    opencode_disable_prune: bool | None = None,
    opencode_disable_autocompact: bool | None = None,
    opencode_disable_claude_code_skills: bool | None = None,
    opencode_disable_default_plugins: bool | None = None,
    opencode_permission_json: str | None = None,
    pi_provider: str | None = None,
    pi_thinking: str | None = None,
    pi_tools: tuple[str, ...] | None = None,
    pi_no_tools: bool | None = None,
    pi_no_session: bool | None = None,
    pi_session_dir: str | None = None,
    pi_continue: bool | None = None,
    pi_resume: str | None = None,
    pi_offline: bool | None = None,
    custom_profile: str | None = None,
    capture_output: bool = True,
    capture_strategy: CaptureStrategy | None = None,
    max_stdout_bytes: int | None = None,
    max_stderr_bytes: int | None = None,
    max_combined_output_bytes: int | None = None,
    collect_events: bool | None = None,
    stdout_transcript_path: str | None = None,
    stderr_transcript_path: str | None = None,
    event_transcript_path: str | None = None,
    live_output: bool = False,
    on_stdout_line: Callable[[str], None] | None = None,
    on_stderr_line: Callable[[str], None] | None = None,
    on_event: Callable[[RuntimeEventPayload, str], None] | None = None,
) -> RunResult:
    final_result: RunResult | None = None
    for item in _execute_run(
        prompt=prompt,
        harness=harness,
        model=model,
        agent_name=agent_name,
        variant=variant,
        session_mode=session_mode,
        disable_extensions=disable_extensions,
        config_file=config_file,
        config_profile=config_profile,
        cwd=cwd,
        read_roots=read_roots,
        write_roots=write_roots,
        timeout=timeout,
        done_file=done_file,
        prompt_template_file=prompt_template_file,
        thread_file=thread_file,
        thread_max_chars=thread_max_chars,
        poll_interval_seconds=poll_interval_seconds,
        terminate_grace_seconds=terminate_grace_seconds,
        kill_grace_seconds=kill_grace_seconds,
        thread_join_timeout_seconds=thread_join_timeout_seconds,
        env=env,
        title=title,
        codex_ephemeral=codex_ephemeral,
        codex_sandbox=codex_sandbox,
        codex_profile=codex_profile,
        codex_add_dirs=codex_add_dirs,
        codex_config_overrides=codex_config_overrides,
        codex_dangerously_bypass_approvals_and_sandbox=codex_dangerously_bypass_approvals_and_sandbox,
        copilot_permission_preset=copilot_permission_preset,
        copilot_add_dirs=copilot_add_dirs,
        copilot_allow_all_paths=copilot_allow_all_paths,
        copilot_allow_tools=copilot_allow_tools,
        copilot_deny_tools=copilot_deny_tools,
        copilot_allow_urls=copilot_allow_urls,
        copilot_deny_urls=copilot_deny_urls,
        copilot_allow_all_urls=copilot_allow_all_urls,
        copilot_continue=copilot_continue,
        copilot_resume=copilot_resume,
        opencode_auto_title=opencode_auto_title,
        opencode_title_prefix=opencode_title_prefix,
        opencode_disable_prune=opencode_disable_prune,
        opencode_disable_autocompact=opencode_disable_autocompact,
        opencode_disable_claude_code_skills=opencode_disable_claude_code_skills,
        opencode_disable_default_plugins=opencode_disable_default_plugins,
        opencode_permission_json=opencode_permission_json,
        pi_provider=pi_provider,
        pi_thinking=pi_thinking,
        pi_tools=pi_tools,
        pi_no_tools=pi_no_tools,
        pi_no_session=pi_no_session,
        pi_session_dir=pi_session_dir,
        pi_continue=pi_continue,
        pi_resume=pi_resume,
        pi_offline=pi_offline,
        custom_profile=custom_profile,
        capture_output=capture_output,
        capture_strategy=capture_strategy,
        max_stdout_bytes=max_stdout_bytes,
        max_stderr_bytes=max_stderr_bytes,
        max_combined_output_bytes=max_combined_output_bytes,
        collect_events=collect_events,
        stdout_transcript_path=stdout_transcript_path,
        stderr_transcript_path=stderr_transcript_path,
        event_transcript_path=event_transcript_path,
        live_output=live_output,
        on_stdout_line=on_stdout_line,
        on_stderr_line=on_stderr_line,
        on_event=on_event,
    ):
        if item.kind == "result" and item.result is not None:
            final_result = item.result

    if final_result is None:  # pragma: no cover - defensive
        raise LaunchError("Runtime engine completed without producing a result.")
    return final_result


def run_stream(
    prompt: str | None = None,
    *,
    harness: str | None = None,
    model: str | None = None,
    agent_name: str | None = None,
    variant: str | None = None,
    session_mode: SessionMode | None = None,
    disable_extensions: bool | None = None,
    config_file: str | None = None,
    config_profile: str | None = None,
    cwd: str | None = None,
    read_roots: tuple[str, ...] | None = None,
    write_roots: tuple[str, ...] | None = None,
    timeout: float | None = None,
    done_file: str | None = None,
    prompt_template_file: str | None = None,
    thread_file: str | None = None,
    thread_max_chars: int | None = None,
    poll_interval_seconds: float | None = None,
    terminate_grace_seconds: float | None = None,
    kill_grace_seconds: float | None = None,
    thread_join_timeout_seconds: float | None = None,
    env: dict[str, str] | None = None,
    title: str | None = None,
    codex_ephemeral: bool | None = None,
    codex_sandbox: str | None = None,
    codex_profile: str | None = None,
    codex_add_dirs: tuple[str, ...] | None = None,
    codex_config_overrides: dict[str, str] | None = None,
    codex_dangerously_bypass_approvals_and_sandbox: bool | None = None,
    copilot_permission_preset: str | None = None,
    copilot_add_dirs: tuple[str, ...] | None = None,
    copilot_allow_all_paths: bool | None = None,
    copilot_allow_tools: tuple[str, ...] | None = None,
    copilot_deny_tools: tuple[str, ...] | None = None,
    copilot_allow_urls: tuple[str, ...] | None = None,
    copilot_deny_urls: tuple[str, ...] | None = None,
    copilot_allow_all_urls: bool | None = None,
    copilot_continue: bool | None = None,
    copilot_resume: str | None = None,
    opencode_auto_title: bool | None = None,
    opencode_title_prefix: str | None = None,
    opencode_disable_prune: bool | None = None,
    opencode_disable_autocompact: bool | None = None,
    opencode_disable_claude_code_skills: bool | None = None,
    opencode_disable_default_plugins: bool | None = None,
    opencode_permission_json: str | None = None,
    pi_provider: str | None = None,
    pi_thinking: str | None = None,
    pi_tools: tuple[str, ...] | None = None,
    pi_no_tools: bool | None = None,
    pi_no_session: bool | None = None,
    pi_session_dir: str | None = None,
    pi_continue: bool | None = None,
    pi_resume: str | None = None,
    pi_offline: bool | None = None,
    custom_profile: str | None = None,
    capture_output: bool = True,
    capture_strategy: CaptureStrategy | None = None,
    max_stdout_bytes: int | None = None,
    max_stderr_bytes: int | None = None,
    max_combined_output_bytes: int | None = None,
    collect_events: bool | None = None,
    stdout_transcript_path: str | None = None,
    stderr_transcript_path: str | None = None,
    event_transcript_path: str | None = None,
    live_output: bool = False,
) -> Iterator[RunStreamItem]:
    yield from _execute_run(
        prompt=prompt,
        harness=harness,
        model=model,
        agent_name=agent_name,
        variant=variant,
        session_mode=session_mode,
        disable_extensions=disable_extensions,
        config_file=config_file,
        config_profile=config_profile,
        cwd=cwd,
        read_roots=read_roots,
        write_roots=write_roots,
        timeout=timeout,
        done_file=done_file,
        prompt_template_file=prompt_template_file,
        thread_file=thread_file,
        thread_max_chars=thread_max_chars,
        poll_interval_seconds=poll_interval_seconds,
        terminate_grace_seconds=terminate_grace_seconds,
        kill_grace_seconds=kill_grace_seconds,
        thread_join_timeout_seconds=thread_join_timeout_seconds,
        env=env,
        title=title,
        codex_ephemeral=codex_ephemeral,
        codex_sandbox=codex_sandbox,
        codex_profile=codex_profile,
        codex_add_dirs=codex_add_dirs,
        codex_config_overrides=codex_config_overrides,
        codex_dangerously_bypass_approvals_and_sandbox=codex_dangerously_bypass_approvals_and_sandbox,
        copilot_permission_preset=copilot_permission_preset,
        copilot_add_dirs=copilot_add_dirs,
        copilot_allow_all_paths=copilot_allow_all_paths,
        copilot_allow_tools=copilot_allow_tools,
        copilot_deny_tools=copilot_deny_tools,
        copilot_allow_urls=copilot_allow_urls,
        copilot_deny_urls=copilot_deny_urls,
        copilot_allow_all_urls=copilot_allow_all_urls,
        copilot_continue=copilot_continue,
        copilot_resume=copilot_resume,
        opencode_auto_title=opencode_auto_title,
        opencode_title_prefix=opencode_title_prefix,
        opencode_disable_prune=opencode_disable_prune,
        opencode_disable_autocompact=opencode_disable_autocompact,
        opencode_disable_claude_code_skills=opencode_disable_claude_code_skills,
        opencode_disable_default_plugins=opencode_disable_default_plugins,
        opencode_permission_json=opencode_permission_json,
        pi_provider=pi_provider,
        pi_thinking=pi_thinking,
        pi_tools=pi_tools,
        pi_no_tools=pi_no_tools,
        pi_no_session=pi_no_session,
        pi_session_dir=pi_session_dir,
        pi_continue=pi_continue,
        pi_resume=pi_resume,
        pi_offline=pi_offline,
        custom_profile=custom_profile,
        capture_output=capture_output,
        capture_strategy=capture_strategy,
        max_stdout_bytes=max_stdout_bytes,
        max_stderr_bytes=max_stderr_bytes,
        max_combined_output_bytes=max_combined_output_bytes,
        collect_events=collect_events,
        stdout_transcript_path=stdout_transcript_path,
        stderr_transcript_path=stderr_transcript_path,
        event_transcript_path=event_transcript_path,
        live_output=live_output,
    )


def prepare_run(
    prompt: str | None = None,
    *,
    harness: str | None = None,
    model: str | None = None,
    agent_name: str | None = None,
    variant: str | None = None,
    session_mode: SessionMode | None = None,
    disable_extensions: bool | None = None,
    config_file: str | None = None,
    config_profile: str | None = None,
    cwd: str | None = None,
    read_roots: tuple[str, ...] | None = None,
    write_roots: tuple[str, ...] | None = None,
    timeout: float | None = None,
    done_file: str | None = None,
    prompt_template_file: str | None = None,
    thread_file: str | None = None,
    thread_max_chars: int | None = None,
    poll_interval_seconds: float | None = None,
    terminate_grace_seconds: float | None = None,
    kill_grace_seconds: float | None = None,
    thread_join_timeout_seconds: float | None = None,
    capture_strategy: CaptureStrategy | None = None,
    max_stdout_bytes: int | None = None,
    max_stderr_bytes: int | None = None,
    max_combined_output_bytes: int | None = None,
    collect_events: bool | None = None,
    env: dict[str, str] | None = None,
    title: str | None = None,
    codex_ephemeral: bool | None = None,
    codex_sandbox: str | None = None,
    codex_profile: str | None = None,
    codex_add_dirs: tuple[str, ...] | None = None,
    codex_config_overrides: dict[str, str] | None = None,
    codex_dangerously_bypass_approvals_and_sandbox: bool | None = None,
    copilot_permission_preset: str | None = None,
    copilot_add_dirs: tuple[str, ...] | None = None,
    copilot_allow_all_paths: bool | None = None,
    copilot_allow_tools: tuple[str, ...] | None = None,
    copilot_deny_tools: tuple[str, ...] | None = None,
    copilot_allow_urls: tuple[str, ...] | None = None,
    copilot_deny_urls: tuple[str, ...] | None = None,
    copilot_allow_all_urls: bool | None = None,
    copilot_continue: bool | None = None,
    copilot_resume: str | None = None,
    opencode_auto_title: bool | None = None,
    opencode_title_prefix: str | None = None,
    opencode_disable_prune: bool | None = None,
    opencode_disable_autocompact: bool | None = None,
    opencode_disable_claude_code_skills: bool | None = None,
    opencode_disable_default_plugins: bool | None = None,
    opencode_permission_json: str | None = None,
    pi_provider: str | None = None,
    pi_thinking: str | None = None,
    pi_tools: tuple[str, ...] | None = None,
    pi_no_tools: bool | None = None,
    pi_no_session: bool | None = None,
    pi_session_dir: str | None = None,
    pi_continue: bool | None = None,
    pi_resume: str | None = None,
    pi_offline: bool | None = None,
    custom_profile: str | None = None,
    live_output: bool = False,
) -> PreparedRun:
    if not prompt or not prompt.strip():
        raise InvalidPromptError("Prompt must not be empty.")

    runtime_context = resolve_runtime_context(
        harness=harness,
        model=model,
        agent_name=agent_name,
        variant=variant,
        session_mode=session_mode,
        disable_extensions=disable_extensions,
        cwd=cwd,
        timeout=timeout,
        done_file=done_file,
        prompt_template_file=prompt_template_file,
        poll_interval_seconds=poll_interval_seconds,
        terminate_grace_seconds=terminate_grace_seconds,
        kill_grace_seconds=kill_grace_seconds,
        thread_join_timeout_seconds=thread_join_timeout_seconds,
        capture_strategy=capture_strategy,
        max_stdout_bytes=max_stdout_bytes,
        max_stderr_bytes=max_stderr_bytes,
        max_combined_output_bytes=max_combined_output_bytes,
        collect_events=collect_events,
        env=env,
        title=title,
        codex_ephemeral=codex_ephemeral,
        codex_sandbox=codex_sandbox,
        codex_profile=codex_profile,
        codex_add_dirs=codex_add_dirs,
        codex_config_overrides=codex_config_overrides,
        codex_dangerously_bypass_approvals_and_sandbox=codex_dangerously_bypass_approvals_and_sandbox,
        copilot_permission_preset=copilot_permission_preset,
        copilot_add_dirs=copilot_add_dirs,
        copilot_allow_all_paths=copilot_allow_all_paths,
        copilot_allow_tools=copilot_allow_tools,
        copilot_deny_tools=copilot_deny_tools,
        copilot_allow_urls=copilot_allow_urls,
        copilot_deny_urls=copilot_deny_urls,
        copilot_allow_all_urls=copilot_allow_all_urls,
        copilot_continue=copilot_continue,
        copilot_resume=copilot_resume,
        opencode_auto_title=opencode_auto_title,
        opencode_title_prefix=opencode_title_prefix,
        opencode_disable_prune=opencode_disable_prune,
        opencode_disable_autocompact=opencode_disable_autocompact,
        opencode_disable_claude_code_skills=opencode_disable_claude_code_skills,
        opencode_disable_default_plugins=opencode_disable_default_plugins,
        opencode_permission_json=opencode_permission_json,
        pi_provider=pi_provider,
        pi_thinking=pi_thinking,
        pi_tools=pi_tools,
        pi_no_tools=pi_no_tools,
        pi_no_session=pi_no_session,
        pi_session_dir=pi_session_dir,
        pi_continue=pi_continue,
        pi_resume=pi_resume,
        pi_offline=pi_offline,
        custom_profile=custom_profile,
        config_profile=config_profile,
        config_file=config_file,
    )
    initial_runtime_config = runtime_context.runtime_config
    if (
        initial_runtime_config.timeout is not None
        and initial_runtime_config.timeout <= 0
    ):
        raise LaunchError("Timeout must be greater than zero.")
    for key in (
        "poll_interval_seconds",
        "terminate_grace_seconds",
        "kill_grace_seconds",
        "thread_join_timeout_seconds",
    ):
        value = getattr(initial_runtime_config, key, None)
        if value is not None and value <= 0:
            raise LaunchError(f"{key} must be greater than zero.")
    resolved_thread_max_chars = (
        DEFAULT_THREAD_MAX_CHARS if thread_max_chars is None else thread_max_chars
    )
    if resolved_thread_max_chars <= 0:
        raise LaunchError("thread_max_chars must be greater than zero.")

    run_cwd = _resolve_cwd(
        initial_runtime_config.cwd,
        declared_from=runtime_context.source_for("cwd"),
    )
    resolved_read_roots = _resolve_workspace_roots(run_cwd, read_roots)
    resolved_write_roots = _resolve_workspace_roots(run_cwd, write_roots)
    resolved_done_file = _resolve_done_file(
        run_cwd,
        initial_runtime_config.done_file,
        declared_from=runtime_context.source_for("done_file"),
    )
    resolved_prompt_template_file = _resolve_prompt_template_file(
        run_cwd,
        initial_runtime_config.prompt_template_file,
        declared_from=runtime_context.source_for("prompt_template_file"),
    )
    resolved_thread_file = (
        resolve_thread_path(thread_file, cwd=run_cwd)
        if thread_file is not None
        else None
    )
    _validate_done_file_path(resolved_done_file)
    templated_prompt = prompt
    if resolved_prompt_template_file is not None:
        template_text = read_prompt_template_file(resolved_prompt_template_file)
        templated_prompt = apply_prompt_template(prompt, template_text)
    merged_config = getattr(runtime_context, "merged_config", None)
    command_files = (
        discover_command_files(merged_config.layers)
        if merged_config is not None
        else {}
    )
    command_expansion = expand_slash_commands(
        templated_prompt,
        command_files=command_files,
    )
    runtime_context = _overlay_command_runtime_context(
        initial_context=runtime_context,
        command_expansion=command_expansion,
        harness=harness,
        model=model,
        agent_name=agent_name,
        variant=variant,
        session_mode=session_mode,
        disable_extensions=disable_extensions,
        cwd=cwd,
        timeout=timeout,
        done_file=done_file,
        prompt_template_file=prompt_template_file,
        poll_interval_seconds=poll_interval_seconds,
        terminate_grace_seconds=terminate_grace_seconds,
        kill_grace_seconds=kill_grace_seconds,
        thread_join_timeout_seconds=thread_join_timeout_seconds,
        capture_strategy=capture_strategy,
        max_stdout_bytes=max_stdout_bytes,
        max_stderr_bytes=max_stderr_bytes,
        max_combined_output_bytes=max_combined_output_bytes,
        collect_events=collect_events,
        env=env,
        title=title,
        codex_ephemeral=codex_ephemeral,
        codex_sandbox=codex_sandbox,
        codex_profile=codex_profile,
        codex_add_dirs=codex_add_dirs,
        codex_config_overrides=codex_config_overrides,
        codex_dangerously_bypass_approvals_and_sandbox=codex_dangerously_bypass_approvals_and_sandbox,
        copilot_permission_preset=copilot_permission_preset,
        copilot_add_dirs=copilot_add_dirs,
        copilot_allow_all_paths=copilot_allow_all_paths,
        copilot_allow_tools=copilot_allow_tools,
        copilot_deny_tools=copilot_deny_tools,
        copilot_allow_urls=copilot_allow_urls,
        copilot_deny_urls=copilot_deny_urls,
        copilot_allow_all_urls=copilot_allow_all_urls,
        copilot_continue=copilot_continue,
        copilot_resume=copilot_resume,
        opencode_auto_title=opencode_auto_title,
        opencode_title_prefix=opencode_title_prefix,
        opencode_disable_prune=opencode_disable_prune,
        opencode_disable_autocompact=opencode_disable_autocompact,
        opencode_disable_claude_code_skills=opencode_disable_claude_code_skills,
        opencode_disable_default_plugins=opencode_disable_default_plugins,
        opencode_permission_json=opencode_permission_json,
        pi_provider=pi_provider,
        pi_thinking=pi_thinking,
        pi_tools=pi_tools,
        pi_no_tools=pi_no_tools,
        pi_no_session=pi_no_session,
        pi_session_dir=pi_session_dir,
        pi_continue=pi_continue,
        pi_resume=pi_resume,
        pi_offline=pi_offline,
        custom_profile=custom_profile,
        config_profile=config_profile,
        config_file=config_file,
    )
    extensions = getattr(runtime_context, "extensions", HarnessExtensions())
    runtime_config = runtime_context.runtime_config
    selected_harness = runtime_config.harness
    if not selected_harness:
        raise LaunchError(
            "No harness configured. Pass --harness or set harness in "
            "~/.harnessbridge/config.toml."
        )

    harness_impl = get_harness(selected_harness)
    synthesized_harness_env = harness_impl.config_env(
        primary_config_root=runtime_context.primary_config_root
    )
    synthesized_provider_env = harness_impl.runtime_env(extensions=extensions)
    expanded_prompt = command_expansion.text
    thread_context = None
    thread_prompt = expanded_prompt
    if resolved_thread_file is not None:
        thread_context = load_thread_context(
            resolved_thread_file,
            max_chars=resolved_thread_max_chars,
        )
        expanded_prompt = build_thread_prompt(expanded_prompt, thread_context)
    final_prompt = harness_impl.inject_prompt_suffix(
        expanded_prompt,
        resolved_done_file,
    )
    resolved_session_title = harness_impl.resolve_session_title(
        prompt=prompt,
        prompt_hash=_prompt_hash(prompt),
        extensions=extensions,
    )
    capabilities = harness_impl.capabilities()
    structured_output = capabilities.supports_structured_output and (
        capabilities.default_structured_output or live_output
    )
    final_message_path = _prepare_final_message_path(harness_impl, structured_output)
    command = harness_impl.build_command(
        final_prompt,
        model=runtime_config.model,
        agent_name=runtime_config.agent_name,
        variant=runtime_config.variant,
        live_output=live_output,
        structured_output=structured_output,
        final_message_path=final_message_path,
        session_title=resolved_session_title,
        extensions=extensions,
        cwd=run_cwd,
    )
    return PreparedRun(
        runtime_config=runtime_config,
        session_ledger_config=runtime_context.session_ledger,
        harness_extensions=extensions,
        harness=harness_impl,
        run_cwd=run_cwd,
        resolved_done_file=resolved_done_file,
        resolved_prompt_template_file=resolved_prompt_template_file,
        final_prompt=final_prompt,
        session_title=resolved_session_title,
        structured_output=structured_output,
        final_message_path=final_message_path,
        command=command,
        command_display=shlex.join(command),
        resolved_config_files=tuple(
            str(path) for path in runtime_context.discovered_config_files
        ),
        resolved_primary_config_root=(
            str(runtime_context.primary_config_root)
            if runtime_context.primary_config_root is not None
            else None
        ),
        resolved_config_profile=runtime_context.merged_config.selected_profile,
        resolved_value_sources=dict(
            getattr(runtime_context, "resolved_value_sources", {})
        ),
        synthesized_harness_env=synthesized_harness_env,
        synthesized_provider_env=synthesized_provider_env,
        prompt_after_template=templated_prompt,
        prompt_after_command_expansion=thread_prompt,
        thread_file=resolved_thread_file,
        thread_exists=thread_context.exists if thread_context is not None else False,
        thread_original_chars=(
            thread_context.original_chars if thread_context is not None else None
        ),
        thread_context_chars=(
            thread_context.included_chars if thread_context is not None else None
        ),
        thread_context_truncated=(
            thread_context.was_truncated if thread_context is not None else False
        ),
        thread_prompt=thread_prompt,
        expanded_commands=command_expansion.invocations,
        resolved_read_roots=resolved_read_roots,
        resolved_write_roots=resolved_write_roots,
    )


def _overlay_command_runtime_context(
    *,
    initial_context: ResolvedRuntimeContext,
    command_expansion: ExpandedCommandsResult,
    harness: str | None,
    model: str | None,
    agent_name: str | None,
    variant: str | None,
    session_mode: SessionMode | None,
    disable_extensions: bool | None,
    cwd: str | None,
    timeout: float | None,
    done_file: str | None,
    prompt_template_file: str | None,
    poll_interval_seconds: float | None,
    terminate_grace_seconds: float | None,
    kill_grace_seconds: float | None,
    thread_join_timeout_seconds: float | None,
    capture_strategy: CaptureStrategy | None,
    max_stdout_bytes: int | None,
    max_stderr_bytes: int | None,
    max_combined_output_bytes: int | None,
    collect_events: bool | None,
    env: dict[str, str] | None,
    title: str | None,
    codex_ephemeral: bool | None,
    codex_sandbox: str | None,
    codex_profile: str | None,
    codex_add_dirs: tuple[str, ...] | None,
    codex_config_overrides: dict[str, str] | None,
    codex_dangerously_bypass_approvals_and_sandbox: bool | None,
    copilot_permission_preset: str | None,
    copilot_add_dirs: tuple[str, ...] | None,
    copilot_allow_all_paths: bool | None,
    copilot_allow_tools: tuple[str, ...] | None,
    copilot_deny_tools: tuple[str, ...] | None,
    copilot_allow_urls: tuple[str, ...] | None,
    copilot_deny_urls: tuple[str, ...] | None,
    copilot_allow_all_urls: bool | None,
    copilot_continue: bool | None,
    copilot_resume: str | None,
    opencode_auto_title: bool | None,
    opencode_title_prefix: str | None,
    opencode_disable_prune: bool | None,
    opencode_disable_autocompact: bool | None,
    opencode_disable_claude_code_skills: bool | None,
    opencode_disable_default_plugins: bool | None,
    opencode_permission_json: str | None,
    pi_provider: str | None,
    pi_thinking: str | None,
    pi_tools: tuple[str, ...] | None,
    custom_profile: str | None,
    pi_no_tools: bool | None,
    pi_no_session: bool | None,
    pi_session_dir: str | None,
    pi_continue: bool | None,
    pi_resume: str | None,
    pi_offline: bool | None,
    config_file: str | None,
    config_profile: str | None,
) -> ResolvedRuntimeContext:
    del cwd, timeout, done_file, prompt_template_file
    del poll_interval_seconds, terminate_grace_seconds, kill_grace_seconds
    del thread_join_timeout_seconds, capture_strategy, max_stdout_bytes
    del max_stderr_bytes, max_combined_output_bytes, collect_events, env
    runtime_config = initial_context.runtime_config
    overlay_explicit: dict[str, str] = {}
    command_sources: dict[str, ResolvedValueSource] = {}
    applied_runtime_overrides = command_expansion.applied_runtime_overrides
    for field_name, override in applied_runtime_overrides.items():
        current_value = getattr(runtime_config, field_name)
        if current_value is None:
            overlay_explicit[field_name] = override.value
            command_sources[field_name] = _command_value_source(override)
            continue
        if current_value != override.value:
            field_label = field_name.replace("_name", "")
            raise LaunchError(
                f"Command '/{override.command_name}' from "
                f"{_display_command_path(override.source_path)} requires "
                f"{field_label} {override.value!r}, but the resolved "
                f"{field_label} is {current_value!r}."
            )
    if not overlay_explicit:
        return initial_context
    overlay_context = resolve_runtime_context(
        harness=overlay_explicit.get("harness", harness),
        model=overlay_explicit.get("model", model),
        agent_name=overlay_explicit.get("agent_name", agent_name),
        variant=overlay_explicit.get("variant", variant),
        session_mode=runtime_config.session_mode,
        disable_extensions=runtime_config.disable_extensions,
        cwd=runtime_config.cwd,
        timeout=runtime_config.timeout,
        done_file=runtime_config.done_file,
        prompt_template_file=runtime_config.prompt_template_file,
        poll_interval_seconds=runtime_config.poll_interval_seconds,
        terminate_grace_seconds=runtime_config.terminate_grace_seconds,
        kill_grace_seconds=runtime_config.kill_grace_seconds,
        thread_join_timeout_seconds=runtime_config.thread_join_timeout_seconds,
        capture_strategy=runtime_config.capture_strategy,
        max_stdout_bytes=runtime_config.max_stdout_bytes,
        max_stderr_bytes=runtime_config.max_stderr_bytes,
        max_combined_output_bytes=runtime_config.max_combined_output_bytes,
        collect_events=runtime_config.collect_events,
        env=runtime_config.env,
        title=title,
        codex_ephemeral=codex_ephemeral,
        codex_sandbox=codex_sandbox,
        codex_profile=codex_profile,
        codex_add_dirs=codex_add_dirs,
        codex_config_overrides=codex_config_overrides,
        codex_dangerously_bypass_approvals_and_sandbox=codex_dangerously_bypass_approvals_and_sandbox,
        copilot_permission_preset=copilot_permission_preset,
        copilot_add_dirs=copilot_add_dirs,
        copilot_allow_all_paths=copilot_allow_all_paths,
        copilot_allow_tools=copilot_allow_tools,
        copilot_deny_tools=copilot_deny_tools,
        copilot_allow_urls=copilot_allow_urls,
        copilot_deny_urls=copilot_deny_urls,
        copilot_allow_all_urls=copilot_allow_all_urls,
        copilot_continue=copilot_continue,
        copilot_resume=copilot_resume,
        opencode_auto_title=opencode_auto_title,
        opencode_title_prefix=opencode_title_prefix,
        opencode_disable_prune=opencode_disable_prune,
        opencode_disable_autocompact=opencode_disable_autocompact,
        opencode_disable_claude_code_skills=opencode_disable_claude_code_skills,
        opencode_disable_default_plugins=opencode_disable_default_plugins,
        opencode_permission_json=opencode_permission_json,
        pi_provider=pi_provider,
        pi_thinking=pi_thinking,
        pi_tools=pi_tools,
        pi_no_tools=pi_no_tools,
        pi_no_session=pi_no_session,
        pi_session_dir=pi_session_dir,
        pi_continue=pi_continue,
        pi_resume=pi_resume,
        pi_offline=pi_offline,
        custom_profile=custom_profile,
        config_profile=config_profile,
        config_file=config_file,
    )
    overlay_runtime_config = overlay_context.runtime_config
    final_runtime_config = replace(
        runtime_config,
        harness=overlay_runtime_config.harness,
        model=overlay_runtime_config.model,
        agent_name=overlay_runtime_config.agent_name,
        variant=overlay_runtime_config.variant,
    )
    final_value_sources = dict(initial_context.resolved_value_sources)
    for key in ("harness", "model", "agent_name", "variant"):
        source = overlay_context.resolved_value_sources.get(key)
        if source is not None:
            final_value_sources[key] = source
    final_value_sources.update(command_sources)
    return ResolvedRuntimeContext(
        runtime_config=final_runtime_config,
        merged_config=initial_context.merged_config,
        resolved_value_sources=final_value_sources,
        extensions=overlay_context.extensions,
        session_ledger=initial_context.session_ledger,
    )


def _command_value_source(override: CommandRuntimeOverride) -> ResolvedValueSource:
    return ResolvedValueSource(
        origin="command",
        path=override.source_path,
        section=f"/{override.command_name}",
    )


def _prepared_value_sources(
    prepared: PreparedRun,
) -> dict[str, dict[str, str | None]]:
    return {
        key: payload
        for key, source in prepared.resolved_value_sources.items()
        if (payload := value_source_to_dict(source)) is not None
    }


def build_child_env(
    prepared: PreparedRun,
    *,
    inherited_env: Mapping[str, str] | None = None,
) -> dict[str, str]:
    source_env = dict(os.environ if inherited_env is None else inherited_env)
    policy = getattr(prepared.runtime_config, "env_policy", None) or "inherit"
    pass_env = set(getattr(prepared.runtime_config, "pass_env", ()) or ())
    if policy == "inherit":
        child_env = dict(source_env)
    elif policy in {"clean", "allowlist"}:
        child_env = {key: source_env[key] for key in pass_env if key in source_env}
    else:
        raise LaunchError(f"Unknown env_policy {policy!r}.")
    child_env.update(prepared.synthesized_harness_env)
    child_env.update(prepared.synthesized_provider_env)
    if prepared.runtime_config.env:
        child_env.update(prepared.runtime_config.env)
    for key in getattr(prepared.runtime_config, "unset_env", ()) or ():
        child_env.pop(key, None)
    return child_env


def build_env_overlay(prepared: PreparedRun) -> dict[str, str]:
    overlay: dict[str, str] = {}
    overlay.update(prepared.synthesized_harness_env)
    overlay.update(prepared.synthesized_provider_env)
    if prepared.runtime_config.env:
        overlay.update(prepared.runtime_config.env)
    for key in getattr(prepared.runtime_config, "unset_env", ()) or ():
        overlay.pop(key, None)
    return overlay


def _redact_env(env: Mapping[str, str]) -> tuple[dict[str, str], list[str]]:
    redacted: dict[str, str] = {}
    redacted_keys: list[str] = []
    secret_markers = ("KEY", "TOKEN", "SECRET", "PASSWORD")
    for key, value in env.items():
        if any(marker in key.upper() for marker in secret_markers):
            redacted[key] = "***"
            redacted_keys.append(key)
        else:
            redacted[key] = value
    return redacted, redacted_keys


def build_dry_run_payload(
    prepared: PreparedRun,
    *,
    original_prompt: str,
    inherited_env: Mapping[str, str] | None = None,
) -> dict[str, object]:
    provider_metadata_payload = prepared.harness.provider_metadata(
        extensions=prepared.harness_extensions
    )
    env_sources = {
        "harness_config_env": dict(sorted(prepared.synthesized_harness_env.items())),
        "provider_env": dict(sorted(prepared.synthesized_provider_env.items())),
        "runtime_env": dict(sorted((prepared.runtime_config.env or {}).items())),
    }
    overlay_raw = dict(sorted(build_env_overlay(prepared).items()))
    effective_raw = dict(
        sorted(build_child_env(prepared, inherited_env=inherited_env).items())
    )
    overlay, overlay_redacted_keys = _redact_env(overlay_raw)
    effective, effective_redacted_keys = _redact_env(effective_raw)
    return {
        "kind": "dry_run",
        "version": 1,
        "schema_version": 1,
        "summary": {
            "harness": prepared.runtime_config.harness or prepared.harness.name,
            "model": prepared.runtime_config.model,
            "agent_name": prepared.runtime_config.agent_name,
            "variant": prepared.runtime_config.variant,
            "session_mode": prepared.runtime_config.session_mode,
        },
        "prepared": {
            "run_cwd": prepared.run_cwd,
            "resolved_done_file": prepared.resolved_done_file,
            "resolved_prompt_template_file": prepared.resolved_prompt_template_file,
            "session_title": prepared.session_title,
            "structured_output": prepared.structured_output,
            "final_message_path": prepared.final_message_path,
            "read_roots": list(prepared.resolved_read_roots) or None,
            "write_roots": list(prepared.resolved_write_roots) or None,
        },
        "thread": (
            {
                "file": prepared.thread_file,
                "exists": prepared.thread_exists,
                "original_chars": prepared.thread_original_chars,
                "included_chars": prepared.thread_context_chars,
                "truncated": prepared.thread_context_truncated,
            }
            if prepared.thread_file is not None
            else None
        ),
        "config": {
            "selected_profile": prepared.resolved_config_profile,
            "discovered_config_files": list(prepared.resolved_config_files),
            "primary_config_root": prepared.resolved_primary_config_root,
            "value_sources": _prepared_value_sources(prepared),
            "session_ledger": asdict(prepared.session_ledger_config),
        },
        "harness": {
            "name": prepared.harness.name,
            "provider_settings": provider_settings_payload(
                prepared.runtime_config.harness,
                extensions=prepared.harness_extensions,
            ),
            "provider_metadata": provider_metadata_payload,
        },
        "command": {
            "argv": list(prepared.command),
            "display": prepared.command_display,
        },
        "environment": {
            "sources": env_sources,
            "overlay": overlay,
            "effective": effective,
            "policy": getattr(prepared.runtime_config, "env_policy", "inherit"),
            "pass_env": list(getattr(prepared.runtime_config, "pass_env", ())),
            "unset": list(getattr(prepared.runtime_config, "unset_env", ())),
            "redacted_keys": sorted(
                set(overlay_redacted_keys + effective_redacted_keys)
            ),
        },
        "prompt": {
            "original_text": original_prompt,
            "final_text": prepared.final_prompt,
            "hash": _prompt_hash(prepared.final_prompt),
            "preview": _prompt_preview(prepared.final_prompt),
            "original_chars": len(original_prompt),
            "final_chars": len(prepared.final_prompt),
            "templated": prepared.resolved_prompt_template_file is not None,
            "done_file_suffix_injected": prepared.resolved_done_file is not None,
        },
    }


def _display_command_path(path: Path | None) -> str:
    if path is None:
        return "<unknown>"
    return str(path)


def build_preview(
    prompt: str | None = None,
    *,
    harness: str | None = None,
    model: str | None = None,
    agent_name: str | None = None,
    variant: str | None = None,
    session_mode: SessionMode | None = None,
    disable_extensions: bool | None = None,
    config_file: str | None = None,
    config_profile: str | None = None,
    cwd: str | None = None,
    read_roots: tuple[str, ...] | None = None,
    write_roots: tuple[str, ...] | None = None,
    timeout: float | None = None,
    done_file: str | None = None,
    prompt_template_file: str | None = None,
    thread_file: str | None = None,
    thread_max_chars: int | None = None,
    poll_interval_seconds: float | None = None,
    terminate_grace_seconds: float | None = None,
    kill_grace_seconds: float | None = None,
    thread_join_timeout_seconds: float | None = None,
    capture_strategy: CaptureStrategy | None = None,
    max_stdout_bytes: int | None = None,
    max_stderr_bytes: int | None = None,
    max_combined_output_bytes: int | None = None,
    collect_events: bool | None = None,
    env: dict[str, str] | None = None,
    title: str | None = None,
    codex_ephemeral: bool | None = None,
    codex_sandbox: str | None = None,
    codex_profile: str | None = None,
    codex_add_dirs: tuple[str, ...] | None = None,
    codex_config_overrides: dict[str, str] | None = None,
    codex_dangerously_bypass_approvals_and_sandbox: bool | None = None,
    copilot_permission_preset: str | None = None,
    copilot_add_dirs: tuple[str, ...] | None = None,
    copilot_allow_all_paths: bool | None = None,
    copilot_allow_tools: tuple[str, ...] | None = None,
    copilot_deny_tools: tuple[str, ...] | None = None,
    copilot_allow_urls: tuple[str, ...] | None = None,
    copilot_deny_urls: tuple[str, ...] | None = None,
    copilot_allow_all_urls: bool | None = None,
    copilot_continue: bool | None = None,
    copilot_resume: str | None = None,
    opencode_auto_title: bool | None = None,
    opencode_title_prefix: str | None = None,
    opencode_disable_prune: bool | None = None,
    opencode_disable_autocompact: bool | None = None,
    opencode_disable_claude_code_skills: bool | None = None,
    opencode_disable_default_plugins: bool | None = None,
    opencode_permission_json: str | None = None,
    pi_provider: str | None = None,
    pi_thinking: str | None = None,
    pi_tools: tuple[str, ...] | None = None,
    pi_no_tools: bool | None = None,
    pi_no_session: bool | None = None,
    pi_session_dir: str | None = None,
    pi_continue: bool | None = None,
    pi_resume: str | None = None,
    pi_offline: bool | None = None,
    custom_profile: str | None = None,
    live_output: bool = False,
) -> PreviewResult:
    if not prompt or not prompt.strip():
        raise InvalidPromptError("Prompt must not be empty.")

    prepared = prepare_run(
        prompt=prompt,
        harness=harness,
        model=model,
        agent_name=agent_name,
        variant=variant,
        session_mode=session_mode,
        disable_extensions=disable_extensions,
        config_file=config_file,
        config_profile=config_profile,
        cwd=cwd,
        read_roots=read_roots,
        write_roots=write_roots,
        timeout=timeout,
        done_file=done_file,
        prompt_template_file=prompt_template_file,
        poll_interval_seconds=poll_interval_seconds,
        terminate_grace_seconds=terminate_grace_seconds,
        kill_grace_seconds=kill_grace_seconds,
        thread_join_timeout_seconds=thread_join_timeout_seconds,
        capture_strategy=capture_strategy,
        max_stdout_bytes=max_stdout_bytes,
        max_stderr_bytes=max_stderr_bytes,
        max_combined_output_bytes=max_combined_output_bytes,
        collect_events=collect_events,
        env=env,
        title=title,
        codex_ephemeral=codex_ephemeral,
        codex_sandbox=codex_sandbox,
        codex_profile=codex_profile,
        codex_add_dirs=codex_add_dirs,
        codex_config_overrides=codex_config_overrides,
        codex_dangerously_bypass_approvals_and_sandbox=codex_dangerously_bypass_approvals_and_sandbox,
        copilot_permission_preset=copilot_permission_preset,
        copilot_add_dirs=copilot_add_dirs,
        copilot_allow_all_paths=copilot_allow_all_paths,
        copilot_allow_tools=copilot_allow_tools,
        copilot_deny_tools=copilot_deny_tools,
        copilot_allow_urls=copilot_allow_urls,
        copilot_deny_urls=copilot_deny_urls,
        copilot_allow_all_urls=copilot_allow_all_urls,
        copilot_continue=copilot_continue,
        copilot_resume=copilot_resume,
        opencode_auto_title=opencode_auto_title,
        opencode_title_prefix=opencode_title_prefix,
        opencode_disable_prune=opencode_disable_prune,
        opencode_disable_autocompact=opencode_disable_autocompact,
        opencode_disable_claude_code_skills=opencode_disable_claude_code_skills,
        opencode_disable_default_plugins=opencode_disable_default_plugins,
        opencode_permission_json=opencode_permission_json,
        pi_provider=pi_provider,
        pi_thinking=pi_thinking,
        pi_tools=pi_tools,
        pi_no_tools=pi_no_tools,
        pi_no_session=pi_no_session,
        pi_session_dir=pi_session_dir,
        pi_continue=pi_continue,
        pi_resume=pi_resume,
        pi_offline=pi_offline,
        custom_profile=custom_profile,
        live_output=live_output,
    )
    return _preview_from_prepared(
        prepared,
        original_prompt=prompt,
        live_output=live_output,
    )


def _persist_copilot_session_metadata(
    *,
    selected_harness: str,
    prepared: PreparedRun,
    runtime_config: RuntimeConfig,
    run_cwd: str | None,
    started_at: datetime,
    finished_at: datetime,
    prompt_hash: str,
    resolved_session_id: str | None,
    resolved_session_title: str | None,
    registered_run_id: str | None,
) -> tuple[str | None, str | None]:
    return _persist_copilot_session_metadata_impl(
        selected_harness=selected_harness,
        prepared=prepared,
        runtime_config=runtime_config,
        run_cwd=run_cwd,
        started_at=started_at,
        finished_at=finished_at,
        prompt_hash=prompt_hash,
        resolved_session_id=resolved_session_id,
        resolved_session_title=resolved_session_title,
        registered_run_id=registered_run_id,
        default_copilot_home=_default_copilot_home,
        copilot_session_state_root=_copilot_session_state_root,
        newest_copilot_session_dir=_newest_copilot_session_dir,
        read_copilot_session_metadata=_read_copilot_session_metadata,
        write_copilot_session_metadata=_write_copilot_session_metadata,
        update_registered_run_metadata=_update_registered_run_metadata,
        logger=logger,
    )


def _cleanup_transient_session(
    *,
    selected_harness: str,
    session_mode: SessionMode,
    prepared: PreparedRun,
    resolved_session_id: str | None,
) -> SessionCleanup:
    return _cleanup_transient_session_impl(
        selected_harness=selected_harness,
        session_mode=session_mode,
        prepared=prepared,
        resolved_session_id=resolved_session_id,
        default_copilot_home=_default_copilot_home,
        delete_opencode_session=_delete_opencode_session,
        delete_copilot_session=_delete_copilot_session,
        logger=logger,
    )


def _done_file_is_ready(done_file: str) -> bool:
    return _runtime_done_file_is_ready(done_file)


def _stop_process_group(
    process: subprocess.Popen[str],
    *,
    terminate_grace_seconds: float,
    kill_grace_seconds: float,
) -> Literal["exit", "sigterm", "sigkill"]:
    return _runtime_stop_process_group(
        process,
        terminate_grace_seconds=terminate_grace_seconds,
        kill_grace_seconds=kill_grace_seconds,
    )


def _signal_process_group(pid: int, sig: signal.Signals) -> None:
    _runtime_signal_process_group(pid, sig)


def _should_unregister_run(
    process: subprocess.Popen[str] | None,
    stop_method: Literal["exit", "sigterm", "sigkill"] | None,
) -> bool:
    if process is None:
        return False
    if stop_method is not None:
        return True
    return process.poll() is not None


def _parent_death_preexec_fn() -> Callable[[], None] | None:
    return _parent_death_preexec_fn_impl()


def _interrupted_completion_method(
    reason: str,
    stop_method: Literal["exit", "sigterm", "sigkill"] | None,
) -> str:
    return _interrupted_completion_method_impl(reason, stop_method)


@contextmanager
def _install_active_run_signal_handlers() -> Iterator[None]:
    with _install_active_run_signal_handlers_impl(
        run_interrupted_cls=_RunInterrupted,
    ):
        yield


def _signal_reason(signum: int) -> str:
    return _signal_reason_impl(signum)


def _collect_execution_data(
    capture: RuntimeCapture | None,
    threads: list[threading.Thread],
    capture_output: bool,
    *,
    collect_events: bool,
    final_message_path: str | None,
    thread_join_timeout_seconds: float,
) -> CollectedExecutionData:
    return _runtime_collect_execution_data(
        capture,
        threads,
        capture_output,
        collect_events=collect_events,
        final_message_path=final_message_path,
        thread_join_timeout_seconds=thread_join_timeout_seconds,
        finalize_capture=_finalize_capture,
        read_final_message=_read_final_message,
    )


def _collect_execution_data_best_effort(
    capture: RuntimeCapture | None,
    threads: list[threading.Thread],
    capture_output: bool,
    *,
    collect_events: bool,
    final_message_path: str | None,
    thread_join_timeout_seconds: float,
) -> CollectedExecutionData:
    return _runtime_collect_execution_data_best_effort(
        capture,
        threads,
        capture_output,
        collect_events=collect_events,
        final_message_path=final_message_path,
        thread_join_timeout_seconds=thread_join_timeout_seconds,
        finalize_capture=_finalize_capture,
        read_final_message=_read_final_message,
    )


def _finalize_capture(
    capture: RuntimeCapture,
    threads: list[threading.Thread],
    capture_output: bool,
    *,
    thread_join_timeout_seconds: float,
) -> tuple[str | None, str | None]:
    for thread in threads:
        thread.join(timeout=thread_join_timeout_seconds)
    return capture.collected_output(capture_output)


def _read_final_message(final_message_path: str | None) -> str | None:
    if not final_message_path:
        return None
    path = Path(final_message_path)
    if not path.exists() or path.stat().st_size == 0:
        return None
    return path.read_text(encoding="utf-8")


def _stdin_fallback_command_for_launch_error(
    *,
    harness_name: str,
    command: list[str],
    prompt: str,
    launch_error: OSError,
    prompt_stdin: str | None,
) -> list[str] | None:
    return _launch_helpers.stdin_fallback_command_for_launch_error(
        harness_name=harness_name,
        command=command,
        prompt=prompt,
        launch_error=launch_error,
        prompt_stdin=prompt_stdin,
    )


def _format_stdin_write_error(
    *,
    harness_name: str,
    exc: OSError,
    process: subprocess.Popen[str],
) -> str:
    return _launch_helpers.format_stdin_write_error(
        harness_name=harness_name,
        exc=exc,
        process=process,
        stderr_tail_fn=_stderr_tail,
    )


def _stderr_tail(process: subprocess.Popen[str], *, max_chars: int = 800) -> str | None:
    return _launch_helpers.stderr_tail(process, max_chars=max_chars)


def _build_prepared_command(
    prepared: PreparedRun,
    *,
    live_output: bool,
) -> tuple[str | None, list[str]]:
    return _launch_helpers.build_prepared_command(prepared, live_output=live_output)


def _preview_from_prepared(
    prepared: PreparedRun,
    *,
    original_prompt: str,
    live_output: bool,
) -> PreviewResult:
    del live_output
    provider_metadata_payload = prepared.harness.provider_metadata(
        extensions=prepared.harness_extensions
    )
    return PreviewResult(
        harness_name=prepared.runtime_config.harness or prepared.harness.name,
        resolved_model=prepared.runtime_config.model,
        resolved_agent_name=prepared.runtime_config.agent_name,
        resolved_variant=prepared.runtime_config.variant,
        resolved_session_mode=prepared.runtime_config.session_mode,
        run_cwd=prepared.run_cwd,
        resolved_done_file=prepared.resolved_done_file,
        resolved_prompt_template_file=prepared.resolved_prompt_template_file,
        session_title=prepared.session_title,
        structured_output=prepared.structured_output,
        final_message_path=prepared.final_message_path,
        command=prepared.command,
        command_display=prepared.command_display,
        discovered_config_files=list(prepared.resolved_config_files),
        primary_config_root=prepared.resolved_primary_config_root,
        value_sources=_prepared_value_sources(prepared),
        harness_config_env=dict(prepared.synthesized_harness_env),
        provider_env=dict(prepared.synthesized_provider_env),
        env_keys_applied=_env_keys(
            prepared.runtime_config,
            synthesized_env=prepared.synthesized_harness_env,
            provider_env=prepared.synthesized_provider_env,
        ),
        provider_settings=provider_settings_payload(
            prepared.runtime_config.harness,
            extensions=prepared.harness_extensions,
        ),
        provider_metadata=provider_metadata_payload,
        harness_capabilities=prepared.harness.capabilities(),
        original_prompt=original_prompt,
        final_prompt=prepared.final_prompt,
        prompt_hash=_prompt_hash(prepared.final_prompt),
        prompt_preview=_prompt_preview(prepared.final_prompt),
        original_chars=len(original_prompt),
        final_chars=len(prepared.final_prompt),
        templated=prepared.resolved_prompt_template_file is not None,
        done_file_suffix_injected=prepared.resolved_done_file is not None,
        prompt_tokens_estimated=_estimate_prompt_tokens(prepared.final_prompt),
        prompt_after_template=prepared.prompt_after_template,
        prompt_after_command_expansion=prepared.prompt_after_command_expansion,
        expanded_commands=prepared.expanded_commands,
        read_roots=list(prepared.resolved_read_roots) or None,
        write_roots=list(prepared.resolved_write_roots) or None,
    )
