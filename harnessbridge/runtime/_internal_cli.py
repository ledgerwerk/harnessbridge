from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any, cast

import typer

from harnessbridge.adapters import get_harness, iter_harnesses, supported_harnesses
from harnessbridge.adapters.copilot_sessions import (
    list_sessions as list_copilot_sessions,
)
from harnessbridge.adapters.opencode_sessions import (
    list_sessions as list_opencode_sessions,
)
from harnessbridge.cli.cli_artifacts import (
    ArtifactDestinations,
    prepare_artifact_destinations,
    prepare_one_shot_artifact_layout,
    write_preview_artifacts,
    write_result_artifacts,
)
from harnessbridge.cli.cli_options import (
    CLIOptions,
    OutputMode,
    VerbosityMode,
    effective_live_view,
    effective_show_events,
    effective_verbosity,
    event_filter_set,
    json_requested,
    options_from_context,
    requested_output_mode,
    resolve_output_mode,
)
from harnessbridge.config import (
    RuntimeConfig,
    resolve_runtime_context,
)
from harnessbridge.errors import HarnessError, LaunchError
from harnessbridge.events import normalize_event
from harnessbridge.models import RunResult, RunStatus, RuntimeEventPayload
from harnessbridge.next_steps import extend_suggested_command_lines
from harnessbridge.rendering.cli import (
    LivePresentationRenderer,
    LiveRenderer,
    best_result_text,
    emit_final_message_result,
    emit_human_result,
    emit_raw_result,
    render_error_payload,
    render_jsonl_item,
    render_result_markdown,
)
from harnessbridge.rendering.common import event_matches_filter
from harnessbridge.rendering.json_payloads import render_payload_json
from harnessbridge.rendering.rich_optional import rich_available
from harnessbridge.rendering.shell_command import extract_shell_command
from harnessbridge.runtime._internal_supervisor import (
    build_dry_run_payload,
    build_preview,
    prepare_run,
    run_once,
    run_stream,
)
from harnessbridge.runtime.doctor import (
    build_doctor_payload,
    resolved_copilot_home,
)
from harnessbridge.runtime.live import (
    LiveRenderOptions,
)
from harnessbridge.runtime.live import (
    build_live_renderer as build_runtime_live_renderer,
)
from harnessbridge.runtime.registry import (
    cleanup_stale_runs,
    list_registered_runs,
    stop_registered_run,
)
from harnessbridge.utils import (
    read_prompt_sources,
    result_from_dict,
    result_to_dict,
)


def register_runtime_commands(app: typer.Typer) -> None:
    app.command("prompt", hidden=True)(prompt_command)
    app.command("file")(file_command)
    app.command("replay")(replay_command)
    app.command("harnesses")(harnesses_command)
    app.command("doctor")(doctor_command)
    app.command("ps")(ps_command)
    app.command("kill")(kill_command)
    app.command("cleanup")(cleanup_command)


def prompt_command(
    ctx: typer.Context,
    prompt: Annotated[str, typer.Argument(..., help="Prompt text to execute.")],
) -> None:
    run_prompt(ctx, prompt_text=prompt)


def file_command(
    ctx: typer.Context,
    files: Annotated[
        list[str],
        typer.Argument(
            ...,
            help=(
                "One or more files whose contents become the prompt. Use '-' for stdin."
            ),
        ),
    ],
) -> None:
    run_prompt(ctx, prompt_text=read_prompt_sources(files))


def replay_command(
    ctx: typer.Context,
    replay_file: Annotated[
        Path,
        typer.Argument(
            ...,
            help="Saved result JSON or event transcript JSONL to replay locally.",
        ),
    ],
) -> None:
    replay_file_command(ctx, replay_file)


def harnesses_command(ctx: typer.Context) -> None:
    payload = [harness_info(name) for name in supported_harnesses()]
    if json_requested(options_from_context(ctx)):
        typer.echo(json.dumps(payload))
        return
    for entry in payload:
        typer.echo(
            f"{entry['name']}: source={entry['source']} "
            f"available={entry['available']} "
            f"structured_output={entry['supports_structured_output']} "
            f"usage={entry['supports_usage']} "
            f"structured_output_mode={entry['structured_output_mode']} "
            f"live_events={entry['supports_live_events']} "
            f"sessions={entry['supports_sessions']} "
            f"final_message_file={entry['supports_final_message_file']} "
            f"completion_mode={entry['completion_mode']}"
        )
        if entry["completion_hint"] is not None:
            typer.echo(f"hint: {entry['completion_hint']}")


def doctor_command(ctx: typer.Context) -> None:
    options = options_from_context(ctx)
    payload = build_doctor_payload(
        options,
        supported_harnesses_fn=lambda: supported_harnesses(),
        get_harness_fn=lambda name: get_harness(name),
        list_opencode_sessions_fn=lambda **kwargs: list_opencode_sessions(**kwargs),
        list_copilot_sessions_fn=lambda **kwargs: list_copilot_sessions(**kwargs),
        resolved_copilot_home_fn=lambda current_options: resolved_copilot_home(
            current_options
        ),
    )
    if json_requested(options):
        typer.echo(json.dumps(payload))
    else:
        lines: list[str] = []
        for check in cast(list[dict[str, object]], payload["checks"]):
            status = "OK" if check["ok"] else "FAIL"
            lines.append(f"{status} {check['name']}: {check['message']}")
        extend_suggested_command_lines(
            lines,
            (
                ["harnessbridge harnesses", "harnessbridge config show"]
                if bool(payload["ok"])
                else ["harnessbridge config doctor", "harnessbridge config show"]
            ),
        )
        typer.echo("\n".join(lines))
    raise typer.Exit(code=0 if bool(payload["ok"]) else 1)


def ps_command(ctx: typer.Context) -> None:
    options = options_from_context(ctx)
    payload = [asdict(run) for run in list_registered_runs()]
    if json_requested(options):
        typer.echo(json.dumps(payload))
        return
    if not payload:
        typer.echo("no tracked runs")
        return
    for entry in payload:
        typer.echo(
            " ".join(
                [
                    entry["state"],
                    str(entry["run_id"]),
                    f"harness={entry['harness']}",
                    f"pid={entry['pid']}",
                    f"pgid={entry['pgid']}",
                    f"age={format_age_seconds(entry.get('age_seconds'))}",
                    f"cwd={entry['cwd'] or '-'}",
                ]
            )
        )


def kill_command(
    ctx: typer.Context,
    run_id: Annotated[str, typer.Argument(..., help="Tracked run id to stop.")],
) -> None:
    options = options_from_context(ctx)
    try:
        payload = stop_registered_run(run_id)
    except HarnessError as exc:
        emit_error(str(exc), json_output=json_requested(options))
        raise typer.Exit(code=1) from exc
    if json_requested(options):
        typer.echo(json.dumps(payload))
        return
    typer.echo(
        " ".join(
            [
                f"stopped {payload['run_id']}",
                f"state={payload['state']}",
                f"via {payload['stop_method']}",
                f"pid={payload['pid']}",
                f"pgid={payload['pgid']}",
            ]
        )
    )


def cleanup_command(
    ctx: typer.Context,
    stale: Annotated[
        bool,
        typer.Option(
            "--stale",
            help="Stop stale tracked runs and remove dead registry entries.",
        ),
    ] = False,
) -> None:
    options = options_from_context(ctx)
    if not stale:
        emit_error(
            "cleanup currently requires --stale.", json_output=json_requested(options)
        )
        raise typer.Exit(code=2)
    payload = cleanup_stale_runs()
    if json_requested(options):
        typer.echo(json.dumps(payload))
        return
    if not payload:
        typer.echo("no stale or dead runs found")
        return
    for entry in payload:
        typer.echo(
            " ".join(
                [
                    f"cleaned {entry['run_id']}",
                    f"state={entry['state']}",
                    f"via {entry['stop_method']}",
                    f"pid={entry['pid']}",
                    f"pgid={entry['pgid']}",
                ]
            )
        )


def run_prompt(
    ctx: typer.Context,
    *,
    prompt_text: str,
    harness: str | None = None,
) -> None:
    run_prompt_with_options(
        options_from_context(ctx), prompt_text=prompt_text, harness=harness
    )


def dry_run_with_options(
    options: CLIOptions,
    *,
    prompt_text: str,
    prompt_args: tuple[str, ...] = (),
    harness: str | None = None,
) -> None:
    resolved_output_mode = requested_output_mode(options)
    try:
        prepared = prepare_run(
            prompt=prompt_text,
            prompt_args=prompt_args,
            live_output=options.live_output,
            **options.prepare_kwargs(harness=harness),
        )
        resolved_output_mode = resolve_output_mode(
            options, prepared.runtime_config.json_output
        )
        if resolved_output_mode in {
            "jsonl",
            "raw",
            "final-message",
            "shell-command",
            "quiet",
        }:
            raise LaunchError(
                f"--dry-run cannot be combined with --output {resolved_output_mode}"
            )
        if options.run_output_command:
            raise LaunchError("--dry-run cannot be combined with --run-output-command")
        payload = build_dry_run_payload(prepared, original_prompt=prompt_text)
    except HarnessError as exc:
        emit_error(
            str(exc),
            json_output=resolved_output_mode == "json",
            jsonl_output=resolved_output_mode == "jsonl",
        )
        raise typer.Exit(code=1) from exc
    if resolved_output_mode == "json":
        typer.echo(render_payload_json(payload))
    else:
        typer.echo(
            render_dry_run_human(
                payload,
                verbosity=effective_verbosity(options),
            ).rstrip()
        )
    raise typer.Exit(code=0)


def run_prompt_with_options(
    options: CLIOptions,
    *,
    prompt_text: str,
    prompt_args: tuple[str, ...] = (),
    harness: str | None = None,
) -> None:
    resolved_output_mode = requested_output_mode(options)
    live_renderer: LiveRenderer | LivePresentationRenderer | None = None
    filter_set = event_filter_set(options)
    artifact_notices: list[str] = []
    show_events = effective_show_events(options)
    verbosity = effective_verbosity(options)

    try:
        artifact_layout = prepare_one_shot_artifact_layout(options.artifact_dir)
        artifact_destinations = prepare_artifact_destinations(
            artifact_dir=options.artifact_dir,
            transcript_dir=options.transcript_dir,
            stdout_transcript_path=options.stdout_transcript_path,
            stderr_transcript_path=options.stderr_transcript_path,
            event_transcript_path=options.event_transcript_path,
            result_file=options.result_file,
            save_final_message_path=options.save_final_message_path,
            markdown_report=options.markdown_report_path,
        )
        preview = (
            build_preview(
                prompt=prompt_text,
                prompt_args=prompt_args,
                live_output=options.live_output,
                **options.prepare_kwargs(harness=harness),
            )
            if artifact_layout is not None
            else None
        )
        runtime_config = resolve_runtime_context(
            **options.runtime_kwargs(harness=harness)
        ).runtime_config
        resolved_output_mode = resolve_output_mode(options, runtime_config.json_output)
        harness_impl = (
            get_harness(runtime_config.harness)
            if runtime_config.harness is not None
            else None
        )
        capabilities = harness_impl.capabilities() if harness_impl is not None else None
        structured_output = bool(
            capabilities is not None
            and capabilities.supports_structured_output
            and (capabilities.default_structured_output or options.live_output)
        )
        if options.live_output:
            live_renderer = build_live_renderer(
                options=options,
                live_view=effective_live_view(options),
                structured_output=structured_output,
                runtime_harness=runtime_config.harness,
                runtime_model=runtime_config.model,
                output_mode=resolved_output_mode,
                event_filter=filter_set,
            )
        structured_live_output = bool(options.live_output and structured_output)
        if resolved_output_mode == "jsonl":
            if preview is not None:
                write_preview_artifacts(
                    layout=artifact_layout,
                    prompt_text=preview.final_prompt,
                    preview_payload=preview.to_dict(),
                )
            raise typer.Exit(
                code=run_jsonl_prompt(
                    harness=harness,
                    prompt_text=prompt_text,
                    prompt_args=prompt_args,
                    options=options,
                    artifacts=artifact_destinations,
                    live_renderer=live_renderer,
                )
            )
        result = run_once(
            prompt=prompt_text,
            prompt_args=prompt_args,
            capture_output=True,
            live_output=options.live_output,
            on_stdout_line=live_renderer.on_stdout_line if live_renderer else None,
            on_stderr_line=live_renderer.on_stderr_line if live_renderer else None,
            on_event=live_renderer.on_event
            if live_renderer and structured_live_output
            else None,
            **options.execution_kwargs(
                harness=harness, artifacts=artifact_destinations
            ),
        )
    except HarnessError as exc:
        if live_renderer is not None:
            live_renderer.finish()
        emit_error(
            str(exc),
            json_output=resolved_output_mode == "json",
            jsonl_output=resolved_output_mode == "jsonl",
        )
        raise typer.Exit(code=1) from exc

    if live_renderer is not None:
        live_renderer.finish()
    payload = result_to_dict(result)
    try:
        artifact_notices = [
            *write_preview_artifacts(
                layout=artifact_layout,
                prompt_text=(
                    preview.final_prompt if preview is not None else prompt_text
                ),
                preview_payload=preview.to_dict() if preview is not None else {},
            ),
            *write_result_artifacts(
                result=result,
                payload=payload,
                artifacts=artifact_destinations,
            ),
        ]
    except HarnessError as exc:
        emit_error(
            str(exc),
            json_output=resolved_output_mode == "json",
            jsonl_output=False,
        )
        raise typer.Exit(code=1) from exc

    if options.run_output_command:
        raise typer.Exit(
            code=run_output_command_result(
                result,
                live_renderer,
                hide_stdout=options.hide_stdout,
                assume_yes=options.yes,
            )
        )

    if resolved_output_mode == "json":
        typer.echo(render_payload_json(payload))
    elif resolved_output_mode == "human":
        emit_human_result(
            result,
            runtime_config,
            live_renderer=live_renderer,
            structured_output=structured_output,
            show_events=show_events,
            event_filter=filter_set,
            hide_stdout=options.hide_stdout,
            use_rich=should_use_rich_output(options, resolved_output_mode),
            verbosity=verbosity,
            extra_notices=artifact_notices,
        )
    elif resolved_output_mode == "markdown":
        typer.echo(
            render_result_markdown(
                result,
                runtime_config,
                live_renderer=live_renderer,
                structured_output=structured_output,
                show_events=show_events,
                event_filter=filter_set,
                hide_stdout=options.hide_stdout,
                verbosity=verbosity,
                extra_notices=artifact_notices,
            ).rstrip()
        )
    elif resolved_output_mode == "raw":
        emit_raw_result(result, live_renderer, hide_stdout=options.hide_stdout)
    elif resolved_output_mode == "final-message":
        emit_final_message_result(
            result, live_renderer, hide_stdout=options.hide_stdout
        )
    elif resolved_output_mode == "shell-command":
        emit_shell_command_result(
            result,
            live_renderer,
            hide_stdout=options.hide_stdout,
        )

    raise typer.Exit(code=0 if result.status == RunStatus.SUCCEEDED else 1)


def run_jsonl_prompt(
    *,
    harness: str | None,
    prompt_text: str,
    prompt_args: tuple[str, ...],
    options: CLIOptions,
    artifacts: ArtifactDestinations,
    live_renderer: LiveRenderer | LivePresentationRenderer | None = None,
) -> int:
    exit_code = 1
    final_result: RunResult | None = None
    try:
        for item in run_stream(
            prompt=prompt_text,
            prompt_args=prompt_args,
            capture_output=True,
            live_output=options.live_output,
            **options.execution_kwargs(harness=harness, artifacts=artifacts),
        ):
            if live_renderer is not None:
                if item.kind == "stdout" and item.text is not None:
                    live_renderer.on_stdout_line(item.text)
                elif item.kind == "stderr" and item.text is not None:
                    live_renderer.on_stderr_line(item.text)
                elif item.kind == "event" and item.event is not None:
                    live_renderer.on_event(item.event, item.raw_line or "")
                elif item.kind == "state" and item.state is not None:
                    live_renderer.on_state(item.state)
            if stream_item_hidden(item, options):
                continue
            typer.echo(render_jsonl_item(item))
            if item.kind == "result" and item.result is not None:
                final_result = item.result
                exit_code = 0 if item.result.status == RunStatus.SUCCEEDED else 1
    finally:
        if live_renderer is not None:
            live_renderer.finish()
    if final_result is not None:
        write_result_artifacts(
            result=final_result,
            payload=result_to_dict(final_result),
            artifacts=artifacts,
        )
    return exit_code


def emit_shell_command_result(
    result: RunResult,
    live_renderer: LiveRenderer | LivePresentationRenderer | None,
    *,
    hide_stdout: bool,
) -> None:
    del live_renderer, hide_stdout
    try:
        command = _extract_shell_command_from_result(result)
    except LaunchError as exc:
        emit_error(str(exc), json_output=False)
        raise typer.Exit(code=1) from exc
    typer.echo(command)


def run_output_command_result(
    result: RunResult,
    live_renderer: LiveRenderer | LivePresentationRenderer | None,
    *,
    hide_stdout: bool,
    assume_yes: bool,
) -> int:
    del live_renderer, hide_stdout
    try:
        command = _extract_shell_command_from_result(result)
    except LaunchError as exc:
        emit_error(str(exc), json_output=False)
        return 1

    typer.echo("Command:", err=True)
    typer.echo(command, err=True)
    if not assume_yes:
        if not typer.confirm("Execute?", default=False, err=True):
            typer.echo("Command execution declined.", err=True)
            return 1
    completed = subprocess.run(["sh", "-c", command], check=False)
    return int(completed.returncode)


def _extract_shell_command_from_result(result: RunResult) -> str:
    if result.status != RunStatus.SUCCEEDED:
        raise LaunchError("Cannot extract shell command from failed run.")
    try:
        return extract_shell_command(best_result_text(result))
    except ValueError as exc:
        raise LaunchError(str(exc)) from exc


def build_live_renderer(
    *,
    options: CLIOptions,
    live_view: str,
    structured_output: bool,
    runtime_harness: str | None,
    runtime_model: str | None,
    output_mode: OutputMode,
    event_filter: frozenset[str] | None,
) -> LiveRenderer | LivePresentationRenderer:
    return build_runtime_live_renderer(
        options=LiveRenderOptions(
            hide_stdout=options.hide_stdout,
            live_style=options.live_style,
            live_max_steps=options.live_max_steps,
            live_include_stdout=options.live_include_stdout,
        ),
        live_view=live_view,
        structured_output=structured_output,
        runtime_harness=runtime_harness,
        runtime_model=runtime_model,
        output_mode=output_mode,
        event_filter=event_filter,
    )


def render_dry_run_human(
    payload: Mapping[str, object],
    *,
    verbosity: VerbosityMode = "normal",
) -> str:
    summary = cast(dict[str, object], payload.get("summary", {}))
    prepared = cast(dict[str, object], payload.get("prepared", {}))
    thread = cast(dict[str, object] | None, payload.get("thread"))
    command = cast(dict[str, object], payload.get("command", {}))
    environment = cast(dict[str, object], payload.get("environment", {}))
    prompt = cast(dict[str, object], payload.get("prompt", {}))
    overlay = cast(dict[str, object], environment.get("overlay", {}))
    effective = cast(dict[str, object], environment.get("effective", {}))
    lines = [
        f"DRY RUN  {summary.get('harness', 'unknown')}",
        "",
        "cwd:",
        str(prepared.get("run_cwd") or "default"),
    ]
    if isinstance(thread, dict) and thread.get("file"):
        lines.extend(
            [
                "",
                f"Thread: {_render_dry_run_thread(thread)}",
            ]
        )
    lines.extend(
        [
            "",
            "command:",
            str(command.get("display", "")),
            "",
            "argv:",
            _render_argv(command.get("argv")),
            "",
            "prompt:",
            _render_dry_run_prompt(prompt, verbosity=verbosity),
            "",
            "environment overlay:",
        ]
    )
    if overlay:
        lines.extend(f"{key}={value}" for key, value in overlay.items())
    else:
        lines.append("(none)")
    lines.extend(["", "effective environment:"])
    if verbosity == "verbose":
        if effective:
            lines.extend(f"{key}={value}" for key, value in effective.items())
        else:
            lines.append("(none)")
    else:
        lines.append(_render_effective_env_summary(effective, overlay))
    return "\n".join(lines) + "\n"


def _render_dry_run_thread(thread: Mapping[str, object]) -> str:
    path = thread.get("file")
    if not isinstance(path, str):
        return "(none)"
    included_chars = thread.get("included_chars")
    truncated = bool(thread.get("truncated"))
    if not isinstance(included_chars, int):
        return path
    summary = f"{path} (loaded {included_chars} chars)"
    if truncated:
        return f"{summary}, truncated"
    return summary


def _render_dry_run_prompt(
    prompt: Mapping[str, object],
    *,
    verbosity: VerbosityMode,
) -> str:
    value = prompt.get("final_text")
    if not isinstance(value, str):
        value = prompt.get("preview")
    if not isinstance(value, str):
        return "(none)"
    if verbosity == "verbose" or len(value) <= 500:
        return value
    return f"{value[:497]}... ({len(value)} chars)"


def _render_effective_env_summary(
    effective: Mapping[str, object],
    overlay: Mapping[str, object],
) -> str:
    variable_count = len(effective)
    overlay_count = len(overlay)
    return f"{variable_count} variables, {overlay_count} overridden"


def _render_argv(value: object) -> str:
    if not isinstance(value, Sequence) or isinstance(value, str | bytes):
        return ""
    return " ".join(str(item) for item in value)


def replay_live_entries(
    entries: list[dict[str, Any]],
    *,
    live_renderer: LiveRenderer | LivePresentationRenderer,
) -> None:
    for entry in entries:
        kind = entry.get("kind")
        if kind == "state":
            state = entry.get("state")
            if isinstance(state, str):
                live_renderer.on_state(state)
            continue
        if kind == "stdout":
            text = entry.get("text")
            if isinstance(text, str):
                live_renderer.on_stdout_line(text)
            continue
        if kind == "stderr":
            text = entry.get("text")
            if isinstance(text, str):
                live_renderer.on_stderr_line(text)
            continue
        if kind == "event":
            event = entry.get("event")
            if isinstance(event, dict):
                live_renderer.on_event(cast(RuntimeEventPayload, event), "")
            continue
        if kind != "result":
            continue
        result = entry.get("result")
        if not isinstance(result, dict):
            continue
        status = result.get("status")
        if isinstance(status, str):
            if status == RunStatus.SUCCEEDED.value:
                live_renderer.on_state("finished")
            elif status == RunStatus.TIMED_OUT.value:
                live_renderer.on_state("stopping")
            else:
                live_renderer.on_state("finished")


def replay_file_command(ctx: typer.Context, replay_file: Path) -> None:
    options = options_from_context(ctx)
    resolved_output_mode = requested_output_mode(options)
    live_view = effective_live_view(options)
    filter_set = event_filter_set(options)
    show_events = effective_show_events(options)
    verbosity = effective_verbosity(options)

    try:
        replay_kind, replay_payload = load_replay_payload(replay_file)
    except (HarnessError, LaunchError, json.JSONDecodeError) as exc:
        emit_error(str(exc), json_output=resolved_output_mode == "json")
        raise typer.Exit(code=1) from exc

    if replay_kind == "result":
        assert isinstance(replay_payload, dict)
        result = result_from_dict(replay_payload)
        payload = result_to_dict(result)
        if resolved_output_mode == "json":
            typer.echo(render_payload_json(payload))
        elif resolved_output_mode == "jsonl":
            typer.echo(
                render_payload_json(
                    {
                        "kind": "result",
                        "ts": result.finished_at.isoformat(),
                        "result": payload,
                    }
                )
            )
        elif resolved_output_mode == "human":
            emit_human_result(
                result,
                runtime_config_from_result(result),
                live_renderer=None,
                structured_output=result.structured_output,
                show_events=show_events,
                event_filter=filter_set,
                hide_stdout=options.hide_stdout,
                use_rich=should_use_rich_output(options, resolved_output_mode),
                verbosity=verbosity,
                extra_notices=[f"replayed from: {replay_file}"],
            )
        elif resolved_output_mode == "raw":
            emit_raw_result(result, None, hide_stdout=options.hide_stdout)
        elif resolved_output_mode == "final-message":
            emit_final_message_result(result, None, hide_stdout=options.hide_stdout)
        raise typer.Exit(code=0 if result.status == RunStatus.SUCCEEDED else 1)

    assert isinstance(replay_payload, list)
    if resolved_output_mode == "json":
        typer.echo(json.dumps(replay_payload))
    elif resolved_output_mode == "jsonl":
        for entry in replay_payload:
            typer.echo(json.dumps(entry))
    elif (
        resolved_output_mode != "quiet"
        and options.live_output
        and live_view == "presentation"
    ):
        replay_live_renderer = LivePresentationRenderer(
            structured_output=True,
            json_output=False,
            event_filter=filter_set,
            live_style=options.live_style,
            live_max_steps=options.live_max_steps,
            live_include_stdout=options.live_include_stdout,
        )
        replay_live_entries(replay_payload, live_renderer=replay_live_renderer)
        replay_live_renderer.finish()
        typer.echo(f"replayed from: {replay_file}", err=True)
    elif resolved_output_mode != "quiet":
        for line in render_replay_entries(replay_payload, event_filter=filter_set):
            typer.echo(line)
    raise typer.Exit(code=0)


def should_use_rich_output(
    options: CLIOptions, resolved_output_mode: OutputMode
) -> bool:
    if resolved_output_mode != "human":
        return False
    if options.rich_output is not None:
        return options.rich_output
    return sys.stdout.isatty() and rich_available()


def load_replay_payload(
    path: Path,
) -> tuple[str, dict[str, Any] | list[dict[str, Any]]]:
    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise HarnessError(f"Failed to read replay file {path}: {exc}") from exc
    stripped = raw_text.strip()
    if not stripped:
        raise HarnessError(f"Replay file is empty: {path}")

    if path.suffix == ".jsonl":
        return "events", parse_jsonl_entries(stripped, path)

    payload = json.loads(raw_text)
    if (
        isinstance(payload, dict)
        and {"harness", "status", "started_at"} <= payload.keys()
    ):
        return "result", payload
    if isinstance(payload, list) and all(isinstance(item, dict) for item in payload):
        return "events", payload

    try:
        return "events", parse_jsonl_entries(stripped, path)
    except json.JSONDecodeError as exc:
        raise HarnessError(f"Unsupported replay file format: {path}") from exc


def parse_jsonl_entries(text: str, path: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        payload = json.loads(line)
        if not isinstance(payload, dict):
            raise HarnessError(
                f"Replay JSONL line {line_number} in {path} must be an object."
            )
        entries.append(payload)
    if not entries:
        raise HarnessError(f"Replay file is empty: {path}")
    return entries


def render_replay_entries(
    entries: list[dict[str, Any]],
    *,
    event_filter: frozenset[str] | None,
) -> list[str]:
    lines: list[str] = []
    grouped_event: dict[str, str | int] | None = None
    terminal_summary: str | None = None

    def flush_grouped_event() -> None:
        nonlocal grouped_event
        if grouped_event is None:
            return
        count = grouped_event["count"]
        assert isinstance(count, int)
        label = grouped_event["label"]
        assert isinstance(label, str)
        if count > 1:
            label = f"{label} x{count}"
        prefix = grouped_event["prefix"]
        text = grouped_event["text"]
        assert isinstance(prefix, str)
        assert isinstance(text, str)
        lines.append(f"{prefix}[{label}] {text}".rstrip())
        grouped_event = None

    for entry in entries:
        kind = entry.get("kind")
        if kind == "state":
            flush_grouped_event()
            state = entry.get("state")
            if isinstance(state, str):
                lines.append(f"{replay_entry_prefix(entry)}state: {state}".rstrip())
            continue
        if kind == "event":
            event = entry.get("event")
            if not isinstance(event, dict) or not event_matches_filter(
                cast(RuntimeEventPayload, event),
                event_filter,
            ):
                continue
            normalized = normalize_event(cast(dict[str, object], event), source="event")
            if normalized is not None and normalized.display_text is not None:
                event_name = normalized.name or "event"
                event_prefix = replay_entry_prefix(entry)
                event_text = normalized.display_text
                terminal_summary = f"terminal event: [{event_name}] {event_text}"
                if (
                    grouped_event is not None
                    and grouped_event["label"] == event_name
                    and grouped_event["text"] == event_text
                    and grouped_event["prefix"] == event_prefix
                ):
                    count = grouped_event["count"]
                    assert isinstance(count, int)
                    grouped_event["count"] = count + 1
                else:
                    flush_grouped_event()
                    grouped_event = {
                        "label": event_name,
                        "text": event_text,
                        "prefix": event_prefix,
                        "count": 1,
                    }
            else:
                flush_grouped_event()
                lines.append(
                    f"{replay_entry_prefix(entry)}{json.dumps(event, sort_keys=True)}"
                )
            continue
        flush_grouped_event()
        lines.append(json.dumps(entry, sort_keys=True))
    flush_grouped_event()
    if not lines:
        return []
    rendered_lines = ["timeline:"]
    rendered_lines.extend(lines)
    if terminal_summary is not None:
        rendered_lines.append(terminal_summary)
    return rendered_lines


def replay_entry_prefix(entry: dict[str, Any]) -> str:
    timestamp = entry.get("ts")
    if isinstance(timestamp, str) and timestamp:
        return f"{timestamp} "
    return ""


def emit_error(
    message: str,
    *,
    json_output: bool,
    jsonl_output: bool = False,
) -> None:
    if json_output or jsonl_output:
        typer.echo(render_error_payload(message))
        return
    typer.echo(message, err=True)


def runtime_config_from_result(result: RunResult) -> RuntimeConfig:
    return RuntimeConfig(
        harness=result.harness,
        model=result.resolved_model,
        agent_name=result.resolved_agent_name,
        variant=result.resolved_variant,
        session_mode=result.resolved_session_mode or "harnessbridge",
        cwd=result.cwd,
        timeout=None,
        done_file=result.done_file,
        prompt_template_file=result.resolved_prompt_template_file,
        poll_interval_seconds=None,
        terminate_grace_seconds=None,
        kill_grace_seconds=None,
        thread_join_timeout_seconds=None,
        capture_strategy=result.capture_strategy,
        max_stdout_bytes=None,
        max_stderr_bytes=None,
        max_combined_output_bytes=None,
        collect_events=None,
        disable_extensions=None,
        env=None,
        json_output=None,
    )


def harness_info(name: str) -> dict[str, object]:
    registrations = {
        registration.name: registration for registration in iter_harnesses()
    }
    registration = registrations[name]
    harness = registration.harness
    capabilities = harness.capabilities()
    return {
        "name": harness.name,
        "source": registration.source,
        "executable": harness.executable,
        "available": harness.is_available(),
        "supports_native_completion": capabilities.supports_native_completion,
        "supports_structured_output": capabilities.supports_structured_output,
        "supports_usage": capabilities.supports_usage,
        "supports_live_events": capabilities.supports_live_events,
        "supports_sessions": capabilities.supports_sessions,
        "default_structured_output": capabilities.default_structured_output,
        "supports_final_message_file": capabilities.supports_final_message_file,
        "completion_mode": capabilities.completion_mode,
        "structured_output_mode": capabilities.structured_output_mode,
        "completion_hint": harness.completion_hint(),
    }


def resolved_opencode_title_prefix(options: CLIOptions) -> str | None:
    runtime_context = resolve_runtime_context(
        **options.runtime_kwargs(harness="opencode")
    )
    if runtime_context.extensions.opencode is None:
        return None
    return runtime_context.extensions.opencode.title_prefix


def resolved_copilot_title_prefix(options: CLIOptions) -> str | None:
    runtime_context = resolve_runtime_context(
        **options.runtime_kwargs(harness="copilot")
    )
    if runtime_context.extensions.copilot is None:
        return None
    return runtime_context.extensions.copilot.title_prefix


def format_age_seconds(value: object) -> str:
    if isinstance(value, int | float):
        return f"{value:.1f}s"
    return "unknown"


def stream_item_hidden(item: Any, options: CLIOptions) -> bool:
    if options.hide_stdout and getattr(item, "kind", None) == "stdout":
        return True
    if getattr(item, "kind", None) != "event":
        return False
    return not event_matches_filter(
        getattr(item, "event", None), event_filter_set(options)
    )
