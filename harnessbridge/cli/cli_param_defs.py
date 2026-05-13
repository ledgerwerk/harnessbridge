from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from harnessbridge.cli.cli_options import (
    LiveStyle,
    LiveView,
    OutputMode,
    OutputView,
    VerbosityMode,
)
from harnessbridge.models import CaptureStrategy, SessionMode

RUN_PANEL = "Run selection"
PROCESS_PANEL = "Process/runtime"
OUTPUT_PANEL = "Output"
ARTIFACT_PANEL = "Artifacts"
CAPTURE_PANEL = "Capture"
PRESENTATION_PANEL = "Presentation"

# --- Run selection ---

HarnessOpt = Annotated[
    str | None,
    typer.Option(
        "--harness",
        help="Harness name: codex, copilot, opencode, or pi.",
        rich_help_panel=RUN_PANEL,
    ),
]

ModelOpt = Annotated[
    str | None,
    typer.Option(
        "--model",
        help="Model name passed through to the harness CLI.",
        rich_help_panel=RUN_PANEL,
    ),
]

AgentOpt = Annotated[
    str | None,
    typer.Option(
        "--agent",
        help="Provider-specific agent name passed through to the harness CLI.",
        rich_help_panel=RUN_PANEL,
    ),
]

VariantOpt = Annotated[
    str | None,
    typer.Option(
        "--variant",
        help=(
            "Normalized reasoning/model variant mapped per harness CLI. "
            "On PI this maps to --thinking."
        ),
        rich_help_panel=RUN_PANEL,
    ),
]

SessionModeOpt = Annotated[
    SessionMode | None,
    typer.Option(
        "--session-mode",
        help=(
            "Preferred shared session lifecycle control: transient leaves no "
            "session behind, persistent keeps or reuses session state."
        ),
        rich_help_panel=RUN_PANEL,
    ),
]

DisableExtensionsOpt = Annotated[
    bool | None,
    typer.Option(
        "--disable-extensions/--enable-extensions",
        help=(
            "Disable external extension/plugin discovery where the selected harness "
            "supports it. No-op for harnesses without an equivalent."
        ),
        rich_help_panel=RUN_PANEL,
    ),
]

TitleOpt = Annotated[
    str | None,
    typer.Option(
        "--title",
        help="Optional provider session title or harnessbridge-managed session label.",
        rich_help_panel=RUN_PANEL,
    ),
]

ConfigProfileOpt = Annotated[
    str | None,
    typer.Option(
        "--profile",
        help="Harnessbridge config profile from profiles/<name>.toml.",
        rich_help_panel=RUN_PANEL,
    ),
]

# --- Process/runtime ---

CwdOpt = Annotated[
    Path | None,
    typer.Option(
        "--cwd",
        help="Working directory for the child process.",
        rich_help_panel=PROCESS_PANEL,
    ),
]

TimeoutOpt = Annotated[
    float | None,
    typer.Option(
        "--timeout",
        help="Hard runtime timeout in seconds.",
        rich_help_panel=PROCESS_PANEL,
    ),
]

DoneFileOpt = Annotated[
    Path | None,
    typer.Option(
        "--done-file",
        help="Optional sentinel file path for fallback completion detection.",
        rich_help_panel=PROCESS_PANEL,
    ),
]

PromptTemplateFileOpt = Annotated[
    Path | None,
    typer.Option(
        "--prompt-template-file",
        help="Optional Markdown/text template file used to wrap the prompt"
        " before execution.",
        rich_help_panel=PROCESS_PANEL,
    ),
]

ThreadFileOpt = Annotated[
    Path | None,
    typer.Option(
        "--thread",
        help="Markdown thread file to load before the run and append after completion.",
        rich_help_panel=PROCESS_PANEL,
    ),
]

ThreadMaxCharsOpt = Annotated[
    int | None,
    typer.Option(
        "--thread-max-chars",
        min=1,
        help="Maximum characters of existing thread context to inject into the prompt.",
        rich_help_panel=PROCESS_PANEL,
    ),
]

ReadRootsOpt = Annotated[
    list[str] | None,
    typer.Option(
        "--read-root",
        help="Additional readable workspace roots to record in preview"
        " and run metadata.",
        rich_help_panel=PROCESS_PANEL,
    ),
]

WriteRootsOpt = Annotated[
    list[str] | None,
    typer.Option(
        "--write-root",
        help="Explicit writable workspace roots to record in preview and run metadata.",
        rich_help_panel=PROCESS_PANEL,
    ),
]

EnvOpt = Annotated[
    list[str] | None,
    typer.Option(
        "--env",
        help="Override or add an environment variable using KEY=VALUE.",
        rich_help_panel=PROCESS_PANEL,
    ),
]

EnvFileOpt = Annotated[
    Path | None,
    typer.Option(
        "--env-file",
        help="Read environment overrides from a newline-delimited KEY=VALUE file.",
        rich_help_panel=PROCESS_PANEL,
    ),
]

DryRunOpt = Annotated[
    bool,
    typer.Option(
        "--dry-run",
        help=(
            "Resolve the provider command and environment, print them, and exit"
            " without launching the child process."
        ),
        rich_help_panel=PROCESS_PANEL,
    ),
]

# --- Artifacts ---

ArtifactDirOpt = Annotated[
    Path | None,
    typer.Option(
        "--artifact-dir",
        help="Write a one-shot artifact bundle under this directory.",
        rich_help_panel=ARTIFACT_PANEL,
    ),
]

TranscriptDirOpt = Annotated[
    Path | None,
    typer.Option(
        "--transcript-dir",
        help="Write stdout, stderr, and event transcripts under this directory.",
        rich_help_panel=ARTIFACT_PANEL,
    ),
]

StdoutTranscriptOpt = Annotated[
    Path | None,
    typer.Option(
        "--stdout-transcript",
        help="Write raw stdout lines to this transcript file.",
        rich_help_panel=ARTIFACT_PANEL,
    ),
]

StderrTranscriptOpt = Annotated[
    Path | None,
    typer.Option(
        "--stderr-transcript",
        help="Write raw stderr lines to this transcript file.",
        rich_help_panel=ARTIFACT_PANEL,
    ),
]

EventTranscriptOpt = Annotated[
    Path | None,
    typer.Option(
        "--event-transcript",
        help="Write structured runtime events and state changes to this file.",
        rich_help_panel=ARTIFACT_PANEL,
    ),
]

ResultFileOpt = Annotated[
    Path | None,
    typer.Option(
        "--result-file",
        help="Write the final normalized RunResult JSON to this file.",
        rich_help_panel=ARTIFACT_PANEL,
    ),
]

SaveFinalMessageOpt = Annotated[
    Path | None,
    typer.Option(
        "--save-final-message",
        help="Write the final message or best fallback text to this file.",
        rich_help_panel=ARTIFACT_PANEL,
    ),
]

MarkdownReportOpt = Annotated[
    Path | None,
    typer.Option(
        "--markdown-report",
        help="Write a Markdown report with summary, metadata, and outputs.",
        rich_help_panel=ARTIFACT_PANEL,
    ),
]

# --- Capture ---

CaptureStrategyOpt = Annotated[
    CaptureStrategy | None,
    typer.Option(
        "--capture-strategy",
        help="Output capture mode: full, tail, or off.",
        rich_help_panel=CAPTURE_PANEL,
    ),
]

MaxStdoutBytesOpt = Annotated[
    int | None,
    typer.Option(
        "--max-stdout-bytes",
        help="Cap captured stdout bytes.",
        rich_help_panel=CAPTURE_PANEL,
    ),
]

MaxStderrBytesOpt = Annotated[
    int | None,
    typer.Option(
        "--max-stderr-bytes",
        help="Cap captured stderr bytes.",
        rich_help_panel=CAPTURE_PANEL,
    ),
]

MaxCombinedOutputBytesOpt = Annotated[
    int | None,
    typer.Option(
        "--max-combined-output-bytes",
        help="Cap captured stdout and stderr bytes combined.",
        rich_help_panel=CAPTURE_PANEL,
    ),
]

CollectEventsOpt = Annotated[
    bool | None,
    typer.Option(
        "--collect-events/--no-collect-events",
        help="Collect parsed runtime events in the final result.",
        rich_help_panel=CAPTURE_PANEL,
    ),
]

CollectUsageOpt = Annotated[
    bool | None,
    typer.Option(
        "--collect-usage/--no-collect-usage",
        help="Collect harness-reported token usage in the final result.",
        rich_help_panel=CAPTURE_PANEL,
    ),
]

EventFilterOpt = Annotated[
    str | None,
    typer.Option(
        "--event-filter",
        help="Comma-delimited structured event types to include.",
        rich_help_panel=CAPTURE_PANEL,
    ),
]

ShowEventsOpt = Annotated[
    bool,
    typer.Option(
        "--show-events/--no-show-events",
        help="Render structured events in human output.",
        rich_help_panel=CAPTURE_PANEL,
    ),
]

HideStdoutOpt = Annotated[
    bool,
    typer.Option(
        "--hide-stdout/--show-stdout",
        help="Suppress stdout output in event-heavy workflows.",
        rich_help_panel=CAPTURE_PANEL,
    ),
]

# --- Output/Presentation ---

OutputModeOpt = Annotated[
    OutputMode | None,
    typer.Option(
        "--output",
        help="Result output mode: human, json, jsonl, markdown, raw,"
        " final-message, shell-command, or quiet.",
        rich_help_panel=PRESENTATION_PANEL,
    ),
]

RunOutputCommandOpt = Annotated[
    bool,
    typer.Option(
        "--run-output-command",
        help=(
            "Extract one shell command from the model output and run it after "
            "confirmation."
        ),
        rich_help_panel=PRESENTATION_PANEL,
    ),
]

YesOpt = Annotated[
    bool,
    typer.Option(
        "--yes",
        help="Skip confirmation for --run-output-command.",
        rich_help_panel=PRESENTATION_PANEL,
    ),
]

ViewModeOpt = Annotated[
    OutputView | None,
    typer.Option(
        "--view",
        help="Human/markdown presentation preset: compact, standard, or audit.",
        rich_help_panel=PRESENTATION_PANEL,
    ),
]

JsonOutputOpt = Annotated[
    bool | None,
    typer.Option(
        "--json/--no-json",
        help="Print structured JSON to stdout.",
        rich_help_panel=PRESENTATION_PANEL,
    ),
]

LiveOutputOpt = Annotated[
    bool,
    typer.Option(
        "--live",
        help="Render agent progress while the child process is still running.",
        rich_help_panel=PRESENTATION_PANEL,
    ),
]

LiveViewOpt = Annotated[
    LiveView | None,
    typer.Option(
        "--live-view",
        help="Live stream renderer: spinner, events, or presentation. Implies --live.",
        rich_help_panel=PRESENTATION_PANEL,
    ),
]

PresentLiveOpt = Annotated[
    bool,
    typer.Option(
        "--present-live",
        help="Shortcut for --live --live-view presentation. Streams to stderr.",
        rich_help_panel=PRESENTATION_PANEL,
    ),
]

LiveStyleOpt = Annotated[
    LiveStyle,
    typer.Option(
        "--live-style",
        help="Presentation style: plain or rich.",
        rich_help_panel=PRESENTATION_PANEL,
    ),
]

LiveMaxStepsOpt = Annotated[
    int,
    typer.Option(
        "--live-max-steps",
        min=1,
        help="Maximum number of completed items retained in live presentation.",
        rich_help_panel=PRESENTATION_PANEL,
    ),
]

LiveIncludeStdoutOpt = Annotated[
    bool,
    typer.Option(
        "--live-include-stdout/--no-live-include-stdout",
        help="Include raw stdout snippets in live presentation mode.",
        rich_help_panel=PRESENTATION_PANEL,
    ),
]

RichOutputOpt = Annotated[
    bool | None,
    typer.Option(
        "--rich/--no-rich",
        help="Use optional rich-based human rendering.",
        rich_help_panel=PRESENTATION_PANEL,
    ),
]

VerbosityOpt = Annotated[
    VerbosityMode,
    typer.Option(
        "--verbosity",
        help="Human output detail level: compact, normal, or verbose.",
        rich_help_panel=PRESENTATION_PANEL,
    ),
]

# --- Provider-specific: Codex ---

CodexEphemeralOpt = Annotated[
    bool | None,
    typer.Option(
        "--ephemeral/--no-ephemeral",
        help="Enable or disable Codex ephemeral mode.",
        rich_help_panel=RUN_PANEL,
    ),
]

CodexSandboxOpt = Annotated[
    str | None,
    typer.Option(
        "--sandbox",
        "--codex-sandbox",
        help="Codex sandbox policy: e.g. 'read-only' or 'network-disabled'.",
        rich_help_panel=RUN_PANEL,
        hidden=False,
    ),
]

CodexProfileOpt = Annotated[
    str | None,
    typer.Option(
        "--codex-profile",
        help="Codex configuration profile to activate.",
        rich_help_panel=RUN_PANEL,
        hidden=False,
    ),
]

CustomProfileOpt = Annotated[
    str | None,
    typer.Option(
        "--custom-profile",
        help="Custom harness profile name from [harness.custom.profiles].",
        rich_help_panel=RUN_PANEL,
    ),
]

CodexAddDirsOpt = Annotated[
    list[str] | None,
    typer.Option(
        "--add-dir",
        "--codex-add-dir",
        help="Extra directory to mount into the Codex sandbox. Repeatable.",
        rich_help_panel=RUN_PANEL,
        hidden=False,
    ),
]

CodexConfigOverridesOpt = Annotated[
    list[str] | None,
    typer.Option(
        "--config-override",
        "--codex-config-override",
        help="Codex config override in KEY=VALUE form. Repeatable.",
        rich_help_panel=RUN_PANEL,
        hidden=False,
    ),
]

CodexDangerouslyBypassOpt = Annotated[
    bool | None,
    typer.Option(
        "--dangerously-bypass-approvals-and-sandbox/--no-dangerously-bypass-approvals-and-sandbox",
        "--codex-dangerously-bypass/--no-codex-dangerously-bypass",
        help="Bypass Codex approval prompts and sandbox (dangerous).",
        rich_help_panel=RUN_PANEL,
        hidden=False,
    ),
]

# --- Provider-specific: PI ---

PiProviderOpt = Annotated[
    str | None,
    typer.Option("--provider", help="PI provider name.", rich_help_panel=RUN_PANEL),
]

PiThinkingOpt = Annotated[
    str | None,
    typer.Option(
        "--thinking",
        help="PI thinking level: off, minimal, low, medium, high, or xhigh.",
        rich_help_panel=RUN_PANEL,
    ),
]

PiToolsOpt = Annotated[
    list[str] | None,
    typer.Option(
        "--tool",
        "--tools",
        help="PI tool to enable. Repeatable; forwarded as comma-separated --tools.",
        rich_help_panel=RUN_PANEL,
    ),
]

PiNoToolsOpt = Annotated[
    bool | None,
    typer.Option(
        "--no-tools/--with-tools",
        help="Disable or enable PI built-in tools.",
        rich_help_panel=RUN_PANEL,
    ),
]

PiNoSessionOpt = Annotated[
    bool | None,
    typer.Option(
        "--no-session/--session",
        help="Disable or enable PI session persistence.",
        rich_help_panel=RUN_PANEL,
    ),
]

PiSessionDirOpt = Annotated[
    Path | None,
    typer.Option(
        "--session-dir",
        help="PI session storage directory.",
        rich_help_panel=RUN_PANEL,
    ),
]

PiContinueOpt = Annotated[
    bool | None,
    typer.Option(
        "--continue/--no-continue",
        help="Continue the latest PI session.",
        rich_help_panel=RUN_PANEL,
    ),
]

PiResumeOpt = Annotated[
    str | None,
    typer.Option(
        "--resume",
        help="Resume a specific PI session target or partial id.",
        rich_help_panel=RUN_PANEL,
    ),
]

PiOfflineOpt = Annotated[
    bool | None,
    typer.Option(
        "--offline/--no-offline",
        help="Enable or disable PI offline startup mode.",
        rich_help_panel=RUN_PANEL,
    ),
]

# --- Prompt argument ---

PromptArg = Annotated[
    str | None,
    typer.Argument(help="Prompt text to execute. Omit to read stdin."),
]
