from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal, TypedDict, cast

import typer

from harnessbridge.cli.cli_artifacts import ArtifactDestinations
from harnessbridge.cli.cli_env import resolve_cli_env
from harnessbridge.models import CaptureStrategy, SessionMode
from harnessbridge.runtime.options import (
    execution_kwargs_from_run_options,
    prepare_kwargs_from_run_options,
    run_options_from_cli,
    runtime_kwargs_from_run_options,
)

OutputMode = Literal[
    "human",
    "json",
    "jsonl",
    "markdown",
    "raw",
    "final-message",
    "shell-command",
    "quiet",
]
OutputView = Literal["compact", "standard", "audit"]
VerbosityMode = Literal["compact", "normal", "verbose"]
LiveView = Literal["spinner", "events", "presentation"]
LiveStyle = Literal["plain", "rich"]


@dataclass(slots=True)
class CLIOptions:
    harness: str | None
    model: str | None
    agent_name: str | None
    variant: str | None
    session_mode: SessionMode | None
    disable_extensions: bool | None
    title: str | None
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
    config_profile: str | None
    config_file: Path | None
    cwd: Path | None
    read_roots: tuple[str, ...] | None
    write_roots: tuple[str, ...] | None
    timeout: float | None
    done_file: Path | None
    prompt_template_file: Path | None
    thread_file: Path | None
    thread_max_chars: int | None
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
    event_filter: tuple[str, ...]
    show_events: bool
    hide_stdout: bool
    env_items: tuple[str, ...]
    env_file: Path | None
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
    custom_profile: str | None = None

    @classmethod
    def empty(cls) -> CLIOptions:
        return cls(
            harness=None,
            model=None,
            agent_name=None,
            variant=None,
            session_mode=None,
            disable_extensions=None,
            title=None,
            codex_ephemeral=None,
            codex_sandbox=None,
            codex_profile=None,
            codex_add_dirs=None,
            codex_config_overrides=None,
            codex_dangerously_bypass_approvals_and_sandbox=None,
            copilot_permission_preset=None,
            copilot_add_dirs=None,
            copilot_allow_all_paths=None,
            copilot_allow_tools=None,
            copilot_deny_tools=None,
            copilot_allow_urls=None,
            copilot_deny_urls=None,
            copilot_allow_all_urls=None,
            copilot_continue=None,
            copilot_resume=None,
            opencode_auto_title=None,
            opencode_title_prefix=None,
            opencode_disable_prune=None,
            opencode_disable_autocompact=None,
            opencode_disable_claude_code_skills=None,
            opencode_disable_default_plugins=None,
            opencode_permission_json=None,
            pi_provider=None,
            pi_thinking=None,
            pi_tools=None,
            pi_no_tools=None,
            pi_no_session=None,
            pi_session_dir=None,
            pi_continue=None,
            pi_resume=None,
            pi_offline=None,
            custom_profile=None,
            config_profile=None,
            config_file=None,
            cwd=None,
            read_roots=None,
            write_roots=None,
            timeout=None,
            done_file=None,
            prompt_template_file=None,
            thread_file=None,
            thread_max_chars=None,
            artifact_dir=None,
            transcript_dir=None,
            stdout_transcript_path=None,
            stderr_transcript_path=None,
            event_transcript_path=None,
            result_file=None,
            save_final_message_path=None,
            markdown_report_path=None,
            capture_strategy=None,
            max_stdout_bytes=None,
            max_stderr_bytes=None,
            max_combined_output_bytes=None,
            collect_events=None,
            collect_usage=None,
            event_filter=(),
            show_events=False,
            hide_stdout=False,
            env_items=(),
            env_file=None,
            output_mode=None,
            view_mode=None,
            json_output=None,
            live_output=False,
            live_view=None,
            present_live=False,
            live_style="plain",
            live_max_steps=12,
            live_include_stdout=False,
            rich_output=None,
            verbosity="normal",
            run_output_command=False,
            yes=False,
        )

    @classmethod
    def from_callback(
        cls,
        *,
        harness: str | None,
        model: str | None,
        agent_name: str | None,
        variant: str | None,
        session_mode: SessionMode | None,
        disable_extensions: bool | None,
        title: str | None,
        codex_ephemeral: bool | None,
        copilot_permission_preset: str | None,
        copilot_add_dirs: list[str] | None,
        copilot_allow_all_paths: bool | None,
        copilot_allow_tools: list[str] | None,
        copilot_deny_tools: list[str] | None,
        copilot_allow_urls: list[str] | None,
        copilot_deny_urls: list[str] | None,
        copilot_allow_all_urls: bool | None,
        copilot_continue: bool | None,
        copilot_resume: str | None,
        opencode_auto_title: bool | None,
        opencode_title_prefix: str | None,
        opencode_disable_prune: bool | None,
        opencode_disable_autocompact: bool | None,
        opencode_disable_claude_code_skills: bool | None,
        codex_sandbox: str | None = None,
        codex_profile: str | None = None,
        codex_add_dirs: list[str] | None = None,
        codex_config_overrides: dict[str, str] | None = None,
        codex_dangerously_bypass_approvals_and_sandbox: bool | None = None,
        opencode_disable_default_plugins: bool | None,
        opencode_permission_json: str | None,
        pi_provider: str | None,
        pi_thinking: str | None,
        pi_tools: list[str] | None,
        pi_no_tools: bool | None,
        pi_no_session: bool | None,
        pi_session_dir: Path | None,
        pi_continue: bool | None,
        pi_resume: str | None,
        pi_offline: bool | None,
        config_profile: str | None = None,
        custom_profile: str | None = None,
        config_file: Path | None,
        cwd: Path | None,
        read_roots: list[str] | None,
        write_roots: list[str] | None,
        timeout: float | None,
        done_file: Path | None,
        prompt_template_file: Path | None,
        artifact_dir: Path | None,
        transcript_dir: Path | None,
        stdout_transcript_path: Path | None,
        stderr_transcript_path: Path | None,
        event_transcript_path: Path | None,
        result_file: Path | None,
        save_final_message_path: Path | None,
        markdown_report_path: Path | None,
        capture_strategy: CaptureStrategy | None,
        max_stdout_bytes: int | None,
        max_stderr_bytes: int | None,
        max_combined_output_bytes: int | None,
        collect_events: bool | None,
        collect_usage: bool | None,
        event_filter: str | None,
        show_events: bool,
        hide_stdout: bool,
        env_items: list[str] | None,
        env_file: Path | None,
        output_mode: OutputMode | None,
        view_mode: OutputView | None,
        json_output: bool | None,
        live_output: bool,
        live_view: LiveView | None,
        present_live: bool,
        live_style: LiveStyle,
        live_max_steps: int,
        live_include_stdout: bool,
        rich_output: bool | None,
        verbosity: VerbosityMode,
        run_output_command: bool,
        yes: bool,
        thread_file: Path | None = None,
        thread_max_chars: int | None = None,
    ) -> CLIOptions:
        resolved_live_view: LiveView | None = (
            "presentation" if present_live else live_view
        )
        return cls(
            harness=harness,
            model=model,
            agent_name=agent_name,
            variant=variant,
            session_mode=session_mode,
            disable_extensions=disable_extensions,
            title=title,
            codex_ephemeral=codex_ephemeral,
            copilot_permission_preset=copilot_permission_preset,
            copilot_add_dirs=tuple(copilot_add_dirs) if copilot_add_dirs else None,
            copilot_allow_all_paths=copilot_allow_all_paths,
            copilot_allow_tools=tuple(copilot_allow_tools)
            if copilot_allow_tools
            else None,
            copilot_deny_tools=tuple(copilot_deny_tools)
            if copilot_deny_tools
            else None,
            codex_sandbox=codex_sandbox,
            codex_profile=codex_profile,
            codex_add_dirs=tuple(codex_add_dirs) if codex_add_dirs else None,
            codex_config_overrides=codex_config_overrides,
            codex_dangerously_bypass_approvals_and_sandbox=codex_dangerously_bypass_approvals_and_sandbox,
            copilot_allow_urls=tuple(copilot_allow_urls)
            if copilot_allow_urls
            else None,
            copilot_deny_urls=tuple(copilot_deny_urls) if copilot_deny_urls else None,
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
            pi_tools=tuple(pi_tools) if pi_tools else None,
            pi_no_tools=pi_no_tools,
            pi_no_session=pi_no_session,
            pi_session_dir=_path_text(pi_session_dir),
            pi_continue=pi_continue,
            pi_resume=pi_resume,
            pi_offline=pi_offline,
            config_profile=config_profile,
            custom_profile=custom_profile,
            config_file=config_file,
            cwd=cwd,
            read_roots=tuple(read_roots) if read_roots else None,
            write_roots=tuple(write_roots) if write_roots else None,
            timeout=timeout,
            done_file=done_file,
            prompt_template_file=prompt_template_file,
            thread_file=thread_file,
            thread_max_chars=thread_max_chars,
            artifact_dir=artifact_dir,
            transcript_dir=transcript_dir,
            stdout_transcript_path=stdout_transcript_path,
            stderr_transcript_path=stderr_transcript_path,
            event_transcript_path=event_transcript_path,
            result_file=result_file,
            save_final_message_path=save_final_message_path,
            markdown_report_path=markdown_report_path,
            capture_strategy=capture_strategy,
            max_stdout_bytes=max_stdout_bytes,
            max_stderr_bytes=max_stderr_bytes,
            max_combined_output_bytes=max_combined_output_bytes,
            collect_events=collect_events,
            collect_usage=collect_usage,
            event_filter=parse_event_filter(event_filter),
            show_events=show_events,
            hide_stdout=hide_stdout,
            env_items=tuple(env_items or []),
            env_file=env_file,
            output_mode=output_mode,
            view_mode=view_mode,
            json_output=json_output,
            live_output=live_output or resolved_live_view is not None,
            live_view=resolved_live_view,
            present_live=present_live,
            live_style=live_style,
            live_max_steps=live_max_steps,
            live_include_stdout=live_include_stdout,
            rich_output=rich_output,
            verbosity=verbosity,
            run_output_command=run_output_command,
            yes=yes,
        )

    def runtime_kwargs(self, *, harness: str | None = None) -> _RuntimeKwargs:
        run_options = run_options_from_cli(
            self,
            harness=harness,
            collect_events=self.collect_events,
            collect_usage=self.collect_usage,
        )
        return cast(
            _RuntimeKwargs,
            runtime_kwargs_from_run_options(run_options),
        )

    def execution_kwargs(
        self,
        *,
        harness: str | None = None,
        artifacts: ArtifactDestinations,
    ) -> _ExecutionKwargs:
        run_options = run_options_from_cli(
            self,
            harness=harness,
            collect_events=effective_collect_events(self),
            collect_usage=self.collect_usage,
        )
        return cast(
            _ExecutionKwargs,
            execution_kwargs_from_run_options(run_options, artifacts=artifacts),
        )

    def prepare_kwargs(self, *, harness: str | None = None) -> _PrepareKwargs:
        run_options = run_options_from_cli(
            self,
            harness=harness,
            collect_events=effective_collect_events(self),
            collect_usage=self.collect_usage,
        )
        return cast(_PrepareKwargs, prepare_kwargs_from_run_options(run_options))

    def cli_env(self) -> dict[str, str] | None:
        return resolve_cli_env(env_file=self.env_file, env_items=self.env_items)

    def _common_kwargs(
        self,
        *,
        harness: str | None,
        collect_events: bool | None,
        collect_usage: bool | None,
    ) -> _CommonKwargs:
        return {
            "harness": harness if harness is not None else self.harness,
            "model": self.model,
            "agent_name": self.agent_name,
            "variant": self.variant,
            "session_mode": self.session_mode,
            "disable_extensions": self.disable_extensions,
            "title": self.title,
            "codex_ephemeral": self.codex_ephemeral,
            "copilot_permission_preset": self.copilot_permission_preset,
            "copilot_add_dirs": self.copilot_add_dirs,
            "copilot_allow_all_paths": self.copilot_allow_all_paths,
            "copilot_allow_tools": self.copilot_allow_tools,
            "copilot_deny_tools": self.copilot_deny_tools,
            "codex_sandbox": self.codex_sandbox,
            "codex_profile": self.codex_profile,
            "codex_add_dirs": self.codex_add_dirs,
            "codex_config_overrides": self.codex_config_overrides,
            "codex_dangerously_bypass_approvals_and_sandbox": (
                self.codex_dangerously_bypass_approvals_and_sandbox
            ),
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
            "opencode_disable_default_plugins": self.opencode_disable_default_plugins,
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
            "config_profile": self.config_profile,
            "config_file": _path_text(self.config_file),
            "cwd": _path_text(self.cwd),
            "read_roots": self.read_roots,
            "write_roots": self.write_roots,
            "timeout": self.timeout,
            "done_file": _path_text(self.done_file),
            "prompt_template_file": _path_text(self.prompt_template_file),
            "thread_file": _path_text(self.thread_file),
            "thread_max_chars": self.thread_max_chars,
            "capture_strategy": self.capture_strategy,
            "max_stdout_bytes": self.max_stdout_bytes,
            "max_stderr_bytes": self.max_stderr_bytes,
            "max_combined_output_bytes": self.max_combined_output_bytes,
            "collect_events": collect_events,
            "collect_usage": collect_usage,
            "env": cli_env(self),
        }


class _CommonKwargs(TypedDict):
    harness: str | None
    model: str | None
    agent_name: str | None
    variant: str | None
    session_mode: SessionMode | None
    disable_extensions: bool | None
    title: str | None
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
    config_profile: str | None
    config_file: str | None
    cwd: str | None
    read_roots: tuple[str, ...] | None
    write_roots: tuple[str, ...] | None
    timeout: float | None
    done_file: str | None
    prompt_template_file: str | None
    thread_file: str | None
    thread_max_chars: int | None
    capture_strategy: CaptureStrategy | None
    max_stdout_bytes: int | None
    max_stderr_bytes: int | None
    max_combined_output_bytes: int | None
    collect_events: bool | None
    collect_usage: bool | None
    env: dict[str, str] | None


class _RuntimeKwargs(_CommonKwargs):
    json_output: bool | None


class _ExecutionKwargs(_CommonKwargs):
    stdout_transcript_path: str | None
    stderr_transcript_path: str | None
    event_transcript_path: str | None


class _PrepareKwargs(_CommonKwargs):
    pass


def options_from_context(ctx: typer.Context) -> CLIOptions:
    options = ctx.obj
    if isinstance(options, CLIOptions):
        return options
    return CLIOptions.empty()


def requested_output_mode(options: CLIOptions) -> OutputMode:
    if options.output_mode is not None:
        return options.output_mode
    if options.json_output:
        return "json"
    return "human"


def resolve_output_mode(
    options: CLIOptions,
    runtime_json_output: bool | None,
) -> OutputMode:
    if options.output_mode is not None:
        return options.output_mode
    if runtime_json_output:
        return "json"
    return "human"


def parse_event_filter(raw_value: str | None) -> tuple[str, ...]:
    if raw_value is None:
        return ()
    return tuple(part.strip() for part in raw_value.split(",") if part.strip())


def event_filter_set(options: CLIOptions) -> frozenset[str] | None:
    if not options.event_filter:
        return None
    return frozenset(options.event_filter)


def effective_collect_events(options: CLIOptions) -> bool | None:
    if effective_show_events(options):
        return True
    return options.collect_events


def effective_show_events(options: CLIOptions) -> bool:
    if options.show_events:
        return True
    return options.view_mode == "audit"


def effective_verbosity(options: CLIOptions) -> VerbosityMode:
    if options.view_mode == "compact":
        return "compact"
    if options.view_mode == "audit":
        return "verbose"
    if options.view_mode == "standard":
        return "normal"
    return options.verbosity


def effective_live_view(options: CLIOptions) -> LiveView:
    if options.live_view is not None:
        return options.live_view
    return "spinner"


def cli_env(options: CLIOptions) -> dict[str, str] | None:
    return options.cli_env()


def json_requested(options: CLIOptions) -> bool:
    return requested_output_mode(options) == "json"


def path_text(path: Path | None) -> str | None:
    return _path_text(path)


def _path_text(path: Path | None) -> str | None:
    if path is None:
        return None
    return str(path)


_UNSET: object = object()


def merge_cli_options(base: CLIOptions, **overrides: object) -> CLIOptions:
    """Override base CLIOptions with non-None, non-_UNSET values.

    Handles explicit ``False`` correctly: only ``None`` and ``_UNSET``
    are treated as "not provided".
    """
    values: dict[str, object] = {
        key: value
        for key, value in overrides.items()
        if value is not _UNSET and value is not None
    }
    # ``replace`` accepts field names matching dataclass fields.
    return replace(base, **values)  # type: ignore[arg-type]
