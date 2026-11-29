from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from harnessbridge.models import CaptureStrategy, SessionMode

ArtifactDestinations = Any
CLIOptions = Any


@dataclass(slots=True, frozen=True)
class RunSelectionOptions:
    harness: str | None
    model: str | None
    agent_name: str | None
    variant: str | None
    session_mode: SessionMode | None
    disable_extensions: bool | None
    title: str | None


@dataclass(slots=True, frozen=True)
class ProcessOptions:
    config_file: str | None
    config_profile: str | None
    cwd: str | None
    read_roots: tuple[str, ...] | None
    write_roots: tuple[str, ...] | None
    timeout: float | None
    done_file: str | None
    prompt_template_file: str | None
    thread_file: str | None
    thread_max_chars: int | None
    env: dict[str, str] | None


@dataclass(slots=True, frozen=True)
class CaptureOptions:
    capture_strategy: CaptureStrategy | None
    max_stdout_bytes: int | None
    max_stderr_bytes: int | None
    max_combined_output_bytes: int | None
    collect_events: bool | None


@dataclass(slots=True, frozen=True)
class ProviderRunOptions:
    provider_options: dict[str, Any]


@dataclass(slots=True, frozen=True)
class RunOptions:
    selection: RunSelectionOptions
    process: ProcessOptions
    capture: CaptureOptions
    provider: ProviderRunOptions
    json_output: bool | None


def run_options_from_cli(
    options: CLIOptions,
    *,
    harness: str | None = None,
    collect_events: bool | None = None,
    provider_options: dict[str, Any] | None = None,
) -> RunOptions:
    return RunOptions(
        selection=RunSelectionOptions(
            harness=harness if harness is not None else options.harness,
            model=options.model,
            agent_name=options.agent_name,
            variant=options.variant,
            session_mode=options.session_mode,
            disable_extensions=options.disable_extensions,
            title=options.title,
        ),
        process=ProcessOptions(
            config_file=_as_text(options.config_file),
            config_profile=options.config_profile,
            cwd=_as_text(options.cwd),
            read_roots=options.read_roots,
            write_roots=options.write_roots,
            timeout=options.timeout,
            done_file=_as_text(options.done_file),
            prompt_template_file=_as_text(options.prompt_template_file),
            thread_file=_as_text(options.thread_file),
            thread_max_chars=options.thread_max_chars,
            env=options.cli_env(),
        ),
        capture=CaptureOptions(
            capture_strategy=options.capture_strategy,
            max_stdout_bytes=options.max_stdout_bytes,
            max_stderr_bytes=options.max_stderr_bytes,
            max_combined_output_bytes=options.max_combined_output_bytes,
            collect_events=collect_events,
        ),
        provider=ProviderRunOptions(
            provider_options=dict(
                options.provider_options
                if provider_options is None
                else provider_options
            )
        ),
        json_output=options.json_output,
    )


def runtime_kwargs_from_run_options(options: RunOptions) -> dict[str, Any]:
    payload = _common_kwargs_from_run_options(options)
    payload["json_output"] = options.json_output
    return payload


def prepare_kwargs_from_run_options(options: RunOptions) -> dict[str, Any]:
    return _common_kwargs_from_run_options(options)


def execution_kwargs_from_run_options(
    options: RunOptions,
    *,
    artifacts: ArtifactDestinations,
) -> dict[str, Any]:
    payload = _common_kwargs_from_run_options(options)
    payload["stdout_transcript_path"] = artifacts.stdout_transcript_path
    payload["stderr_transcript_path"] = artifacts.stderr_transcript_path
    payload["event_transcript_path"] = artifacts.event_transcript_path
    return payload


def _common_kwargs_from_run_options(options: RunOptions) -> dict[str, Any]:
    return {
        "harness": options.selection.harness,
        "model": options.selection.model,
        "agent_name": options.selection.agent_name,
        "variant": options.selection.variant,
        "session_mode": options.selection.session_mode,
        "disable_extensions": options.selection.disable_extensions,
        "title": options.selection.title,
        "provider_options": options.provider.provider_options,
        "config_file": options.process.config_file,
        "config_profile": options.process.config_profile,
        "cwd": options.process.cwd,
        "read_roots": options.process.read_roots,
        "write_roots": options.process.write_roots,
        "timeout": options.process.timeout,
        "done_file": options.process.done_file,
        "prompt_template_file": options.process.prompt_template_file,
        "thread_file": options.process.thread_file,
        "thread_max_chars": options.process.thread_max_chars,
        "capture_strategy": options.capture.capture_strategy,
        "max_stdout_bytes": options.capture.max_stdout_bytes,
        "max_stderr_bytes": options.capture.max_stderr_bytes,
        "max_combined_output_bytes": options.capture.max_combined_output_bytes,
        "collect_events": options.capture.collect_events,
        "env": options.process.env,
    }


def _as_text(path: object) -> str | None:
    if path is None:
        return None
    return str(path)
