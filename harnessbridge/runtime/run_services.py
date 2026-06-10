from __future__ import annotations

from dataclasses import asdict, dataclass

from harnessbridge.cli.cli_artifacts import ArtifactDestinations
from harnessbridge.cli.cli_options import CLIOptions, path_text
from harnessbridge.config import MergedConfig, load_merged_config
from harnessbridge.errors import LaunchError
from harnessbridge.models import PreviewResult, RunResult
from harnessbridge.runtime._internal_supervisor import (
    build_dry_run_payload,
    build_preview,
    prepare_run,
    run_once,
)
from harnessbridge.runtime.native_launch import (
    PreparedNativeCommand,
    prepare_native_interactive_command,
    run_native_command,
)
from harnessbridge.runtime.options import run_options_from_cli
from harnessbridge.slash_prompts import (
    SlashPromptDefinition,
    SlashPromptExpansionResult,
    discover_slash_prompts,
    expand_slash_prompts,
    list_slash_prompt_definitions,
    resolve_slash_prompt,
)


@dataclass(slots=True, frozen=True)
class PromptTestResult:
    definition: SlashPromptDefinition
    expansion: SlashPromptExpansionResult


def prompt_run_from_cli_options(
    options: CLIOptions,
    *,
    prompt_text: str,
    prompt_args: tuple[str, ...] = (),
    harness: str | None = None,
) -> RunResult:
    artifacts = ArtifactDestinations(
        stdout_transcript_path=None,
        stderr_transcript_path=None,
        event_transcript_path=None,
        result_file_path=None,
        final_message_file_path=None,
        markdown_report_path=None,
    )
    return run_once(
        prompt=prompt_text,
        prompt_args=prompt_args,
        capture_output=True,
        live_output=options.live_output,
        **options.execution_kwargs(harness=harness, artifacts=artifacts),
    )


def preview_from_cli_options(
    options: CLIOptions,
    *,
    prompt_text: str,
    prompt_args: tuple[str, ...] = (),
    harness: str | None = None,
) -> PreviewResult:
    return build_preview(
        prompt=prompt_text,
        prompt_args=prompt_args,
        live_output=options.live_output,
        **options.prepare_kwargs(harness=harness),
    )


def dry_run_payload_from_cli_options(
    options: CLIOptions,
    *,
    prompt_text: str,
    prompt_args: tuple[str, ...] = (),
    harness: str | None = None,
) -> dict[str, object]:
    if options.run_output_command:
        raise LaunchError("--dry-run cannot be combined with --run-output-command")
    prepared = prepare_run(
        prompt=prompt_text,
        prompt_args=prompt_args,
        live_output=options.live_output,
        **options.prepare_kwargs(harness=harness),
    )
    return build_dry_run_payload(prepared, original_prompt=prompt_text)


def prepare_native_from_cli_options(
    options: CLIOptions,
    *,
    harness: str,
    messages: tuple[str, ...] = (),
) -> PreparedNativeCommand:
    run_options = run_options_from_cli(
        options,
        harness=harness,
        collect_events=options.collect_events,
    )
    selection = run_options.selection
    process = run_options.process
    return prepare_native_interactive_command(
        harness=harness,
        messages=messages,
        config_file=process.config_file,
        config_profile=process.config_profile,
        cwd=process.cwd,
        env=process.env,
        model=selection.model,
        agent_name=selection.agent_name,
        variant=selection.variant,
        session_mode=selection.session_mode,
        disable_extensions=selection.disable_extensions,
        title=selection.title,
        read_roots=process.read_roots,
        write_roots=process.write_roots,
        provider_kwargs=asdict(run_options.provider),
    )


def merged_config_from_cli_options(
    options: CLIOptions,
    *,
    harness: str | None = None,
) -> MergedConfig:
    return load_merged_config(
        config_file=path_text(options.config_file),
        config_profile=options.config_profile,
        harness=harness if harness is not None else options.harness,
    )


def list_prompts_from_cli_options(
    options: CLIOptions,
    *,
    harness: str | None = None,
) -> tuple[SlashPromptDefinition, ...]:
    return list_slash_prompt_definitions(
        merged_config_from_cli_options(options, harness=harness)
    )


def show_prompt_from_cli_options(
    options: CLIOptions,
    *,
    name: str,
    harness: str | None = None,
) -> SlashPromptDefinition:
    merged_config = merged_config_from_cli_options(options, harness=harness)
    definition = resolve_slash_prompt(name, merged_config=merged_config)
    if definition is None:
        raise LaunchError(f"Unknown slash prompt '/{name}'.")
    return definition


def test_prompt_from_cli_options(
    options: CLIOptions,
    *,
    name: str,
    args: tuple[str, ...] = (),
    harness: str | None = None,
) -> PromptTestResult:
    merged_config = merged_config_from_cli_options(options, harness=harness)
    definition = resolve_slash_prompt(name, merged_config=merged_config)
    if definition is None:
        raise LaunchError(f"Unknown slash prompt '/{name}'.")
    invocation = "/" + name
    if args:
        invocation += " " + " ".join(args)
    expansion = expand_slash_prompts(
        invocation + "\n",
        slash_prompt_files=discover_slash_prompts(merged_config),
    )
    return PromptTestResult(definition=definition, expansion=expansion)


__all__ = [
    "PromptTestResult",
    "dry_run_payload_from_cli_options",
    "list_prompts_from_cli_options",
    "merged_config_from_cli_options",
    "prepare_native_from_cli_options",
    "preview_from_cli_options",
    "prompt_run_from_cli_options",
    "run_native_command",
    "show_prompt_from_cli_options",
    "test_prompt_from_cli_options",
]
