from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from harnessbridge.models import CaptureStrategy, SessionMode

if TYPE_CHECKING:
    from harnessbridge.cli.cli_artifacts import ArtifactDestinations
    from harnessbridge.cli.cli_options import CLIOptions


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
    collect_usage: bool | None


@dataclass(slots=True, frozen=True)
class ProviderRunOptions:
    codex_ephemeral: bool | None
    codex_sandbox: str | None
    codex_profile: str | None
    codex_add_dirs: tuple[str, ...] | None
    codex_config_overrides: dict[str, str] | None
    codex_dangerously_bypass_approvals_and_sandbox: bool | None
    copilot_permission_preset: str | None
    copilot_add_dirs: tuple[str, ...] | None
    copilot_allow_all_paths: bool | None
    copilot_allow_tools: tuple[str, ...] | None
    copilot_deny_tools: tuple[str, ...] | None
    copilot_allow_urls: tuple[str, ...] | None
    copilot_deny_urls: tuple[str, ...] | None
    copilot_allow_all_urls: bool | None
    copilot_continue: bool | None
    copilot_resume: str | None
    opencode_auto_title: bool | None
    opencode_title_prefix: str | None
    opencode_disable_prune: bool | None
    opencode_disable_autocompact: bool | None
    opencode_disable_claude_code_skills: bool | None
    opencode_disable_default_plugins: bool | None
    opencode_permission_json: str | None
    pi_provider: str | None
    pi_thinking: str | None
    pi_tools: tuple[str, ...] | None
    pi_no_tools: bool | None
    pi_no_session: bool | None
    pi_session_dir: str | None
    pi_continue: bool | None
    pi_resume: str | None
    pi_offline: bool | None
    custom_profile: str | None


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
    collect_usage: bool | None = None,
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
            collect_usage=collect_usage,
        ),
        provider=ProviderRunOptions(
            codex_ephemeral=options.codex_ephemeral,
            codex_sandbox=options.codex_sandbox,
            codex_profile=options.codex_profile,
            codex_add_dirs=options.codex_add_dirs,
            codex_config_overrides=options.codex_config_overrides,
            codex_dangerously_bypass_approvals_and_sandbox=(
                options.codex_dangerously_bypass_approvals_and_sandbox
            ),
            copilot_permission_preset=options.copilot_permission_preset,
            copilot_add_dirs=options.copilot_add_dirs,
            copilot_allow_all_paths=options.copilot_allow_all_paths,
            copilot_allow_tools=options.copilot_allow_tools,
            copilot_deny_tools=options.copilot_deny_tools,
            copilot_allow_urls=options.copilot_allow_urls,
            copilot_deny_urls=options.copilot_deny_urls,
            copilot_allow_all_urls=options.copilot_allow_all_urls,
            copilot_continue=options.copilot_continue,
            copilot_resume=options.copilot_resume,
            opencode_auto_title=options.opencode_auto_title,
            opencode_title_prefix=options.opencode_title_prefix,
            opencode_disable_prune=options.opencode_disable_prune,
            opencode_disable_autocompact=options.opencode_disable_autocompact,
            opencode_disable_claude_code_skills=options.opencode_disable_claude_code_skills,
            opencode_disable_default_plugins=options.opencode_disable_default_plugins,
            opencode_permission_json=options.opencode_permission_json,
            pi_provider=options.pi_provider,
            pi_thinking=options.pi_thinking,
            pi_tools=options.pi_tools,
            pi_no_tools=options.pi_no_tools,
            pi_no_session=options.pi_no_session,
            pi_session_dir=options.pi_session_dir,
            pi_continue=options.pi_continue,
            pi_resume=options.pi_resume,
            pi_offline=options.pi_offline,
            custom_profile=options.custom_profile,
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
    _prov = options.provider
    _no_default_plugins = _prov.opencode_disable_default_plugins
    _no_claude_skills = _prov.opencode_disable_claude_code_skills
    return {
        "harness": options.selection.harness,
        "model": options.selection.model,
        "agent_name": options.selection.agent_name,
        "variant": options.selection.variant,
        "session_mode": options.selection.session_mode,
        "disable_extensions": options.selection.disable_extensions,
        "title": options.selection.title,
        "codex_ephemeral": options.provider.codex_ephemeral,
        "codex_sandbox": options.provider.codex_sandbox,
        "codex_profile": options.provider.codex_profile,
        "codex_add_dirs": options.provider.codex_add_dirs,
        "codex_config_overrides": options.provider.codex_config_overrides,
        "codex_dangerously_bypass_approvals_and_sandbox": (
            options.provider.codex_dangerously_bypass_approvals_and_sandbox
        ),
        "copilot_permission_preset": options.provider.copilot_permission_preset,
        "copilot_add_dirs": options.provider.copilot_add_dirs,
        "copilot_allow_all_paths": options.provider.copilot_allow_all_paths,
        "copilot_allow_tools": options.provider.copilot_allow_tools,
        "copilot_deny_tools": options.provider.copilot_deny_tools,
        "copilot_allow_urls": options.provider.copilot_allow_urls,
        "copilot_deny_urls": options.provider.copilot_deny_urls,
        "copilot_allow_all_urls": options.provider.copilot_allow_all_urls,
        "copilot_continue": options.provider.copilot_continue,
        "copilot_resume": options.provider.copilot_resume,
        "opencode_auto_title": options.provider.opencode_auto_title,
        "opencode_title_prefix": options.provider.opencode_title_prefix,
        "opencode_disable_prune": options.provider.opencode_disable_prune,
        "opencode_disable_autocompact": options.provider.opencode_disable_autocompact,
        "opencode_disable_claude_code_skills": _no_claude_skills,
        "opencode_disable_default_plugins": _no_default_plugins,
        "opencode_permission_json": options.provider.opencode_permission_json,
        "pi_provider": options.provider.pi_provider,
        "pi_thinking": options.provider.pi_thinking,
        "pi_tools": options.provider.pi_tools,
        "pi_no_tools": options.provider.pi_no_tools,
        "pi_no_session": options.provider.pi_no_session,
        "pi_session_dir": options.provider.pi_session_dir,
        "pi_continue": options.provider.pi_continue,
        "pi_resume": options.provider.pi_resume,
        "pi_offline": options.provider.pi_offline,
        "custom_profile": options.provider.custom_profile,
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
        "collect_usage": options.capture.collect_usage,
        "env": options.process.env,
    }


def _as_text(path: object) -> str | None:
    if path is None:
        return None
    return str(path)
