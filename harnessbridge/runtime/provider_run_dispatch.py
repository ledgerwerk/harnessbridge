from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from harnessbridge.cli.cli_options import (
    CLIOptions,
    LiveStyle,
    LiveView,
    OutputMode,
    OutputView,
    VerbosityMode,
    merge_cli_options,
)
from harnessbridge.models import CaptureStrategy, SessionMode


@dataclass(slots=True, frozen=True)
class CommonRunCliValues:
    model: str | None
    agent_name: str | None
    variant: str | None
    session_mode: SessionMode | None
    disable_extensions: bool | None
    title: str | None
    config_profile: str | None
    cwd: Path | None
    timeout: float | None
    done_file: Path | None
    prompt_template_file: Path | None
    thread_file: Path | None
    thread_max_chars: int | None
    read_roots: list[str] | None
    write_roots: list[str] | None
    env_items: list[str] | None
    env_file: Path | None
    artifact_dir: Path | None
    transcript_dir: Path | None
    stdout_transcript_path: Path | None
    stderr_transcript_path: Path | None
    event_transcript_path: Path | None
    result_file: Path | None
    save_final_message_path: Path | None
    markdown_report_path: Path | None
    capture_strategy: CaptureStrategy | None
    max_stdout_bytes: int | None
    max_stderr_bytes: int | None
    max_combined_output_bytes: int | None
    collect_events: bool | None
    collect_usage: bool | None
    event_filter: str | None
    show_events: bool
    hide_stdout: bool
    output_mode: OutputMode | None
    view_mode: OutputView | None
    json_output: bool | None
    live_output: bool
    live_view: LiveView | None
    present_live: bool
    live_style: LiveStyle
    live_max_steps: int
    live_include_stdout: bool
    rich_output: bool | None
    verbosity: VerbosityMode
    run_output_command: bool
    yes: bool
    dry_run: bool


@dataclass(slots=True, frozen=True)
class CodexRunCliValues:
    codex_ephemeral: bool | None
    codex_sandbox: str | None = None
    codex_profile: str | None = None
    codex_add_dirs: list[str] | None = None
    codex_config_overrides: dict[str, str] | None = None
    codex_dangerously_bypass_approvals_and_sandbox: bool | None = None


@dataclass(slots=True, frozen=True)
class CopilotRunCliValues:
    permission_preset: str | None
    add_dirs: list[str] | None
    allow_all_paths: bool | None
    allow_tools: list[str] | None
    deny_tools: list[str] | None
    allow_urls: list[str] | None
    deny_urls: list[str] | None
    allow_all_urls: bool | None
    continue_last: bool | None
    resume: str | None


@dataclass(slots=True, frozen=True)
class OpenCodeRunCliValues:
    auto_title: bool | None
    title_prefix: str | None
    disable_prune: bool | None
    disable_autocompact: bool | None
    disable_claude_code_skills: bool | None
    disable_default_plugins: bool | None
    permission_json: str | None


@dataclass(slots=True, frozen=True)
class PiRunCliValues:
    provider: str | None
    thinking: str | None
    tools: list[str] | None
    no_tools: bool | None
    no_session: bool | None
    session_dir: str | None
    continue_last: bool | None
    resume: str | None
    offline: bool | None

@dataclass(slots=True, frozen=True)
class CustomRunCliValues:
    profile: str | None

ProviderRunCliValues = (
    CodexRunCliValues
    | CopilotRunCliValues
    | CustomRunCliValues
    | OpenCodeRunCliValues
    | PiRunCliValues
)


def merge_common_run_cli_values(
    base: CLIOptions,
    *,
    harness: str,
    values: CommonRunCliValues,
) -> CLIOptions:
    return merge_cli_options(
        base,
        harness=harness,
        model=values.model,
        agent_name=values.agent_name,
        variant=values.variant,
        session_mode=values.session_mode,
        disable_extensions=values.disable_extensions,
        title=values.title,
        config_profile=values.config_profile,
        cwd=values.cwd,
        timeout=values.timeout,
        done_file=values.done_file,
        prompt_template_file=values.prompt_template_file,
        thread_file=values.thread_file,
        thread_max_chars=values.thread_max_chars,
        read_roots=values.read_roots,
        write_roots=values.write_roots,
        env_items=values.env_items,
        env_file=values.env_file,
        artifact_dir=values.artifact_dir,
        transcript_dir=values.transcript_dir,
        stdout_transcript_path=values.stdout_transcript_path,
        stderr_transcript_path=values.stderr_transcript_path,
        event_transcript_path=values.event_transcript_path,
        result_file=values.result_file,
        save_final_message_path=values.save_final_message_path,
        markdown_report_path=values.markdown_report_path,
        capture_strategy=values.capture_strategy,
        max_stdout_bytes=values.max_stdout_bytes,
        max_stderr_bytes=values.max_stderr_bytes,
        max_combined_output_bytes=values.max_combined_output_bytes,
        collect_events=values.collect_events,
        collect_usage=values.collect_usage,
        event_filter=values.event_filter,
        show_events=values.show_events,
        hide_stdout=values.hide_stdout,
        output_mode=values.output_mode,
        view_mode=values.view_mode,
        json_output=values.json_output,
        live_output=values.live_output,
        live_view=values.live_view,
        present_live=values.present_live,
        live_style=values.live_style,
        live_max_steps=values.live_max_steps,
        live_include_stdout=values.live_include_stdout,
        rich_output=values.rich_output,
        verbosity=values.verbosity,
        run_output_command=values.run_output_command,
        yes=values.yes,
    )


def merge_provider_cli_values(
    options: CLIOptions,
    provider_values: ProviderRunCliValues | None,
) -> CLIOptions:
    if provider_values is None:
        return options
    if isinstance(provider_values, CodexRunCliValues):
        return merge_cli_options(
            options,
            codex_ephemeral=provider_values.codex_ephemeral,
            codex_sandbox=provider_values.codex_sandbox,
            codex_profile=provider_values.codex_profile,
            codex_add_dirs=provider_values.codex_add_dirs,
            codex_config_overrides=provider_values.codex_config_overrides,
            codex_dangerously_bypass_approvals_and_sandbox=(
                provider_values.codex_dangerously_bypass_approvals_and_sandbox
            ),
        )
    if isinstance(provider_values, CopilotRunCliValues):
        return merge_cli_options(
            options,
            copilot_permission_preset=provider_values.permission_preset,
            copilot_add_dirs=provider_values.add_dirs,
            copilot_allow_all_paths=provider_values.allow_all_paths,
            copilot_allow_tools=provider_values.allow_tools,
            copilot_deny_tools=provider_values.deny_tools,
            copilot_allow_urls=provider_values.allow_urls,
            copilot_deny_urls=provider_values.deny_urls,
            copilot_allow_all_urls=provider_values.allow_all_urls,
            copilot_continue=provider_values.continue_last,
            copilot_resume=provider_values.resume,
        )
    if isinstance(provider_values, OpenCodeRunCliValues):
        return merge_cli_options(
            options,
            opencode_auto_title=provider_values.auto_title,
            opencode_title_prefix=provider_values.title_prefix,
            opencode_disable_prune=provider_values.disable_prune,
            opencode_disable_autocompact=provider_values.disable_autocompact,
            opencode_disable_claude_code_skills=provider_values.disable_claude_code_skills,
            opencode_disable_default_plugins=provider_values.disable_default_plugins,
            opencode_permission_json=provider_values.permission_json,
        )
    if isinstance(provider_values, CustomRunCliValues):
        return merge_cli_options(
            options,
            custom_profile=provider_values.profile,
        )
    return merge_cli_options(
        options,
        pi_provider=provider_values.provider,
        pi_thinking=provider_values.thinking,
        pi_tools=provider_values.tools,
        pi_no_tools=provider_values.no_tools,
        pi_no_session=provider_values.no_session,
        pi_session_dir=provider_values.session_dir,
        pi_continue=provider_values.continue_last,
        pi_resume=provider_values.resume,
        pi_offline=provider_values.offline,
    )


def dispatch_provider_run(
    *,
    base: CLIOptions,
    prompt: str | None,
    harness: str,
    common: CommonRunCliValues,
    provider: ProviderRunCliValues | None,
    run_prompt_with_options: Callable[..., None],
    dry_run_with_options: Callable[..., None],
) -> None:
    prompt_text = sys.stdin.read() if prompt is None else prompt
    options = merge_common_run_cli_values(base, harness=harness, values=common)
    options = merge_provider_cli_values(options, provider)
    if common.dry_run:
        dry_run_with_options(options, prompt_text=prompt_text, harness=harness)
        return
    run_prompt_with_options(options, prompt_text=prompt_text, harness=harness)
