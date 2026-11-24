from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Annotated, Any, cast

import typer

from harnessbridge.adapters.copilot_sessions import (
    delete_session as _delete_copilot_session,
)
from harnessbridge.adapters.copilot_sessions import (
    list_sessions as _list_copilot_sessions,
)
from harnessbridge.adapters.copilot_sessions import (
    session_matches_prefix as _copilot_session_matches_prefix,
)
from harnessbridge.adapters.opencode_sessions import (
    delete_session as _delete_opencode_session,
)
from harnessbridge.adapters.opencode_sessions import (
    list_sessions as _list_opencode_sessions,
)
from harnessbridge.adapters.opencode_sessions import (
    session_matches_prefix as _opencode_session_matches_prefix,
)
from harnessbridge.cli.cli_config import config_app
from harnessbridge.cli.cli_env import resolve_cli_env
from harnessbridge.cli.cli_options import (
    CLIOptions,
    LiveStyle,
    LiveView,
    OutputMode,
    OutputView,
    VerbosityMode,
)
from harnessbridge.cli.cli_options import (
    json_requested as _json_requested,
)
from harnessbridge.cli.cli_options import (
    options_from_context as _options_from_context,
)
from harnessbridge.cli.cli_param_defs import (
    AgentOpt,
    ArtifactDirOpt,
    CaptureStrategyOpt,
    CodeProfileOpt,
    CodexAddDirsOpt,
    CodexConfigOverridesOpt,
    CodexDangerouslyBypassOpt,
    CodexProfileOpt,
    CodexSandboxOpt,
    CollectEventsOpt,
    ConfigProfileOpt,
    CustomProfileOpt,
    CwdOpt,
    DisableExtensionsOpt,
    DoneFileOpt,
    DryRunOpt,
    EnvFileOpt,
    EnvOpt,
    EventFilterOpt,
    EventTranscriptOpt,
    HarnessOpt,
    HideStdoutOpt,
    JsonOutputOpt,
    LiveIncludeStdoutOpt,
    LiveMaxStepsOpt,
    LiveOutputOpt,
    LiveStyleOpt,
    LiveViewOpt,
    MarkdownReportOpt,
    MaxCombinedOutputBytesOpt,
    MaxStderrBytesOpt,
    MaxStdoutBytesOpt,
    ModelOpt,
    OutputModeOpt,
    PiContinueOpt,
    PiNoToolsOpt,
    PiOfflineOpt,
    PiProviderOpt,
    PiResumeOpt,
    PiSessionDirOpt,
    PiThinkingOpt,
    PiToolsOpt,
    PresentLiveOpt,
    PromptArg,
    PromptArgsOpt,
    PromptTemplateFileOpt,
    ReadRootsOpt,
    ResultFileOpt,
    RichOutputOpt,
    RunOutputCommandOpt,
    SaveFinalMessageOpt,
    SessionModeOpt,
    ShowEventsOpt,
    StderrTranscriptOpt,
    StdoutTranscriptOpt,
    ThreadFileOpt,
    ThreadMaxCharsOpt,
    TimeoutOpt,
    TitleOpt,
    TranscriptDirOpt,
    VariantOpt,
    VerbosityOpt,
    ViewModeOpt,
    WriteRootsOpt,
    YesOpt,
)
from harnessbridge.cli.cli_preview import preview_app
from harnessbridge.cli.cli_prompts import prompts_app
from harnessbridge.config import DEFAULT_CONFIG_FILE as _DEFAULT_CONFIG_FILE
from harnessbridge.errors import HarnessError, LaunchError
from harnessbridge.models import CaptureStrategy, SessionMode
from harnessbridge.plugins.registry import get_plugin
from harnessbridge.rendering.json_payloads import render_payload_json
from harnessbridge.rendering.rich_optional import rich_available
from harnessbridge.runtime import cli_root_registry as _cli_root_registry
from harnessbridge.runtime import cli_root_sessions as _session_commands
from harnessbridge.runtime import cli_root_threads as _thread_commands
from harnessbridge.runtime._internal_cli import (
    dry_run_with_options as _dry_run_with_options,
)
from harnessbridge.runtime._internal_cli import emit_error as _emit_error
from harnessbridge.runtime._internal_cli import (
    register_runtime_commands,
)
from harnessbridge.runtime._internal_cli import (
    resolved_copilot_title_prefix as _resolved_copilot_title_prefix,
)
from harnessbridge.runtime._internal_cli import (
    resolved_opencode_title_prefix as _resolved_opencode_title_prefix,
)
from harnessbridge.runtime._internal_cli import (
    run_prompt_with_options as _run_prompt_with_options,
)
from harnessbridge.runtime.cli_root_output import (
    copilot_session_payload as _copilot_session_payload_impl,
)
from harnessbridge.runtime.cli_root_output import (
    opencode_session_payload as _opencode_session_payload_impl,
)
from harnessbridge.runtime.cli_root_output import (
    should_use_rich_output as _should_use_rich_output_impl,
)
from harnessbridge.runtime.doctor import resolved_copilot_home as _resolved_copilot_home
from harnessbridge.runtime.native_launch import (
    PreparedNativeCommand,
    build_native_utility_dry_run_payload,
    prepare_native_interactive_command,
    run_native_command,
)
from harnessbridge.runtime.provider_run_dispatch import (
    CodexRunCliValues,
    CommonRunCliValues,
    CopilotRunCliValues,
    CustomRunCliValues,
    OpenCodeRunCliValues,
    PiRunCliValues,
    dispatch_provider_run,
)
from harnessbridge.shell import run_shell as _run_shell
from harnessbridge.versioning import get_version

__version__ = get_version()


def _pi_utility(name: str) -> Any:
    utilities = get_plugin("pi").utilities
    if utilities is None:
        raise LaunchError("The PI provider does not expose utility commands.")
    return getattr(utilities, name)


def prepare_pi_interactive_command(*args: Any, **kwargs: Any) -> Any:
    return _pi_utility("prepare_pi_interactive_command")(*args, **kwargs)


def prepare_pi_list_models_command(*args: Any, **kwargs: Any) -> Any:
    return _pi_utility("prepare_pi_list_models_command")(*args, **kwargs)


def prepare_pi_install_command(*args: Any, **kwargs: Any) -> Any:
    return _pi_utility("prepare_pi_install_command")(*args, **kwargs)


def build_pi_utility_dry_run_payload(prepared: object) -> dict[str, object]:
    return cast(
        dict[str, object],
        _pi_utility("build_pi_utility_dry_run_payload")(prepared),
    )


def run_pi_utility_command(prepared: object) -> int:
    return cast(int, _pi_utility("run_pi_utility_command")(prepared))


app = typer.Typer(
    add_completion=False,
    invoke_without_command=True,
    no_args_is_help=False,
    help="Run one-shot coding-agent prompts with a stable runtime surface.",
)
sessions_app = typer.Typer(add_completion=False, help="Inspect harnessbridge sessions.")
thread_app = typer.Typer(add_completion=False, help="Manage harnessbridge threads.")
opencode_app = typer.Typer(add_completion=False, help="OpenCode-specific commands.")
opencode_sessions_app = typer.Typer(
    add_completion=False, help="Manage native OpenCode sessions."
)
copilot_app = typer.Typer(add_completion=False, help="Copilot-specific commands.")
copilot_sessions_app = typer.Typer(
    add_completion=False, help="Manage native Copilot sessions."
)
codex_app = typer.Typer(add_completion=False, help="Codex-specific commands.")
code_app = typer.Typer(add_completion=False, help="Every Code-specific commands.")
pi_app = typer.Typer(add_completion=False, help="PI-specific commands.")
custom_app = typer.Typer(add_completion=False, help="Custom harness commands.")

_ROOT_RUNTIME_SURFACES: tuple[tuple[str, typer.Typer], ...] = (
    ("config", config_app),
    ("preview", preview_app),
    ("prompts", prompts_app),
    ("thread", thread_app),
    ("sessions", sessions_app),
    ("code", code_app),
    ("codex", codex_app),
    ("custom", custom_app),
    ("opencode", opencode_app),
    ("copilot", copilot_app),
    ("pi", pi_app),
)

PiMessagesArg = Annotated[
    list[str] | None,
    typer.Argument(help="Messages to pass as native PI interactive argv."),
]
InteractiveMessagesArg = Annotated[
    list[str] | None,
    typer.Argument(help="Messages to pass as native interactive argv."),
]

PiModelSearchArg = Annotated[
    str | None,
    typer.Argument(help="Optional fuzzy model search term."),
]

PiPackageSourceArg = Annotated[
    str,
    typer.Argument(
        help=(
            "Pi package source to install, e.g. npm:@scope/pkg, "
            "git:github.com/user/repo, URL, or path."
        ),
    ),
]

PiPackageLocalOpt = Annotated[
    bool,
    typer.Option(
        "--local",
        "-l",
        help=(
            "Install into project-local .pi/settings.json instead of "
            "global Pi settings."
        ),
    ),
]

_PI_UTILITY_DRY_RUN_UNSUPPORTED_OUTPUTS = frozenset(
    {"jsonl", "raw", "final-message", "shell-command", "quiet"}
)


def _pi_utility_output_mode(options: CLIOptions) -> OutputMode:
    if options.output_mode is not None:
        return options.output_mode
    if options.json_output:
        return "json"
    return "human"


def _validate_pi_utility_output_mode(
    options: CLIOptions,
    *,
    dry_run: bool,
) -> OutputMode:
    output_mode = _pi_utility_output_mode(options)
    if options.run_output_command:
        raise LaunchError("PI utility commands do not support --run-output-command.")
    if dry_run:
        if output_mode in _PI_UTILITY_DRY_RUN_UNSUPPORTED_OUTPUTS:
            raise LaunchError(
                f"PI utility --dry-run cannot be combined with --output {output_mode}"
            )
        return output_mode
    if output_mode != "human":
        raise LaunchError(
            "PI utility commands do not support "
            f"--output {output_mode} without --dry-run"
        )
    return output_mode


def _render_pi_utility_dry_run_human(payload: dict[str, Any]) -> str:
    summary = payload.get("summary")
    utility_name = (
        summary.get("utility")
        if isinstance(summary, dict) and isinstance(summary.get("utility"), str)
        else "utility"
    )
    command = payload.get("command")
    command_display = ""
    if isinstance(command, dict):
        display = command.get("display")
        if isinstance(display, str):
            command_display = display
    lines: list[str] = [f"PI {utility_name} dry-run", command_display]
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd:
        lines.extend(["", f"cwd: {cwd}"])
    config_payload = payload.get("config")
    if isinstance(config_payload, dict):
        discovered = config_payload.get("discovered_config_files")
        if isinstance(discovered, list) and discovered:
            lines.extend(["", "config files:"])
            lines.extend(f"- {path}" for path in discovered if isinstance(path, str))
    environment = payload.get("environment")
    if isinstance(environment, dict):
        overlay = environment.get("overlay")
        if isinstance(overlay, dict) and overlay:
            lines.extend(["", "environment overlay:"])
            for key in sorted(overlay):
                value = overlay[key]
                if isinstance(value, str):
                    lines.append(f"{key}={value}")
    return "\n".join(lines).rstrip()


def _emit_pi_utility_dry_run(
    prepared: object,
    *,
    options: CLIOptions,
) -> None:
    output_mode = _validate_pi_utility_output_mode(options, dry_run=True)
    payload = build_pi_utility_dry_run_payload(prepared)
    if output_mode == "json":
        typer.echo(render_payload_json(payload))
        return
    typer.echo(_render_pi_utility_dry_run_human(payload))


def _handle_pi_utility_error(exc: HarnessError, *, options: CLIOptions) -> None:
    output_mode = _pi_utility_output_mode(options)
    _emit_error(
        str(exc),
        json_output=output_mode == "json",
        jsonl_output=output_mode == "jsonl",
    )
    raise typer.Exit(code=1) from exc


def _render_native_utility_dry_run_human(payload: dict[str, Any]) -> str:
    summary = payload.get("summary")
    harness_name = (
        summary.get("harness")
        if isinstance(summary, dict) and isinstance(summary.get("harness"), str)
        else "unknown"
    )
    utility_name = (
        summary.get("utility")
        if isinstance(summary, dict) and isinstance(summary.get("utility"), str)
        else "utility"
    )
    command = payload.get("command")
    command_display = ""
    if isinstance(command, dict):
        display = command.get("display")
        if isinstance(display, str):
            command_display = display
    lines: list[str] = [f"{harness_name} {utility_name} dry-run", command_display]
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd:
        lines.extend(["", f"cwd: {cwd}"])
    environment = payload.get("environment")
    if isinstance(environment, dict):
        overlay = environment.get("overlay")
        if isinstance(overlay, dict) and overlay:
            lines.extend(["", "environment overlay:"])
            for key in sorted(overlay):
                value = overlay[key]
                if isinstance(value, str):
                    lines.append(f"{key}={value}")
    return "\n".join(lines).rstrip()


def _emit_native_utility_dry_run(
    prepared: PreparedNativeCommand,
    *,
    options: CLIOptions,
) -> None:
    output_mode = _validate_pi_utility_output_mode(options, dry_run=True)
    payload = build_native_utility_dry_run_payload(prepared)
    if output_mode == "json":
        typer.echo(render_payload_json(payload))
        return
    typer.echo(_render_native_utility_dry_run_human(payload))


def _parse_key_value_items(
    items: list[str] | None,
    param_name: str,
) -> dict[str, str] | None:
    """Parse KEY=VALUE items into a dict.

    Raise UsageError when an input item is malformed.
    """
    if not items:
        return None
    result: dict[str, str] = {}
    for item in items:
        if "=" not in item:
            raise typer.BadParameter(
                f"Expected KEY=VALUE format, got '{item}'",
                param_hint=f"--{param_name}",
            )
        key, _, value = item.partition("=")
        result[key] = value
    return result


def _run_native_interactive_command(
    *,
    ctx: typer.Context,
    harness: str,
    messages: list[str] | None,
    profile: str | None,
    model: str | None,
    agent_name: str | None,
    variant: str | None,
    session_mode: SessionMode | None,
    disable_extensions: bool | None,
    title: str | None,
    cwd: Path | None,
    read_roots: tuple[str, ...] | None,
    write_roots: tuple[str, ...] | None,
    env_items: list[str] | None,
    env_file: Path | None,
    dry_run: bool,
    provider_kwargs: dict[str, object] | None = None,
) -> None:
    base = _options_from_context(ctx)
    try:
        _validate_pi_utility_output_mode(base, dry_run=dry_run)
        cli_env = resolve_cli_env(
            env_file=env_file,
            env_items=tuple(env_items or ()),
        )
        prepared = prepare_native_interactive_command(
            harness=harness,
            messages=tuple(messages or ()),
            config_file=str(base.config_file) if base.config_file is not None else None,
            config_profile=profile,
            cwd=str(cwd) if cwd is not None else None,
            env=cli_env,
            model=model,
            agent_name=agent_name,
            variant=variant,
            session_mode=session_mode,
            disable_extensions=disable_extensions,
            title=title,
            read_roots=read_roots,
            write_roots=write_roots,
            provider_kwargs=provider_kwargs,
        )
        if dry_run:
            _emit_native_utility_dry_run(prepared, options=base)
            raise typer.Exit(code=0)
        raise typer.Exit(run_native_command(prepared))
    except HarnessError as exc:
        _handle_pi_utility_error(exc, options=base)


def _register_typer_surfaces(
    root_app: typer.Typer,
    surfaces: tuple[tuple[str, typer.Typer], ...],
) -> None:
    _cli_root_registry.register_typer_surfaces(root_app, surfaces)


def _register_runtime_kernel(root_app: typer.Typer) -> None:
    _cli_root_registry.register_runtime_kernel(
        root_app,
        root_runtime_surfaces=_ROOT_RUNTIME_SURFACES,
        register_runtime_commands=register_runtime_commands,
    )


def _register_harness_session_surfaces() -> None:
    _cli_root_registry.register_harness_session_surfaces(
        opencode_app=opencode_app,
        opencode_sessions_app=opencode_sessions_app,
        copilot_app=copilot_app,
        copilot_sessions_app=copilot_sessions_app,
    )


_register_harness_session_surfaces()
_register_runtime_kernel(app)

DEFAULT_CONFIG_FILE = _DEFAULT_CONFIG_FILE


@app.command("shell")
def shell_command(
    ctx: typer.Context,
    thread: Annotated[
        str | None,
        typer.Option("--thread", help="Thread id, name, or file path to load."),
    ] = None,
    no_thread: Annotated[
        bool,
        typer.Option("--no-thread", help="Do not load the active thread."),
    ] = False,
) -> None:
    try:
        options, thread_auto = _thread_commands.apply_shell_thread_selection(
            _options_from_context(ctx),
            thread=thread,
            no_thread=no_thread,
        )
    except HarnessError as exc:
        _emit_error(str(exc), json_output=False)
        raise typer.Exit(code=1) from exc
    _launch_shell(options=options, thread_auto=thread_auto)


@thread_app.command("new")
def thread_new_command(
    ctx: typer.Context,
    name: Annotated[
        str | None,
        typer.Argument(help="Optional thread name."),
    ] = None,
    harness: HarnessOpt = None,
    model: ModelOpt = None,
    profile: ConfigProfileOpt = None,
    cwd: CwdOpt = None,
) -> None:
    _thread_commands.thread_new(
        ctx,
        name=name,
        harness=harness,
        model=model,
        profile=profile,
        cwd=cwd,
    )


@thread_app.command("import")
def thread_import_command(
    ctx: typer.Context,
    path: Annotated[
        Path,
        typer.Argument(help="Existing Markdown thread file to import."),
    ],
    name: Annotated[
        str | None,
        typer.Option("--name", help="Optional stored thread name."),
    ] = None,
    harness: HarnessOpt = None,
    model: ModelOpt = None,
    profile: ConfigProfileOpt = None,
    cwd: CwdOpt = None,
) -> None:
    _thread_commands.thread_import(
        ctx,
        path=path,
        name=name,
        harness=harness,
        model=model,
        profile=profile,
        cwd=cwd,
    )


@thread_app.command("use")
def thread_use_command(
    ctx: typer.Context,
    ref: Annotated[str, typer.Argument(help="Thread id or name.")],
) -> None:
    _thread_commands.thread_use(ctx, ref=ref)


@thread_app.command("status")
def thread_status_command(ctx: typer.Context) -> None:
    _thread_commands.thread_status(ctx)


@thread_app.command("list")
def thread_list_command(ctx: typer.Context) -> None:
    _thread_commands.thread_list(ctx)


@thread_app.command("show")
def thread_show_command(
    ctx: typer.Context,
    ref: Annotated[
        str | None,
        typer.Argument(help="Optional thread id or name."),
    ] = None,
    full: Annotated[
        bool,
        typer.Option("--full", help="Also print the thread Markdown content."),
    ] = False,
) -> None:
    _thread_commands.thread_show(ctx, ref=ref, full=full)


@thread_app.command("clear")
def thread_clear_command(ctx: typer.Context) -> None:
    _thread_commands.thread_clear(ctx)


@thread_app.command("delete")
def thread_delete_command(
    ctx: typer.Context,
    ref: Annotated[str, typer.Argument(help="Thread id or name.")],
    yes: YesOpt = False,
) -> None:
    _thread_commands.thread_delete(ctx, ref=ref, yes=yes)


@thread_app.command("set")
def thread_set_command(
    ctx: typer.Context,
    setting: Annotated[str, typer.Argument(help="Stored thread setting name.")],
    values: Annotated[
        list[str],
        typer.Argument(help="Setting value."),
    ],
) -> None:
    _thread_commands.thread_set(ctx, setting=setting, values=tuple(values))


@thread_app.command("unset")
def thread_unset_command(
    ctx: typer.Context,
    setting: Annotated[str, typer.Argument(help="Stored thread setting name.")],
) -> None:
    _thread_commands.thread_unset(ctx, setting=setting)


@thread_app.command("add")
def thread_add_command(
    ctx: typer.Context,
    setting: Annotated[str, typer.Argument(help="Stored thread setting name.")],
    values: Annotated[
        list[str],
        typer.Argument(help="Value to add."),
    ],
) -> None:
    _thread_commands.thread_add(ctx, setting=setting, values=tuple(values))


@thread_app.command("remove")
def thread_remove_command(
    ctx: typer.Context,
    setting: Annotated[str, typer.Argument(help="Stored thread setting name.")],
    values: Annotated[
        list[str],
        typer.Argument(help="Value to remove."),
    ],
) -> None:
    _thread_commands.thread_remove(ctx, setting=setting, values=tuple(values))


@thread_app.command("prompt")
def thread_prompt_command(
    ctx: typer.Context,
    prompt: PromptArg = None,
    thread_ref: Annotated[
        str | None,
        typer.Option("--thread", help="Thread id or name."),
    ] = None,
) -> None:
    _thread_commands.thread_prompt(ctx, prompt=prompt or "", thread_ref=thread_ref)


@thread_app.command("preview")
def thread_preview_command(
    ctx: typer.Context,
    prompt: PromptArg = None,
    thread_ref: Annotated[
        str | None,
        typer.Option("--thread", help="Thread id or name."),
    ] = None,
) -> None:
    _thread_commands.thread_preview(ctx, prompt=prompt or "", thread_ref=thread_ref)


@thread_app.command("dry-run")
def thread_dry_run_command(
    ctx: typer.Context,
    prompt: PromptArg = None,
    thread_ref: Annotated[
        str | None,
        typer.Option("--thread", help="Thread id or name."),
    ] = None,
) -> None:
    _thread_commands.thread_dry_run(ctx, prompt=prompt or "", thread_ref=thread_ref)


__all__ = [
    "DEFAULT_CONFIG_FILE",
    "CLIOptions",
    "_should_use_rich_output",
    "app",
    "cli_main",
]


# --- Provider run wrappers ---


@opencode_app.command("run")
def opencode_run_command(
    ctx: typer.Context,
    prompt: PromptArg = None,
    prompt_args: PromptArgsOpt = None,
    profile: ConfigProfileOpt = None,
    model: ModelOpt = None,
    agent_name: AgentOpt = None,
    variant: VariantOpt = None,
    session_mode: SessionModeOpt = None,
    disable_extensions: DisableExtensionsOpt = None,
    title: TitleOpt = None,
    cwd: CwdOpt = None,
    timeout: TimeoutOpt = None,
    done_file: DoneFileOpt = None,
    prompt_template_file: PromptTemplateFileOpt = None,
    thread_file: ThreadFileOpt = None,
    thread_max_chars: ThreadMaxCharsOpt = None,
    read_roots: ReadRootsOpt = None,
    write_roots: WriteRootsOpt = None,
    env_items: EnvOpt = None,
    env_file: EnvFileOpt = None,
    artifact_dir: ArtifactDirOpt = None,
    transcript_dir: TranscriptDirOpt = None,
    stdout_transcript_path: StdoutTranscriptOpt = None,
    stderr_transcript_path: StderrTranscriptOpt = None,
    event_transcript_path: EventTranscriptOpt = None,
    result_file: ResultFileOpt = None,
    save_final_message_path: SaveFinalMessageOpt = None,
    markdown_report_path: MarkdownReportOpt = None,
    capture_strategy: CaptureStrategyOpt = None,
    max_stdout_bytes: MaxStdoutBytesOpt = None,
    max_stderr_bytes: MaxStderrBytesOpt = None,
    max_combined_output_bytes: MaxCombinedOutputBytesOpt = None,
    collect_events: CollectEventsOpt = None,
    event_filter: EventFilterOpt = None,
    show_events: ShowEventsOpt = False,
    hide_stdout: HideStdoutOpt = False,
    output_mode: OutputModeOpt = None,
    view_mode: ViewModeOpt = None,
    json_output: JsonOutputOpt = None,
    live_output: LiveOutputOpt = False,
    live_view: LiveViewOpt = None,
    present_live: PresentLiveOpt = False,
    live_style: LiveStyleOpt = "plain",
    live_max_steps: LiveMaxStepsOpt = 12,
    live_include_stdout: LiveIncludeStdoutOpt = False,
    rich_output: RichOutputOpt = None,
    verbosity: VerbosityOpt = "normal",
    run_output_command: RunOutputCommandOpt = False,
    yes: YesOpt = False,
    dry_run: DryRunOpt = False,
    auto_title: Annotated[
        bool | None,
        typer.Option(
            "--auto-title/--no-auto-title",
            help="Enable automatic session title generation.",
        ),
    ] = None,
    title_prefix: Annotated[
        str | None,
        typer.Option("--title-prefix", help="Prefix for OpenCode session titles."),
    ] = None,
    disable_prune: Annotated[
        bool | None,
        typer.Option(
            "--disable-prune/--no-disable-prune", help="Control OPENCODE_DISABLE_PRUNE."
        ),
    ] = None,
    disable_autocompact: Annotated[
        bool | None,
        typer.Option(
            "--disable-autocompact/--no-disable-autocompact",
            help="Control OPENCODE_DISABLE_AUTOCOMPACT.",
        ),
    ] = None,
    disable_claude_code_skills: Annotated[
        bool | None,
        typer.Option(
            "--disable-claude-code-skills/--no-disable-claude-code-skills",
            help="Control OPENCODE_DISABLE_CLAUDE_CODE_SKILLS.",
        ),
    ] = None,
    disable_default_plugins: Annotated[
        bool | None,
        typer.Option(
            "--disable-default-plugins/--no-disable-default-plugins",
            help="Control OPENCODE_DISABLE_DEFAULT_PLUGINS.",
        ),
    ] = None,
    permission_json: Annotated[
        str | None,
        typer.Option("--permission-json", help="Pass OpenCode permission JSON."),
    ] = None,
) -> None:
    common = CommonRunCliValues(
        model=model,
        agent_name=agent_name,
        variant=variant,
        session_mode=session_mode,
        disable_extensions=disable_extensions,
        title=title,
        config_profile=profile,
        cwd=cwd,
        timeout=timeout,
        done_file=done_file,
        prompt_template_file=prompt_template_file,
        thread_file=thread_file,
        thread_max_chars=thread_max_chars,
        read_roots=read_roots,
        write_roots=write_roots,
        env_items=env_items,
        env_file=env_file,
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
        event_filter=event_filter,
        show_events=show_events,
        hide_stdout=hide_stdout,
        output_mode=output_mode,
        view_mode=view_mode,
        json_output=json_output,
        live_output=live_output,
        live_view=live_view,
        present_live=present_live,
        live_style=live_style,
        live_max_steps=live_max_steps,
        live_include_stdout=live_include_stdout,
        rich_output=rich_output,
        verbosity=verbosity,
        run_output_command=run_output_command,
        yes=yes,
        dry_run=dry_run,
    )
    provider = OpenCodeRunCliValues(
        auto_title=auto_title,
        title_prefix=title_prefix,
        disable_prune=disable_prune,
        disable_autocompact=disable_autocompact,
        disable_claude_code_skills=disable_claude_code_skills,
        disable_default_plugins=disable_default_plugins,
        permission_json=permission_json,
    )
    dispatch_provider_run(
        base=_options_from_context(ctx),
        prompt=prompt,
        prompt_args=tuple(prompt_args or ()),
        harness="opencode",
        common=common,
        provider=provider,
        run_prompt_with_options=_run_prompt_with_options,
        dry_run_with_options=_dry_run_with_options,
    )


@copilot_app.command("run")
def copilot_run_command(
    ctx: typer.Context,
    prompt: PromptArg = None,
    prompt_args: PromptArgsOpt = None,
    profile: ConfigProfileOpt = None,
    model: ModelOpt = None,
    agent_name: AgentOpt = None,
    variant: VariantOpt = None,
    session_mode: SessionModeOpt = None,
    disable_extensions: DisableExtensionsOpt = None,
    title: TitleOpt = None,
    cwd: CwdOpt = None,
    timeout: TimeoutOpt = None,
    done_file: DoneFileOpt = None,
    prompt_template_file: PromptTemplateFileOpt = None,
    thread_file: ThreadFileOpt = None,
    thread_max_chars: ThreadMaxCharsOpt = None,
    read_roots: ReadRootsOpt = None,
    write_roots: WriteRootsOpt = None,
    env_items: EnvOpt = None,
    env_file: EnvFileOpt = None,
    artifact_dir: ArtifactDirOpt = None,
    transcript_dir: TranscriptDirOpt = None,
    stdout_transcript_path: StdoutTranscriptOpt = None,
    stderr_transcript_path: StderrTranscriptOpt = None,
    event_transcript_path: EventTranscriptOpt = None,
    result_file: ResultFileOpt = None,
    save_final_message_path: SaveFinalMessageOpt = None,
    markdown_report_path: MarkdownReportOpt = None,
    capture_strategy: CaptureStrategyOpt = None,
    max_stdout_bytes: MaxStdoutBytesOpt = None,
    max_stderr_bytes: MaxStderrBytesOpt = None,
    max_combined_output_bytes: MaxCombinedOutputBytesOpt = None,
    collect_events: CollectEventsOpt = None,
    event_filter: EventFilterOpt = None,
    show_events: ShowEventsOpt = False,
    hide_stdout: HideStdoutOpt = False,
    output_mode: OutputModeOpt = None,
    view_mode: ViewModeOpt = None,
    json_output: JsonOutputOpt = None,
    live_output: LiveOutputOpt = False,
    live_view: LiveViewOpt = None,
    present_live: PresentLiveOpt = False,
    live_style: LiveStyleOpt = "plain",
    live_max_steps: LiveMaxStepsOpt = 12,
    live_include_stdout: LiveIncludeStdoutOpt = False,
    rich_output: RichOutputOpt = None,
    verbosity: VerbosityOpt = "normal",
    run_output_command: RunOutputCommandOpt = False,
    yes: YesOpt = False,
    dry_run: DryRunOpt = False,
    permission_preset: Annotated[
        str | None,
        typer.Option(
            "--permission-preset",
            help="Permission preset: default, allow-all-tools, or allow-all.",
        ),
    ] = None,
    add_dirs: Annotated[
        list[str] | None,
        typer.Option("--add-dir", help="Additional directory to expose. Repeatable."),
    ] = None,
    allow_all_paths: Annotated[
        bool | None,
        typer.Option(
            "--allow-all-paths/--no-allow-all-paths",
            help="Allow unrestricted path access.",
        ),
    ] = None,
    allow_tools: Annotated[
        list[str] | None,
        typer.Option("--allow-tool", help="Tool permission to allow. Repeatable."),
    ] = None,
    deny_tools: Annotated[
        list[str] | None,
        typer.Option("--deny-tool", help="Tool permission to deny. Repeatable."),
    ] = None,
    allow_urls: Annotated[
        list[str] | None,
        typer.Option("--allow-url", help="URL pattern to allow. Repeatable."),
    ] = None,
    deny_urls: Annotated[
        list[str] | None,
        typer.Option("--deny-url", help="URL pattern to deny. Repeatable."),
    ] = None,
    allow_all_urls: Annotated[
        bool | None,
        typer.Option(
            "--allow-all-urls/--no-allow-all-urls",
            help="Allow unrestricted URL access.",
        ),
    ] = None,
    copilot_continue: Annotated[
        bool | None,
        typer.Option("--continue/--no-continue", help="Resume the latest session."),
    ] = None,
    copilot_resume: Annotated[
        str | None,
        typer.Option(
            "--resume", help="Resume a session by id or 'picker' / 'continue'."
        ),
    ] = None,
) -> None:
    common = CommonRunCliValues(
        model=model,
        agent_name=agent_name,
        variant=variant,
        session_mode=session_mode,
        disable_extensions=disable_extensions,
        title=title,
        config_profile=profile,
        cwd=cwd,
        timeout=timeout,
        done_file=done_file,
        prompt_template_file=prompt_template_file,
        thread_file=thread_file,
        thread_max_chars=thread_max_chars,
        read_roots=read_roots,
        write_roots=write_roots,
        env_items=env_items,
        env_file=env_file,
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
        event_filter=event_filter,
        show_events=show_events,
        hide_stdout=hide_stdout,
        output_mode=output_mode,
        view_mode=view_mode,
        json_output=json_output,
        live_output=live_output,
        live_view=live_view,
        present_live=present_live,
        live_style=live_style,
        live_max_steps=live_max_steps,
        live_include_stdout=live_include_stdout,
        rich_output=rich_output,
        verbosity=verbosity,
        run_output_command=run_output_command,
        yes=yes,
        dry_run=dry_run,
    )
    provider = CopilotRunCliValues(
        permission_preset=permission_preset,
        add_dirs=add_dirs,
        allow_all_paths=allow_all_paths,
        allow_tools=allow_tools,
        deny_tools=deny_tools,
        allow_urls=allow_urls,
        deny_urls=deny_urls,
        allow_all_urls=allow_all_urls,
        continue_last=copilot_continue,
        resume=copilot_resume,
    )
    dispatch_provider_run(
        base=_options_from_context(ctx),
        prompt=prompt,
        prompt_args=tuple(prompt_args or ()),
        harness="copilot",
        common=common,
        provider=provider,
        run_prompt_with_options=_run_prompt_with_options,
        dry_run_with_options=_dry_run_with_options,
    )


@pi_app.command("run")
def pi_run_command(
    ctx: typer.Context,
    prompt: PromptArg = None,
    prompt_args: PromptArgsOpt = None,
    profile: ConfigProfileOpt = None,
    model: ModelOpt = None,
    variant: VariantOpt = None,
    session_mode: SessionModeOpt = None,
    disable_extensions: DisableExtensionsOpt = None,
    title: TitleOpt = None,
    cwd: CwdOpt = None,
    timeout: TimeoutOpt = None,
    done_file: DoneFileOpt = None,
    prompt_template_file: PromptTemplateFileOpt = None,
    thread_file: ThreadFileOpt = None,
    thread_max_chars: ThreadMaxCharsOpt = None,
    read_roots: ReadRootsOpt = None,
    write_roots: WriteRootsOpt = None,
    env_items: EnvOpt = None,
    env_file: EnvFileOpt = None,
    artifact_dir: ArtifactDirOpt = None,
    transcript_dir: TranscriptDirOpt = None,
    stdout_transcript_path: StdoutTranscriptOpt = None,
    stderr_transcript_path: StderrTranscriptOpt = None,
    event_transcript_path: EventTranscriptOpt = None,
    result_file: ResultFileOpt = None,
    save_final_message_path: SaveFinalMessageOpt = None,
    markdown_report_path: MarkdownReportOpt = None,
    capture_strategy: CaptureStrategyOpt = None,
    max_stdout_bytes: MaxStdoutBytesOpt = None,
    max_stderr_bytes: MaxStderrBytesOpt = None,
    max_combined_output_bytes: MaxCombinedOutputBytesOpt = None,
    collect_events: CollectEventsOpt = None,
    event_filter: EventFilterOpt = None,
    show_events: ShowEventsOpt = False,
    hide_stdout: HideStdoutOpt = False,
    output_mode: OutputModeOpt = None,
    view_mode: ViewModeOpt = None,
    json_output: JsonOutputOpt = None,
    live_output: LiveOutputOpt = False,
    live_view: LiveViewOpt = None,
    present_live: PresentLiveOpt = False,
    live_style: LiveStyleOpt = "plain",
    live_max_steps: LiveMaxStepsOpt = 12,
    live_include_stdout: LiveIncludeStdoutOpt = False,
    rich_output: RichOutputOpt = None,
    verbosity: VerbosityOpt = "normal",
    run_output_command: RunOutputCommandOpt = False,
    yes: YesOpt = False,
    dry_run: DryRunOpt = False,
    provider: PiProviderOpt = None,
    thinking: PiThinkingOpt = None,
    tools: PiToolsOpt = None,
    no_tools: PiNoToolsOpt = None,
    session_dir: PiSessionDirOpt = None,
    pi_continue: PiContinueOpt = None,
    pi_resume: PiResumeOpt = None,
    offline: PiOfflineOpt = None,
    no_extensions: Annotated[
        bool | None,
        typer.Option(
            "--no-extensions",
            "-ne",
            help="Alias for --disable-extensions on PI.",
        ),
    ] = None,
) -> None:
    resolved_disable_extensions = (
        disable_extensions if disable_extensions is not None else no_extensions
    )
    common = CommonRunCliValues(
        model=model,
        agent_name=None,
        variant=variant,
        session_mode=session_mode,
        disable_extensions=resolved_disable_extensions,
        title=title,
        config_profile=profile,
        cwd=cwd,
        timeout=timeout,
        done_file=done_file,
        prompt_template_file=prompt_template_file,
        thread_file=thread_file,
        thread_max_chars=thread_max_chars,
        read_roots=read_roots,
        write_roots=write_roots,
        env_items=env_items,
        env_file=env_file,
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
        event_filter=event_filter,
        show_events=show_events,
        hide_stdout=hide_stdout,
        output_mode=output_mode,
        view_mode=view_mode,
        json_output=json_output,
        live_output=live_output,
        live_view=live_view,
        present_live=present_live,
        live_style=live_style,
        live_max_steps=live_max_steps,
        live_include_stdout=live_include_stdout,
        rich_output=rich_output,
        verbosity=verbosity,
        run_output_command=run_output_command,
        yes=yes,
        dry_run=dry_run,
    )
    provider_values = PiRunCliValues(
        provider=provider,
        thinking=thinking,
        tools=tools,
        no_tools=no_tools,
        session_dir=str(session_dir) if session_dir is not None else None,
        continue_last=pi_continue,
        resume=pi_resume,
        offline=offline,
    )
    dispatch_provider_run(
        base=_options_from_context(ctx),
        prompt=prompt,
        prompt_args=tuple(prompt_args or ()),
        harness="pi",
        common=common,
        provider=provider_values,
        run_prompt_with_options=_run_prompt_with_options,
        dry_run_with_options=_dry_run_with_options,
    )


@pi_app.command("interactive")
def pi_interactive_command(
    ctx: typer.Context,
    messages: PiMessagesArg = None,
    profile: ConfigProfileOpt = None,
    model: ModelOpt = None,
    variant: VariantOpt = None,
    session_mode: SessionModeOpt = None,
    disable_extensions: DisableExtensionsOpt = None,
    cwd: CwdOpt = None,
    env_items: EnvOpt = None,
    env_file: EnvFileOpt = None,
    dry_run: DryRunOpt = False,
    provider: PiProviderOpt = None,
    thinking: PiThinkingOpt = None,
    tools: PiToolsOpt = None,
    no_tools: PiNoToolsOpt = None,
    session_dir: PiSessionDirOpt = None,
    pi_continue: PiContinueOpt = None,
    pi_resume: PiResumeOpt = None,
    offline: PiOfflineOpt = None,
    no_extensions: Annotated[
        bool | None,
        typer.Option(
            "--no-extensions",
            "-ne",
            help="Alias for --disable-extensions on PI.",
        ),
    ] = None,
) -> None:
    base = _options_from_context(ctx)
    resolved_disable_extensions = (
        disable_extensions if disable_extensions is not None else no_extensions
    )
    try:
        _validate_pi_utility_output_mode(base, dry_run=dry_run)
        cli_env = resolve_cli_env(
            env_file=env_file,
            env_items=tuple(env_items or ()),
        )
        prepared = prepare_pi_interactive_command(
            messages=tuple(messages or ()),
            config_file=str(base.config_file) if base.config_file is not None else None,
            config_profile=profile,
            cwd=str(cwd) if cwd is not None else None,
            env=cli_env,
            model=model,
            variant=variant,
            session_mode=session_mode,
            disable_extensions=resolved_disable_extensions,
            provider=provider,
            thinking=thinking,
            tools=tuple(tools) if tools is not None else None,
            no_tools=no_tools,
            session_dir=str(session_dir) if session_dir is not None else None,
            continue_last=pi_continue,
            resume=pi_resume,
            offline=offline,
        )
        if dry_run:
            _emit_pi_utility_dry_run(prepared, options=base)
            raise typer.Exit(code=0)
        raise typer.Exit(run_pi_utility_command(prepared))
    except HarnessError as exc:
        _handle_pi_utility_error(exc, options=base)


@pi_app.command("list-models")
def pi_list_models_command(
    ctx: typer.Context,
    search: PiModelSearchArg = None,
    profile: ConfigProfileOpt = None,
    disable_extensions: DisableExtensionsOpt = None,
    cwd: CwdOpt = None,
    env_items: EnvOpt = None,
    env_file: EnvFileOpt = None,
    dry_run: DryRunOpt = False,
    provider: PiProviderOpt = None,
    offline: PiOfflineOpt = None,
    no_extensions: Annotated[
        bool | None,
        typer.Option(
            "--no-extensions",
            "-ne",
            help="Alias for --disable-extensions on PI.",
        ),
    ] = None,
) -> None:
    base = _options_from_context(ctx)
    resolved_disable_extensions = (
        disable_extensions if disable_extensions is not None else no_extensions
    )
    try:
        _validate_pi_utility_output_mode(base, dry_run=dry_run)
        cli_env = resolve_cli_env(
            env_file=env_file,
            env_items=tuple(env_items or ()),
        )
        prepared = prepare_pi_list_models_command(
            search=search,
            config_file=str(base.config_file) if base.config_file is not None else None,
            config_profile=profile,
            cwd=str(cwd) if cwd is not None else None,
            env=cli_env,
            disable_extensions=resolved_disable_extensions,
            provider=provider,
            offline=offline,
        )
        if dry_run:
            _emit_pi_utility_dry_run(prepared, options=base)
            raise typer.Exit(code=0)
        raise typer.Exit(run_pi_utility_command(prepared))
    except HarnessError as exc:
        _handle_pi_utility_error(exc, options=base)


@pi_app.command("install")
def pi_install_command(
    ctx: typer.Context,
    source: PiPackageSourceArg,
    local: PiPackageLocalOpt = False,
    profile: ConfigProfileOpt = None,
    cwd: CwdOpt = None,
    env_items: EnvOpt = None,
    env_file: EnvFileOpt = None,
    dry_run: DryRunOpt = False,
) -> None:
    base = _options_from_context(ctx)
    try:
        _validate_pi_utility_output_mode(base, dry_run=dry_run)
        cli_env = resolve_cli_env(
            env_file=env_file,
            env_items=tuple(env_items or ()),
        )
        prepared = prepare_pi_install_command(
            source=source,
            local=local,
            config_file=str(base.config_file) if base.config_file is not None else None,
            config_profile=profile,
            cwd=str(cwd) if cwd is not None else None,
            env=cli_env,
        )
        if dry_run:
            _emit_pi_utility_dry_run(prepared, options=base)
            raise typer.Exit(code=0)
        raise typer.Exit(run_pi_utility_command(prepared))
    except HarnessError as exc:
        _handle_pi_utility_error(exc, options=base)


@codex_app.command("run")
def codex_run_command(
    ctx: typer.Context,
    prompt: PromptArg = None,
    prompt_args: PromptArgsOpt = None,
    profile: ConfigProfileOpt = None,
    model: ModelOpt = None,
    variant: VariantOpt = None,
    session_mode: SessionModeOpt = None,
    disable_extensions: DisableExtensionsOpt = None,
    title: TitleOpt = None,
    cwd: CwdOpt = None,
    timeout: TimeoutOpt = None,
    done_file: DoneFileOpt = None,
    prompt_template_file: PromptTemplateFileOpt = None,
    thread_file: ThreadFileOpt = None,
    thread_max_chars: ThreadMaxCharsOpt = None,
    read_roots: ReadRootsOpt = None,
    write_roots: WriteRootsOpt = None,
    env_items: EnvOpt = None,
    env_file: EnvFileOpt = None,
    artifact_dir: ArtifactDirOpt = None,
    transcript_dir: TranscriptDirOpt = None,
    stdout_transcript_path: StdoutTranscriptOpt = None,
    stderr_transcript_path: StderrTranscriptOpt = None,
    event_transcript_path: EventTranscriptOpt = None,
    result_file: ResultFileOpt = None,
    save_final_message_path: SaveFinalMessageOpt = None,
    markdown_report_path: MarkdownReportOpt = None,
    capture_strategy: CaptureStrategyOpt = None,
    max_stdout_bytes: MaxStdoutBytesOpt = None,
    max_stderr_bytes: MaxStderrBytesOpt = None,
    max_combined_output_bytes: MaxCombinedOutputBytesOpt = None,
    collect_events: CollectEventsOpt = None,
    event_filter: EventFilterOpt = None,
    show_events: ShowEventsOpt = False,
    hide_stdout: HideStdoutOpt = False,
    output_mode: OutputModeOpt = None,
    view_mode: ViewModeOpt = None,
    json_output: JsonOutputOpt = None,
    live_output: LiveOutputOpt = False,
    live_view: LiveViewOpt = None,
    present_live: PresentLiveOpt = False,
    live_style: LiveStyleOpt = "plain",
    live_max_steps: LiveMaxStepsOpt = 12,
    live_include_stdout: LiveIncludeStdoutOpt = False,
    rich_output: RichOutputOpt = None,
    verbosity: VerbosityOpt = "normal",
    run_output_command: RunOutputCommandOpt = False,
    yes: YesOpt = False,
    dry_run: DryRunOpt = False,
    codex_sandbox: CodexSandboxOpt = None,
    codex_profile: CodexProfileOpt = None,
    codex_add_dirs: CodexAddDirsOpt = None,
    codex_config_overrides: CodexConfigOverridesOpt = None,
    codex_dangerously_bypass_approvals_and_sandbox: CodexDangerouslyBypassOpt = None,
) -> None:
    common = CommonRunCliValues(
        model=model,
        agent_name=None,
        variant=variant,
        session_mode=session_mode,
        disable_extensions=disable_extensions,
        title=title,
        config_profile=profile,
        cwd=cwd,
        timeout=timeout,
        done_file=done_file,
        prompt_template_file=prompt_template_file,
        thread_file=thread_file,
        thread_max_chars=thread_max_chars,
        read_roots=read_roots,
        write_roots=write_roots,
        env_items=env_items,
        env_file=env_file,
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
        event_filter=event_filter,
        show_events=show_events,
        hide_stdout=hide_stdout,
        output_mode=output_mode,
        view_mode=view_mode,
        json_output=json_output,
        live_output=live_output,
        live_view=live_view,
        present_live=present_live,
        live_style=live_style,
        live_max_steps=live_max_steps,
        live_include_stdout=live_include_stdout,
        rich_output=rich_output,
        verbosity=verbosity,
        run_output_command=run_output_command,
        yes=yes,
        dry_run=dry_run,
    )
    provider = CodexRunCliValues(
        codex_sandbox=codex_sandbox,
        codex_profile=codex_profile,
        codex_add_dirs=codex_add_dirs,
        codex_config_overrides=_parse_key_value_items(
            codex_config_overrides, "config-override"
        ),
        codex_dangerously_bypass_approvals_and_sandbox=codex_dangerously_bypass_approvals_and_sandbox,
    )
    dispatch_provider_run(
        base=_options_from_context(ctx),
        prompt=prompt,
        prompt_args=tuple(prompt_args or ()),
        harness="codex",
        common=common,
        provider=provider,
        run_prompt_with_options=_run_prompt_with_options,
        dry_run_with_options=_dry_run_with_options,
    )


@codex_app.command("interactive")
def codex_interactive_command(
    ctx: typer.Context,
    messages: InteractiveMessagesArg = None,
    profile: ConfigProfileOpt = None,
    model: ModelOpt = None,
    variant: VariantOpt = None,
    session_mode: SessionModeOpt = None,
    disable_extensions: DisableExtensionsOpt = None,
    title: TitleOpt = None,
    cwd: CwdOpt = None,
    read_roots: ReadRootsOpt = None,
    write_roots: WriteRootsOpt = None,
    env_items: EnvOpt = None,
    env_file: EnvFileOpt = None,
    dry_run: DryRunOpt = False,
    codex_sandbox: CodexSandboxOpt = None,
    codex_profile: CodexProfileOpt = None,
    codex_add_dirs: CodexAddDirsOpt = None,
    codex_config_overrides: CodexConfigOverridesOpt = None,
    codex_dangerously_bypass_approvals_and_sandbox: CodexDangerouslyBypassOpt = None,
) -> None:
    _run_native_interactive_command(
        ctx=ctx,
        harness="codex",
        messages=messages,
        profile=profile,
        model=model,
        agent_name=None,
        variant=variant,
        session_mode=session_mode,
        disable_extensions=disable_extensions,
        title=title,
        cwd=cwd,
        read_roots=read_roots,
        write_roots=write_roots,
        env_items=env_items,
        env_file=env_file,
        dry_run=dry_run,
        provider_kwargs={
            "codex_sandbox": codex_sandbox,
            "codex_profile": codex_profile,
            "codex_add_dirs": codex_add_dirs,
            "codex_config_overrides": _parse_key_value_items(
                codex_config_overrides, "config-override"
            ),
            "codex_dangerously_bypass_approvals_and_sandbox": (
                codex_dangerously_bypass_approvals_and_sandbox
            ),
        },
    )


@code_app.command("run")
def code_run_command(
    ctx: typer.Context,
    prompt: PromptArg = None,
    prompt_args: PromptArgsOpt = None,
    profile: ConfigProfileOpt = None,
    model: ModelOpt = None,
    variant: VariantOpt = None,
    session_mode: SessionModeOpt = None,
    disable_extensions: DisableExtensionsOpt = None,
    title: TitleOpt = None,
    cwd: CwdOpt = None,
    timeout: TimeoutOpt = None,
    done_file: DoneFileOpt = None,
    prompt_template_file: PromptTemplateFileOpt = None,
    thread_file: ThreadFileOpt = None,
    thread_max_chars: ThreadMaxCharsOpt = None,
    read_roots: ReadRootsOpt = None,
    write_roots: WriteRootsOpt = None,
    env_items: EnvOpt = None,
    env_file: EnvFileOpt = None,
    artifact_dir: ArtifactDirOpt = None,
    transcript_dir: TranscriptDirOpt = None,
    stdout_transcript_path: StdoutTranscriptOpt = None,
    stderr_transcript_path: StderrTranscriptOpt = None,
    event_transcript_path: EventTranscriptOpt = None,
    result_file: ResultFileOpt = None,
    save_final_message_path: SaveFinalMessageOpt = None,
    markdown_report_path: MarkdownReportOpt = None,
    capture_strategy: CaptureStrategyOpt = None,
    max_stdout_bytes: MaxStdoutBytesOpt = None,
    max_stderr_bytes: MaxStderrBytesOpt = None,
    max_combined_output_bytes: MaxCombinedOutputBytesOpt = None,
    collect_events: CollectEventsOpt = None,
    event_filter: EventFilterOpt = None,
    show_events: ShowEventsOpt = False,
    hide_stdout: HideStdoutOpt = False,
    output_mode: OutputModeOpt = None,
    view_mode: ViewModeOpt = None,
    json_output: JsonOutputOpt = None,
    live_output: LiveOutputOpt = False,
    live_view: LiveViewOpt = None,
    present_live: PresentLiveOpt = False,
    live_style: LiveStyleOpt = "plain",
    live_max_steps: LiveMaxStepsOpt = 12,
    live_include_stdout: LiveIncludeStdoutOpt = False,
    rich_output: RichOutputOpt = None,
    verbosity: VerbosityOpt = "normal",
    run_output_command: RunOutputCommandOpt = False,
    yes: YesOpt = False,
    dry_run: DryRunOpt = False,
    codex_sandbox: CodexSandboxOpt = None,
    code_profile: CodeProfileOpt = None,
    codex_add_dirs: CodexAddDirsOpt = None,
    codex_config_overrides: CodexConfigOverridesOpt = None,
    codex_dangerously_bypass_approvals_and_sandbox: CodexDangerouslyBypassOpt = None,
) -> None:
    common = CommonRunCliValues(
        model=model,
        agent_name=None,
        variant=variant,
        session_mode=session_mode,
        disable_extensions=disable_extensions,
        title=title,
        config_profile=profile,
        cwd=cwd,
        timeout=timeout,
        done_file=done_file,
        prompt_template_file=prompt_template_file,
        thread_file=thread_file,
        thread_max_chars=thread_max_chars,
        read_roots=read_roots,
        write_roots=write_roots,
        env_items=env_items,
        env_file=env_file,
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
        event_filter=event_filter,
        show_events=show_events,
        hide_stdout=hide_stdout,
        output_mode=output_mode,
        view_mode=view_mode,
        json_output=json_output,
        live_output=live_output,
        live_view=live_view,
        present_live=present_live,
        live_style=live_style,
        live_max_steps=live_max_steps,
        live_include_stdout=live_include_stdout,
        rich_output=rich_output,
        verbosity=verbosity,
        run_output_command=run_output_command,
        yes=yes,
        dry_run=dry_run,
    )
    provider = CodexRunCliValues(
        codex_sandbox=codex_sandbox,
        codex_profile=code_profile,
        codex_add_dirs=codex_add_dirs,
        codex_config_overrides=_parse_key_value_items(
            codex_config_overrides, "config-override"
        ),
        codex_dangerously_bypass_approvals_and_sandbox=codex_dangerously_bypass_approvals_and_sandbox,
    )
    dispatch_provider_run(
        base=_options_from_context(ctx),
        prompt=prompt,
        prompt_args=tuple(prompt_args or ()),
        harness="code",
        common=common,
        provider=provider,
        run_prompt_with_options=_run_prompt_with_options,
        dry_run_with_options=_dry_run_with_options,
    )


@custom_app.command("run")
def custom_run_command(
    ctx: typer.Context,
    prompt: PromptArg = None,
    prompt_args: PromptArgsOpt = None,
    profile: ConfigProfileOpt = None,
    model: ModelOpt = None,
    variant: VariantOpt = None,
    session_mode: SessionModeOpt = None,
    disable_extensions: DisableExtensionsOpt = None,
    title: TitleOpt = None,
    cwd: CwdOpt = None,
    timeout: TimeoutOpt = None,
    done_file: DoneFileOpt = None,
    prompt_template_file: PromptTemplateFileOpt = None,
    thread_file: ThreadFileOpt = None,
    thread_max_chars: ThreadMaxCharsOpt = None,
    read_roots: ReadRootsOpt = None,
    write_roots: WriteRootsOpt = None,
    env_items: EnvOpt = None,
    env_file: EnvFileOpt = None,
    artifact_dir: ArtifactDirOpt = None,
    transcript_dir: TranscriptDirOpt = None,
    stdout_transcript_path: StdoutTranscriptOpt = None,
    stderr_transcript_path: StderrTranscriptOpt = None,
    event_transcript_path: EventTranscriptOpt = None,
    result_file: ResultFileOpt = None,
    save_final_message_path: SaveFinalMessageOpt = None,
    markdown_report_path: MarkdownReportOpt = None,
    capture_strategy: CaptureStrategyOpt = None,
    max_stdout_bytes: MaxStdoutBytesOpt = None,
    max_stderr_bytes: MaxStderrBytesOpt = None,
    max_combined_output_bytes: MaxCombinedOutputBytesOpt = None,
    collect_events: CollectEventsOpt = None,
    event_filter: EventFilterOpt = None,
    show_events: ShowEventsOpt = False,
    hide_stdout: HideStdoutOpt = False,
    output_mode: OutputModeOpt = None,
    view_mode: ViewModeOpt = None,
    json_output: JsonOutputOpt = None,
    live_output: LiveOutputOpt = False,
    live_view: LiveViewOpt = None,
    present_live: PresentLiveOpt = False,
    live_style: LiveStyleOpt = "plain",
    live_max_steps: LiveMaxStepsOpt = 12,
    live_include_stdout: LiveIncludeStdoutOpt = False,
    rich_output: RichOutputOpt = None,
    verbosity: VerbosityOpt = "normal",
    run_output_command: RunOutputCommandOpt = False,
    yes: YesOpt = False,
    dry_run: DryRunOpt = False,
    custom_profile: CustomProfileOpt = None,
) -> None:
    common = CommonRunCliValues(
        model=model,
        agent_name=None,
        variant=variant,
        session_mode=session_mode,
        disable_extensions=disable_extensions,
        title=title,
        config_profile=profile,
        cwd=cwd,
        timeout=timeout,
        done_file=done_file,
        prompt_template_file=prompt_template_file,
        thread_file=thread_file,
        thread_max_chars=thread_max_chars,
        read_roots=read_roots,
        write_roots=write_roots,
        env_items=env_items,
        env_file=env_file,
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
        event_filter=event_filter,
        show_events=show_events,
        hide_stdout=hide_stdout,
        output_mode=output_mode,
        view_mode=view_mode,
        json_output=json_output,
        live_output=live_output,
        live_view=live_view,
        present_live=present_live,
        live_style=live_style,
        live_max_steps=live_max_steps,
        live_include_stdout=live_include_stdout,
        rich_output=rich_output,
        verbosity=verbosity,
        run_output_command=run_output_command,
        yes=yes,
        dry_run=dry_run,
    )
    dispatch_provider_run(
        base=_options_from_context(ctx),
        prompt=prompt,
        prompt_args=tuple(prompt_args or ()),
        harness="custom",
        common=common,
        provider=CustomRunCliValues(profile=custom_profile),
        run_prompt_with_options=_run_prompt_with_options,
        dry_run_with_options=_dry_run_with_options,
    )


@opencode_app.command("interactive")
def opencode_interactive_command(
    ctx: typer.Context,
    messages: InteractiveMessagesArg = None,
    profile: ConfigProfileOpt = None,
    model: ModelOpt = None,
    agent_name: AgentOpt = None,
    variant: VariantOpt = None,
    session_mode: SessionModeOpt = None,
    disable_extensions: DisableExtensionsOpt = None,
    title: TitleOpt = None,
    cwd: CwdOpt = None,
    read_roots: ReadRootsOpt = None,
    write_roots: WriteRootsOpt = None,
    env_items: EnvOpt = None,
    env_file: EnvFileOpt = None,
    dry_run: DryRunOpt = False,
    auto_title: Annotated[
        bool | None,
        typer.Option(
            "--auto-title/--no-auto-title",
            help="Enable automatic session title generation.",
        ),
    ] = None,
    title_prefix: Annotated[
        str | None,
        typer.Option("--title-prefix", help="Prefix for OpenCode session titles."),
    ] = None,
    disable_prune: Annotated[
        bool | None,
        typer.Option(
            "--disable-prune/--no-disable-prune", help="Control OPENCODE_DISABLE_PRUNE."
        ),
    ] = None,
    disable_autocompact: Annotated[
        bool | None,
        typer.Option(
            "--disable-autocompact/--no-disable-autocompact",
            help="Control OPENCODE_DISABLE_AUTOCOMPACT.",
        ),
    ] = None,
    disable_claude_code_skills: Annotated[
        bool | None,
        typer.Option(
            "--disable-claude-code-skills/--no-disable-claude-code-skills",
            help="Control OPENCODE_DISABLE_CLAUDE_CODE_SKILLS.",
        ),
    ] = None,
    disable_default_plugins: Annotated[
        bool | None,
        typer.Option(
            "--disable-default-plugins/--no-disable-default-plugins",
            help="Control OPENCODE_DISABLE_DEFAULT_PLUGINS.",
        ),
    ] = None,
    permission_json: Annotated[
        str | None,
        typer.Option("--permission-json", help="Pass OpenCode permission JSON."),
    ] = None,
) -> None:
    _run_native_interactive_command(
        ctx=ctx,
        harness="opencode",
        messages=messages,
        profile=profile,
        model=model,
        agent_name=agent_name,
        variant=variant,
        session_mode=session_mode,
        disable_extensions=disable_extensions,
        title=title,
        cwd=cwd,
        read_roots=read_roots,
        write_roots=write_roots,
        env_items=env_items,
        env_file=env_file,
        dry_run=dry_run,
        provider_kwargs={
            "opencode_auto_title": auto_title,
            "opencode_title_prefix": title_prefix,
            "opencode_disable_prune": disable_prune,
            "opencode_disable_autocompact": disable_autocompact,
            "opencode_disable_claude_code_skills": disable_claude_code_skills,
            "opencode_disable_default_plugins": disable_default_plugins,
            "opencode_permission_json": permission_json,
        },
    )


@custom_app.command("interactive")
def custom_interactive_command(
    ctx: typer.Context,
    messages: InteractiveMessagesArg = None,
    profile: ConfigProfileOpt = None,
    model: ModelOpt = None,
    session_mode: SessionModeOpt = None,
    disable_extensions: DisableExtensionsOpt = None,
    title: TitleOpt = None,
    cwd: CwdOpt = None,
    read_roots: ReadRootsOpt = None,
    write_roots: WriteRootsOpt = None,
    env_items: EnvOpt = None,
    env_file: EnvFileOpt = None,
    dry_run: DryRunOpt = False,
    custom_profile: CustomProfileOpt = None,
) -> None:
    _run_native_interactive_command(
        ctx=ctx,
        harness="custom",
        messages=messages,
        profile=profile,
        model=model,
        agent_name=None,
        variant=None,
        session_mode=session_mode,
        disable_extensions=disable_extensions,
        title=title,
        cwd=cwd,
        read_roots=read_roots,
        write_roots=write_roots,
        env_items=env_items,
        env_file=env_file,
        dry_run=dry_run,
        provider_kwargs={"custom_profile": custom_profile},
    )


@app.callback()
def main(
    ctx: typer.Context,
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            help="Show the installed harnessbridge version and exit.",
            callback=lambda value: _version_callback(value),
            is_eager=True,
        ),
    ] = False,
    harness: Annotated[
        str | None,
        typer.Option(
            "--harness",
            help="Harness name: code, codex, copilot, opencode, pi, or custom.",
            hidden=True,
        ),
    ] = None,
    model: Annotated[
        str | None,
        typer.Option(
            "--model", help="Model name passed through to the harness CLI.", hidden=True
        ),
    ] = None,
    agent_name: Annotated[
        str | None,
        typer.Option(
            "--agent",
            help="Provider-specific agent name passed through to the harness CLI.",
            hidden=True,
        ),
    ] = None,
    variant: Annotated[
        str | None,
        typer.Option(
            "--variant",
            help=(
                "Normalized reasoning/model variant mapped per harness CLI. "
                "On PI this maps to --thinking."
            ),
            hidden=True,
        ),
    ] = None,
    disable_extensions: Annotated[
        bool | None,
        typer.Option(
            "--disable-extensions/--enable-extensions",
            help=(
                "Disable external extension/plugin discovery where the selected "
                "harness supports it."
            ),
            hidden=True,
        ),
    ] = None,
    session_mode: Annotated[
        SessionMode | None,
        typer.Option(
            "--session-mode",
            help=(
                "Session accounting owner: harnessbridge records one-shot "
                "session usage, native leaves accounting to the underlying harness."
            ),
            hidden=True,
        ),
    ] = None,
    title: Annotated[
        str | None,
        typer.Option(
            "--title",
            help="Optional provider session title or"
            " harnessbridge-managed session label.",
            hidden=True,
        ),
    ] = None,
    codex_sandbox: Annotated[
        str | None,
        typer.Option("--codex-sandbox", help="Codex sandbox policy.", hidden=True),
    ] = None,
    codex_profile: Annotated[
        str | None,
        typer.Option(
            "--codex-profile", help="Codex configuration profile.", hidden=True
        ),
    ] = None,
    codex_add_dirs: Annotated[
        list[str] | None,
        typer.Option(
            "--codex-add-dir", help="Extra directory for Codex sandbox.", hidden=True
        ),
    ] = None,
    codex_config_overrides: Annotated[
        list[str] | None,
        typer.Option(
            "--codex-config-override",
            help="Codex config override KEY=VALUE.",
            hidden=True,
        ),
    ] = None,
    codex_dangerously_bypass_approvals_and_sandbox: Annotated[
        bool | None,
        typer.Option(
            "--codex-dangerously-bypass/--no-codex-dangerously-bypass",
            help="Bypass Codex approvals and sandbox (dangerous).",
            hidden=True,
        ),
    ] = None,
    copilot_permission_preset: Annotated[
        str | None,
        typer.Option(
            "--copilot-permission-preset",
            help="Copilot permission preset: default, allow-all-tools, or allow-all.",
            hidden=True,
        ),
    ] = None,
    copilot_add_dirs: Annotated[
        list[str] | None,
        typer.Option(
            "--copilot-add-dir",
            help="Additional directory to expose to Copilot. Repeatable.",
            hidden=True,
        ),
    ] = None,
    copilot_allow_all_paths: Annotated[
        bool | None,
        typer.Option(
            "--copilot-allow-all-paths/--no-copilot-allow-all-paths",
            help="Allow or deny unrestricted path access for Copilot.",
            hidden=True,
        ),
    ] = None,
    copilot_allow_tools: Annotated[
        list[str] | None,
        typer.Option(
            "--copilot-allow-tool",
            help="Tool permission to allow for Copilot. Repeatable.",
            hidden=True,
        ),
    ] = None,
    copilot_deny_tools: Annotated[
        list[str] | None,
        typer.Option(
            "--copilot-deny-tool",
            help="Tool permission to deny for Copilot. Repeatable.",
            hidden=True,
        ),
    ] = None,
    copilot_allow_urls: Annotated[
        list[str] | None,
        typer.Option(
            "--copilot-allow-url",
            help="URL pattern to allow for Copilot. Repeatable.",
            hidden=True,
        ),
    ] = None,
    copilot_deny_urls: Annotated[
        list[str] | None,
        typer.Option(
            "--copilot-deny-url",
            help="URL pattern to deny for Copilot. Repeatable.",
            hidden=True,
        ),
    ] = None,
    copilot_allow_all_urls: Annotated[
        bool | None,
        typer.Option(
            "--copilot-allow-all-urls/--no-copilot-allow-all-urls",
            help="Allow or deny unrestricted URL access for Copilot.",
            hidden=True,
        ),
    ] = None,
    copilot_continue: Annotated[
        bool | None,
        typer.Option(
            "--copilot-continue/--no-copilot-continue",
            help="Resume the latest Copilot session instead of starting fresh.",
            hidden=True,
        ),
    ] = None,
    copilot_resume: Annotated[
        str | None,
        typer.Option(
            "--copilot-resume",
            help="Resume a Copilot session by id, or use 'picker' / 'continue'.",
            hidden=True,
        ),
    ] = None,
    opencode_auto_title: Annotated[
        bool | None,
        typer.Option(
            "--opencode-auto-title/--no-opencode-auto-title",
            help="Enable or disable automatic OpenCode session title generation.",
            hidden=True,
        ),
    ] = None,
    opencode_title_prefix: Annotated[
        str | None,
        typer.Option(
            "--opencode-title-prefix",
            help="Prefix used for OpenCode-generated session titles.",
            hidden=True,
        ),
    ] = None,
    opencode_disable_prune: Annotated[
        bool | None,
        typer.Option(
            "--opencode-disable-prune/--no-opencode-disable-prune",
            help="Control OPENCODE_DISABLE_PRUNE for the opencode harness.",
            hidden=True,
        ),
    ] = None,
    opencode_disable_autocompact: Annotated[
        bool | None,
        typer.Option(
            "--opencode-disable-autocompact/--no-opencode-disable-autocompact",
            help="Control OPENCODE_DISABLE_AUTOCOMPACT for the opencode harness.",
            hidden=True,
        ),
    ] = None,
    opencode_disable_claude_code_skills: Annotated[
        bool | None,
        typer.Option(
            "--opencode-disable-claude-code-skills/--no-opencode-disable-claude-code-skills",
            help=(
                "Control OPENCODE_DISABLE_CLAUDE_CODE_SKILLS for the opencode harness."
            ),
            hidden=True,
        ),
    ] = None,
    opencode_disable_default_plugins: Annotated[
        bool | None,
        typer.Option(
            "--opencode-disable-default-plugins/--no-opencode-disable-default-plugins",
            help="Control OPENCODE_DISABLE_DEFAULT_PLUGINS for the opencode harness.",
            hidden=True,
        ),
    ] = None,
    opencode_permission_json: Annotated[
        str | None,
        typer.Option(
            "--opencode-permission-json",
            help="Pass OpenCode permission JSON through to OPENCODE_PERMISSION.",
            hidden=True,
        ),
    ] = None,
    pi_provider: Annotated[
        str | None,
        typer.Option(
            "--pi-provider",
            "--provider",
            help="PI provider name forwarded via --provider.",
            hidden=True,
        ),
    ] = None,
    pi_thinking: Annotated[
        str | None,
        typer.Option(
            "--pi-thinking",
            help=(
                "Legacy PI thinking alias: off, minimal, low, medium, high, "
                "or xhigh. Prefer --variant."
            ),
            hidden=True,
        ),
    ] = None,
    pi_tools: Annotated[
        list[str] | None,
        typer.Option(
            "--pi-tool",
            "--pi-tools",
            help=(
                "PI tool to enable. Repeatable; forwarded as a comma-separated "
                "--tools list."
            ),
            hidden=True,
        ),
    ] = None,
    pi_no_tools: Annotated[
        bool | None,
        typer.Option(
            "--pi-no-tools/--no-pi-no-tools",
            help="Enable or disable PI built-in tools.",
            hidden=True,
        ),
    ] = None,
    pi_session_dir: Annotated[
        Path | None,
        typer.Option(
            "--pi-session-dir",
            help="PI session storage directory.",
            hidden=True,
        ),
    ] = None,
    pi_continue: Annotated[
        bool | None,
        typer.Option(
            "--pi-continue/--no-pi-continue",
            help="Continue the latest PI session.",
            hidden=True,
        ),
    ] = None,
    pi_resume: Annotated[
        str | None,
        typer.Option(
            "--pi-resume",
            help="Resume a specific PI session target or partial id.",
            hidden=True,
        ),
    ] = None,
    pi_offline: Annotated[
        bool | None,
        typer.Option(
            "--pi-offline/--no-pi-offline",
            help="Enable or disable PI offline startup mode.",
            hidden=True,
        ),
    ] = None,
    config_profile: Annotated[
        str | None,
        typer.Option(
            "--profile",
            help="Harnessbridge config profile from profiles/<name>.toml.",
            hidden=True,
        ),
    ] = None,
    config_file: Annotated[
        Path | None,
        typer.Option("--config-file", help="Override the default config file path."),
    ] = None,
    cwd: Annotated[
        Path | None,
        typer.Option(
            "--cwd", help="Working directory for the child process.", hidden=True
        ),
    ] = None,
    read_roots: Annotated[
        list[str] | None,
        typer.Option(
            "--read-root",
            help=(
                "Additional readable workspace roots to record in preview "
                "and run metadata."
            ),
            hidden=True,
        ),
    ] = None,
    write_roots: Annotated[
        list[str] | None,
        typer.Option(
            "--write-root",
            help=(
                "Explicit writable workspace roots to record in preview and "
                "run metadata."
            ),
            hidden=True,
        ),
    ] = None,
    timeout: Annotated[
        float | None,
        typer.Option("--timeout", help="Hard runtime timeout in seconds.", hidden=True),
    ] = None,
    done_file: Annotated[
        Path | None,
        typer.Option(
            "--done-file",
            help="Optional sentinel file path for fallback completion detection.",
            hidden=True,
        ),
    ] = None,
    prompt_template_file: Annotated[
        Path | None,
        typer.Option(
            "--prompt-template-file",
            help=(
                "Optional Markdown/text template file used to wrap the prompt "
                "before execution."
            ),
            hidden=True,
        ),
    ] = None,
    artifact_dir: Annotated[
        Path | None,
        typer.Option(
            "--artifact-dir",
            help="Write a one-shot artifact bundle under this directory.",
            hidden=True,
        ),
    ] = None,
    transcript_dir: Annotated[
        Path | None,
        typer.Option(
            "--transcript-dir",
            help="Write stdout, stderr, and event transcripts under this directory.",
            hidden=True,
        ),
    ] = None,
    stdout_transcript_path: Annotated[
        Path | None,
        typer.Option(
            "--stdout-transcript",
            help="Write raw stdout lines to this transcript file.",
            hidden=True,
        ),
    ] = None,
    stderr_transcript_path: Annotated[
        Path | None,
        typer.Option(
            "--stderr-transcript",
            help="Write raw stderr lines to this transcript file.",
            hidden=True,
        ),
    ] = None,
    event_transcript_path: Annotated[
        Path | None,
        typer.Option(
            "--event-transcript",
            help="Write structured runtime events and state changes to this file.",
            hidden=True,
        ),
    ] = None,
    result_file: Annotated[
        Path | None,
        typer.Option(
            "--result-file",
            help="Write the final normalized RunResult JSON to this file.",
            hidden=True,
        ),
    ] = None,
    save_final_message_path: Annotated[
        Path | None,
        typer.Option(
            "--save-final-message",
            help="Write the final message or best fallback text to this file.",
            hidden=True,
        ),
    ] = None,
    markdown_report_path: Annotated[
        Path | None,
        typer.Option(
            "--markdown-report",
            help="Write a Markdown report with summary, metadata, and outputs.",
            hidden=True,
        ),
    ] = None,
    capture_strategy: Annotated[
        CaptureStrategy | None,
        typer.Option(
            "--capture-strategy",
            help="Output capture mode: full, tail, or off.",
            hidden=True,
        ),
    ] = None,
    max_stdout_bytes: Annotated[
        int | None,
        typer.Option(
            "--max-stdout-bytes", help="Cap captured stdout bytes.", hidden=True
        ),
    ] = None,
    max_stderr_bytes: Annotated[
        int | None,
        typer.Option(
            "--max-stderr-bytes", help="Cap captured stderr bytes.", hidden=True
        ),
    ] = None,
    max_combined_output_bytes: Annotated[
        int | None,
        typer.Option(
            "--max-combined-output-bytes",
            help="Cap captured stdout and stderr bytes combined.",
            hidden=True,
        ),
    ] = None,
    collect_events: Annotated[
        bool | None,
        typer.Option(
            "--collect-events/--no-collect-events",
            help="Collect parsed runtime events in the final result.",
            hidden=True,
        ),
    ] = None,
    event_filter: Annotated[
        str | None,
        typer.Option(
            "--event-filter",
            help="Comma-delimited structured event types to include.",
            hidden=True,
        ),
    ] = None,
    show_events: Annotated[
        bool,
        typer.Option(
            "--show-events/--no-show-events",
            help="Render structured events in human output.",
            hidden=True,
        ),
    ] = False,
    hide_stdout: Annotated[
        bool,
        typer.Option(
            "--hide-stdout/--show-stdout",
            help="Suppress stdout output in event-heavy workflows.",
            hidden=True,
        ),
    ] = False,
    env_items: Annotated[
        list[str] | None,
        typer.Option(
            "--env",
            help="Override or add an environment variable using KEY=VALUE.",
            hidden=True,
        ),
    ] = None,
    env_file: Annotated[
        Path | None,
        typer.Option(
            "--env-file",
            help="Read environment overrides from a newline-delimited KEY=VALUE file.",
            hidden=True,
        ),
    ] = None,
    output_mode: Annotated[
        OutputMode | None,
        typer.Option(
            "--output",
            help=(
                "Result output mode: human, json, jsonl, markdown, raw, "
                "final-message, shell-command, or quiet."
            ),
            hidden=True,
        ),
    ] = None,
    view_mode: Annotated[
        OutputView | None,
        typer.Option(
            "--view",
            help=(
                "Human/markdown presentation preset: compact, standard, or audit. "
                "Audit implies verbose detail and event rendering."
            ),
            hidden=True,
        ),
    ] = None,
    json_output: Annotated[
        bool | None,
        typer.Option(
            "--json/--no-json",
            help="Print structured JSON to stdout.",
        ),
    ] = None,
    live_output: Annotated[
        bool,
        typer.Option(
            "--live",
            help="Render agent progress while the child process is still running.",
            hidden=True,
        ),
    ] = False,
    live_view: Annotated[
        LiveView | None,
        typer.Option(
            "--live-view",
            help=(
                "Live stream renderer: spinner, events, or presentation. "
                "Passing this option implies --live."
            ),
            hidden=True,
        ),
    ] = None,
    present_live: Annotated[
        bool,
        typer.Option(
            "--present-live",
            help=(
                "Shortcut for --live --live-view presentation. "
                "Presentation output streams to stderr."
            ),
            hidden=True,
        ),
    ] = False,
    live_style: Annotated[
        LiveStyle,
        typer.Option(
            "--live-style",
            help="Presentation style: plain or rich.",
            hidden=True,
        ),
    ] = "plain",
    live_max_steps: Annotated[
        int,
        typer.Option(
            "--live-max-steps",
            min=1,
            help="Maximum number of completed items retained in live presentation.",
            hidden=True,
        ),
    ] = 12,
    live_include_stdout: Annotated[
        bool,
        typer.Option(
            "--live-include-stdout/--no-live-include-stdout",
            help="Include raw stdout snippets in live presentation mode.",
            hidden=True,
        ),
    ] = False,
    rich_output: Annotated[
        bool | None,
        typer.Option(
            "--rich/--no-rich",
            help=(
                "Use optional rich-based human rendering. When omitted, rich is "
                "used automatically for human output on TTYs when installed."
            ),
            hidden=True,
        ),
    ] = None,
    verbosity: Annotated[
        VerbosityMode,
        typer.Option(
            "--verbosity",
            help="Human output detail level: compact, normal, or verbose.",
            hidden=True,
        ),
    ] = "normal",
    verbose: Annotated[
        bool, typer.Option("--verbose", help="Enable debug logging.")
    ] = False,
) -> None:
    del version
    _configure_logging(verbose)
    ctx.obj = CLIOptions.from_callback(
        harness=harness,
        model=model,
        agent_name=agent_name,
        variant=variant,
        session_mode=session_mode,
        disable_extensions=disable_extensions,
        title=title,
        codex_sandbox=codex_sandbox,
        codex_profile=codex_profile,
        codex_add_dirs=list(codex_add_dirs) if codex_add_dirs else None,
        codex_config_overrides=_parse_key_value_items(
            codex_config_overrides, "codex-config-override"
        ),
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
        pi_session_dir=pi_session_dir,
        pi_continue=pi_continue,
        pi_resume=pi_resume,
        pi_offline=pi_offline,
        config_profile=config_profile,
        config_file=config_file,
        cwd=cwd,
        read_roots=read_roots,
        write_roots=write_roots,
        timeout=timeout,
        done_file=done_file,
        prompt_template_file=prompt_template_file,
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
        event_filter=event_filter,
        show_events=show_events,
        hide_stdout=hide_stdout,
        env_items=env_items,
        env_file=env_file,
        output_mode=output_mode,
        view_mode=view_mode,
        json_output=json_output,
        live_output=live_output,
        live_view=live_view,
        present_live=present_live,
        live_style=live_style,
        live_max_steps=live_max_steps,
        live_include_stdout=live_include_stdout,
        rich_output=rich_output,
        verbosity=verbosity,
        run_output_command=False,
        yes=False,
    )
    if ctx.invoked_subcommand is None:
        if not _interactive_stdio_available():
            typer.echo(ctx.get_help())
            typer.echo("Interactive shell requires a TTY.", err=True)
            raise typer.Exit(code=2)
        _launch_shell(options=ctx.obj)


@opencode_sessions_app.command("list")
def opencode_sessions_list_command(
    ctx: typer.Context,
    max_count: Annotated[
        int | None,
        typer.Option(
            "--max-count", help="Limit the number of OpenCode sessions returned."
        ),
    ] = None,
) -> None:
    _session_commands.opencode_sessions_list(
        ctx=ctx,
        max_count=max_count,
        options_from_context=_options_from_context,
        list_opencode_sessions=_list_opencode_sessions,
        emit_error=_emit_error,
        utility_json_requested=_utility_json_requested,
        opencode_session_payload=_opencode_session_payload,
    )


@sessions_app.command("path")
def harnessbridge_sessions_path_command(ctx: typer.Context) -> None:
    _session_commands.harnessbridge_sessions_path(
        ctx=ctx,
        options_from_context=_options_from_context,
        utility_json_requested=_utility_json_requested,
    )


@opencode_sessions_app.command("delete")
def opencode_sessions_delete_command(
    ctx: typer.Context,
    session_id: Annotated[
        str, typer.Argument(..., help="OpenCode session id to delete.")
    ],
    yes: Annotated[
        bool,
        typer.Option(
            "--yes",
            help="Confirm destructive deletion without prompting.",
        ),
    ] = False,
) -> None:
    _session_commands.opencode_sessions_delete(
        ctx=ctx,
        session_id=session_id,
        yes=yes,
        options_from_context=_options_from_context,
        delete_opencode_session=_delete_opencode_session,
        emit_error=_emit_error,
        utility_json_requested=_utility_json_requested,
    )


@opencode_sessions_app.command("clear")
def opencode_sessions_clear_command(
    ctx: typer.Context,
    prefix: Annotated[
        str,
        typer.Option(
            "--prefix",
            help="Delete only sessions whose title matches this prefix.",
        ),
    ],
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help="Require the exact harnessbridge auto-title prefix format.",
        ),
    ] = False,
    yes: Annotated[
        bool,
        typer.Option(
            "--yes",
            help="Confirm destructive deletion without prompting.",
        ),
    ] = False,
) -> None:
    _clear_opencode_sessions(ctx, prefix=prefix, strict=strict, yes=yes)


@opencode_sessions_app.command("clear-harnessbridge")
def opencode_sessions_clear_harnessbridge_command(
    ctx: typer.Context,
    prefix: Annotated[
        str | None,
        typer.Option(
            "--prefix",
            help="Override the configured OpenCode title prefix.",
        ),
    ] = None,
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help="Require the exact harnessbridge auto-title prefix format.",
        ),
    ] = False,
    yes: Annotated[
        bool,
        typer.Option(
            "--yes",
            help="Confirm destructive deletion without prompting.",
        ),
    ] = False,
) -> None:
    _session_commands.opencode_sessions_clear_harnessbridge(
        ctx=ctx,
        prefix=prefix,
        strict=strict,
        yes=yes,
        options_from_context=_options_from_context,
        resolved_opencode_title_prefix=_resolved_opencode_title_prefix,
        emit_error=_emit_error,
        utility_json_requested=_utility_json_requested,
        clear_opencode_sessions=_clear_opencode_sessions,
    )


@copilot_sessions_app.command("list")
def copilot_sessions_list_command(
    ctx: typer.Context,
    max_count: Annotated[
        int | None,
        typer.Option(
            "--max-count", help="Limit the number of Copilot sessions returned."
        ),
    ] = None,
) -> None:
    _session_commands.copilot_sessions_list(
        ctx=ctx,
        max_count=max_count,
        options_from_context=_options_from_context,
        list_copilot_sessions=_list_copilot_sessions,
        resolved_copilot_home=_resolved_copilot_home,
        emit_error=_emit_error,
        utility_json_requested=_utility_json_requested,
        copilot_session_payload=_copilot_session_payload,
    )


@copilot_sessions_app.command("delete")
def copilot_sessions_delete_command(
    ctx: typer.Context,
    session_id: Annotated[
        str, typer.Argument(..., help="Copilot session id to delete.")
    ],
    yes: Annotated[
        bool,
        typer.Option(
            "--yes",
            help="Confirm destructive deletion without prompting.",
        ),
    ] = False,
) -> None:
    _session_commands.copilot_sessions_delete(
        ctx=ctx,
        session_id=session_id,
        yes=yes,
        options_from_context=_options_from_context,
        delete_copilot_session=_delete_copilot_session,
        resolved_copilot_home=_resolved_copilot_home,
        emit_error=_emit_error,
        utility_json_requested=_utility_json_requested,
    )


@copilot_sessions_app.command("clear")
def copilot_sessions_clear_command(
    ctx: typer.Context,
    prefix: Annotated[
        str,
        typer.Option(
            "--prefix",
            help="Delete only Copilot sessions whose title matches this prefix.",
        ),
    ],
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help="Require the exact harnessbridge auto-title prefix format.",
        ),
    ] = False,
    yes: Annotated[
        bool,
        typer.Option(
            "--yes",
            help="Confirm destructive deletion without prompting.",
        ),
    ] = False,
) -> None:
    _clear_copilot_sessions(ctx, prefix=prefix, strict=strict, yes=yes)


@copilot_sessions_app.command("clear-harnessbridge")
def copilot_sessions_clear_harnessbridge_command(
    ctx: typer.Context,
    prefix: Annotated[
        str | None,
        typer.Option(
            "--prefix",
            help="Override the configured Copilot title prefix.",
        ),
    ] = None,
    strict: Annotated[
        bool,
        typer.Option(
            "--strict",
            help="Require the exact harnessbridge auto-title prefix format.",
        ),
    ] = False,
    yes: Annotated[
        bool,
        typer.Option(
            "--yes",
            help="Confirm destructive deletion without prompting.",
        ),
    ] = False,
) -> None:
    _session_commands.copilot_sessions_clear_harnessbridge(
        ctx=ctx,
        prefix=prefix,
        strict=strict,
        yes=yes,
        options_from_context=_options_from_context,
        resolved_copilot_title_prefix=_resolved_copilot_title_prefix,
        emit_error=_emit_error,
        utility_json_requested=_utility_json_requested,
        clear_copilot_sessions=_clear_copilot_sessions,
    )


def _should_use_rich_output(options: CLIOptions, output_mode: str) -> bool:
    return _should_use_rich_output_impl(
        options,
        output_mode,
        rich_available=rich_available,
        stdout=sys.stdout,
    )


def _launch_shell(*, options: CLIOptions, thread_auto: bool | None = None) -> None:
    try:
        raise typer.Exit(code=_run_shell(options, thread_auto=thread_auto))
    except HarnessError as exc:
        _emit_error(str(exc), json_output=False)
        raise typer.Exit(code=1) from exc


def _interactive_stdio_available() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def cli_main() -> None:
    app()


def _version_callback(value: bool) -> None:
    if not value:
        return
    typer.echo(__version__)
    raise typer.Exit()


def _configure_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )


if __name__ == "__main__":
    cli_main()


def _utility_json_requested(options: CLIOptions) -> bool:
    return _json_requested(options)


def _opencode_session_payload(session: Any) -> dict[str, object]:
    return _opencode_session_payload_impl(session)


def _copilot_session_payload(session: Any) -> dict[str, object]:
    return _copilot_session_payload_impl(session)


def _clear_opencode_sessions(
    ctx: typer.Context,
    *,
    prefix: str,
    strict: bool,
    yes: bool,
) -> None:
    _session_commands.clear_opencode_sessions(
        ctx=ctx,
        prefix=prefix,
        strict=strict,
        yes=yes,
        options_from_context=_options_from_context,
        list_opencode_sessions=_list_opencode_sessions,
        delete_opencode_session=_delete_opencode_session,
        opencode_session_matches_prefix=_opencode_session_matches_prefix,
        utility_json_requested=_utility_json_requested,
        opencode_session_payload=_opencode_session_payload,
        emit_error=_emit_error,
    )


def _clear_copilot_sessions(
    ctx: typer.Context,
    *,
    prefix: str,
    strict: bool,
    yes: bool,
) -> None:
    _session_commands.clear_copilot_sessions(
        ctx=ctx,
        prefix=prefix,
        strict=strict,
        yes=yes,
        options_from_context=_options_from_context,
        resolved_copilot_home=_resolved_copilot_home,
        list_copilot_sessions=_list_copilot_sessions,
        delete_copilot_session=_delete_copilot_session,
        copilot_session_matches_prefix=_copilot_session_matches_prefix,
        utility_json_requested=_utility_json_requested,
        copilot_session_payload=_copilot_session_payload,
        emit_error=_emit_error,
    )
