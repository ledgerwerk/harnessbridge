from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Literal

import typer

from harnessbridge.cli.cli_options import (
    CLIOptions,
    options_from_context,
    requested_output_mode,
)
from harnessbridge.errors import HarnessError, LaunchError
from harnessbridge.paths import display_path
from harnessbridge.rendering.json_payloads import render_payload_json
from harnessbridge.runtime._internal_cli import emit_error
from harnessbridge.runtime.run_services import (
    dry_run_payload_from_cli_options,
    preview_from_cli_options,
    prompt_run_from_cli_options,
)
from harnessbridge.shell.commands import apply_state_mutation, resolve_setting
from harnessbridge.shell.parser import ParsedShellCommand
from harnessbridge.shell.rendering import emit_dry_run, emit_preview, emit_run_result
from harnessbridge.shell.state import ShellState
from harnessbridge.thread_store import (
    StoredThread,
    ThreadStore,
    cli_options_from_stored_thread,
    overlay_cli_options,
    stored_thread_settings_from_options,
    thread_ref_looks_like_path,
)
from harnessbridge.threads import resolve_thread_path


def thread_new(
    ctx: typer.Context,
    *,
    name: str | None,
    harness: str | None,
    model: str | None,
    profile: str | None,
    cwd: Path | None,
) -> None:
    base = options_from_context(ctx)
    try:
        stored = ThreadStore().create(
            name=name,
            initial_options=_thread_creation_options(
                base,
                harness=harness,
                model=model,
                profile=profile,
                cwd=cwd,
            ),
        )
    except HarnessError as exc:
        _raise_thread_error(exc, options=base)
    _emit_thread_payload(_thread_payload(stored, active_id=stored.id), options=base)


def thread_import(
    ctx: typer.Context,
    *,
    path: Path,
    name: str | None,
    harness: str | None,
    model: str | None,
    profile: str | None,
    cwd: Path | None,
) -> None:
    base = options_from_context(ctx)
    try:
        stored = ThreadStore().import_thread(
            path,
            name=name,
            initial_options=_thread_creation_options(
                base,
                harness=harness,
                model=model,
                profile=profile,
                cwd=cwd,
            ),
        )
    except HarnessError as exc:
        _raise_thread_error(exc, options=base)
    _emit_thread_payload(_thread_payload(stored, active_id=stored.id), options=base)


def thread_use(ctx: typer.Context, *, ref: str) -> None:
    options = options_from_context(ctx)
    try:
        stored = ThreadStore().set_active(ref)
    except HarnessError as exc:
        _raise_thread_error(exc, options=options)
    _emit_thread_payload(_thread_payload(stored, active_id=stored.id), options=options)


def thread_status(ctx: typer.Context) -> None:
    options = options_from_context(ctx)
    try:
        stored = ThreadStore().get_active()
    except HarnessError as exc:
        _raise_thread_error(exc, options=options)
    if stored is None:
        if _json_output_requested(options):
            typer.echo(render_payload_json({"active": None}))
            return
        typer.echo("no active thread")
        return
    _emit_thread_payload(_thread_payload(stored, active_id=stored.id), options=options)


def thread_list(ctx: typer.Context) -> None:
    options = options_from_context(ctx)
    store = ThreadStore()
    try:
        active = store.get_active()
        threads = store.list()
    except HarnessError as exc:
        _raise_thread_error(exc, options=options)
    payload = [
        _thread_payload(thread, active_id=active.id if active else None)
        for thread in threads
    ]
    if _json_output_requested(options):
        typer.echo(render_payload_json(payload))
        return
    if not payload:
        typer.echo("no threads")
        return
    for entry in payload:
        active_marker = "*" if entry["active"] else " "
        label = entry["name"] or entry["id"]
        typer.echo(
            f"{active_marker} {label} / {entry['id']} "
            f"updated={entry['updated_at']} "
            f"thread-file={display_path(entry['thread_file'])}"
        )


def thread_show(ctx: typer.Context, *, ref: str | None, full: bool) -> None:
    options = options_from_context(ctx)
    store = ThreadStore()
    try:
        stored = store.resolve(ref) if ref is not None else store.get_active_required()
        active = store.get_active()
    except HarnessError as exc:
        _raise_thread_error(exc, options=options)
    payload = _thread_payload(stored, active_id=active.id if active else None)
    if _json_output_requested(options):
        if full:
            payload["thread_markdown"] = stored.thread_file.read_text(encoding="utf-8")
        typer.echo(render_payload_json(payload))
        return
    typer.echo(_render_thread_human(payload))
    if full:
        typer.echo("")
        typer.echo(stored.thread_file.read_text(encoding="utf-8").rstrip())


def thread_clear(ctx: typer.Context) -> None:
    options = options_from_context(ctx)
    try:
        ThreadStore().clear_active()
    except HarnessError as exc:
        _raise_thread_error(exc, options=options)
    if _json_output_requested(options):
        typer.echo(render_payload_json({"cleared": True}))
        return
    typer.echo("cleared active thread")


def thread_delete(ctx: typer.Context, *, ref: str, yes: bool) -> None:
    options = options_from_context(ctx)
    if not yes:
        _raise_thread_error(
            LaunchError("Refusing to delete threads without --yes."),
            options=options,
        )
    try:
        deleted = ThreadStore().delete(ref)
    except HarnessError as exc:
        _raise_thread_error(exc, options=options)
    payload = {"deleted": True, "id": deleted.id, "name": deleted.name}
    if _json_output_requested(options):
        typer.echo(render_payload_json(payload))
        return
    typer.echo(f"deleted {deleted.id}")


def thread_set(ctx: typer.Context, *, setting: str, values: tuple[str, ...]) -> None:
    _mutate_active_thread(ctx, verb="set", setting=setting, values=values)


def thread_unset(ctx: typer.Context, *, setting: str) -> None:
    _mutate_active_thread(ctx, verb="unset", setting=setting, values=())


def thread_add(ctx: typer.Context, *, setting: str, values: tuple[str, ...]) -> None:
    _mutate_active_thread(ctx, verb="add", setting=setting, values=values)


def thread_remove(ctx: typer.Context, *, setting: str, values: tuple[str, ...]) -> None:
    _mutate_active_thread(ctx, verb="remove", setting=setting, values=values)


def thread_prompt(
    ctx: typer.Context,
    *,
    prompt: str,
    thread_ref: str | None,
) -> None:
    options = options_from_context(ctx)
    store = ThreadStore()
    try:
        stored = (
            store.resolve(thread_ref)
            if thread_ref is not None
            else store.get_active_required()
        )
        run_options = cli_options_from_stored_thread(stored, base=options)
        if run_options.output_mode is None and not run_options.json_output:
            run_options.output_mode = "final-message"
        result = prompt_run_from_cli_options(
            run_options,
            prompt_text=prompt,
            prompt_args=(),
            harness=run_options.harness,
        )
        store.update_after_result(stored.id, result)
    except HarnessError as exc:
        _raise_thread_error(exc, options=options)
    emit_run_result(result, options=run_options)
    raise typer.Exit(code=0 if result.ok else 1)


def thread_preview(
    ctx: typer.Context,
    *,
    prompt: str,
    thread_ref: str | None,
) -> None:
    options = options_from_context(ctx)
    try:
        stored = _resolve_stored_thread(thread_ref, options)
        preview_options = cli_options_from_stored_thread(stored, base=options)
        preview = preview_from_cli_options(
            preview_options,
            prompt_text=prompt,
            prompt_args=(),
            harness=preview_options.harness,
        )
    except HarnessError as exc:
        _raise_thread_error(exc, options=options)
    emit_preview(preview, options=preview_options)


def thread_dry_run(
    ctx: typer.Context,
    *,
    prompt: str,
    thread_ref: str | None,
) -> None:
    options = options_from_context(ctx)
    try:
        stored = _resolve_stored_thread(thread_ref, options)
        dry_run_options = cli_options_from_stored_thread(stored, base=options)
        payload = dry_run_payload_from_cli_options(
            dry_run_options,
            prompt_text=prompt,
            prompt_args=(),
            harness=dry_run_options.harness,
        )
    except HarnessError as exc:
        _raise_thread_error(exc, options=options)
    emit_dry_run(payload, options=dry_run_options)


def apply_shell_thread_selection(
    options: CLIOptions,
    *,
    thread: str | None,
    no_thread: bool,
) -> tuple[CLIOptions, bool | None]:
    if thread is not None and no_thread:
        raise LaunchError("Cannot combine --thread with --no-thread.")
    store = ThreadStore()
    if thread is not None:
        try:
            stored = store.resolve(thread)
        except LaunchError as exc:
            if not thread_ref_looks_like_path(thread) or not str(exc).startswith(
                "Unknown thread reference"
            ):
                raise
            resolved_path = Path(
                resolve_thread_path(
                    thread,
                    cwd=str(options.cwd) if options.cwd is not None else None,
                )
            )
            return replace(options, thread_file=resolved_path), False
        return replace(options, thread_file=stored.thread_file), False
    if no_thread:
        return replace(options, thread_file=None), False
    active = store.get_active()
    if active is None:
        return replace(options), None
    return replace(options, thread_file=active.thread_file), False


def _resolve_stored_thread(thread_ref: str | None, options: CLIOptions) -> StoredThread:
    store = ThreadStore()
    del options
    if thread_ref is not None:
        return store.resolve(thread_ref)
    return store.get_active_required()


def _mutate_active_thread(
    ctx: typer.Context,
    *,
    verb: Literal["set", "unset", "add", "remove"],
    setting: str,
    values: tuple[str, ...],
) -> None:
    options = options_from_context(ctx)
    store = ThreadStore()
    try:
        stored = store.get_active_required()
        thread_options = cli_options_from_stored_thread(stored)
        state = ShellState.from_cli_options(thread_options)
        parsed = ParsedShellCommand(verb=verb, args=(setting, *values))
        spec = resolve_setting(setting, harness=state.active_harness)
        _ensure_supported_thread_setting(spec)
        apply_state_mutation(state, parsed)
        updated = store.update_settings(
            stored.id,
            stored_thread_settings_from_options(state.options),
        )
    except HarnessError as exc:
        _raise_thread_error(exc, options=options)
    _emit_thread_payload(
        _thread_payload(updated, active_id=updated.id),
        options=options,
    )


def _ensure_supported_thread_setting(spec: object) -> None:
    field_name = getattr(spec, "field_name", None)
    shell_field = getattr(spec, "shell_field", None)
    name = getattr(spec, "name", "setting")
    if shell_field is not None or field_name in {
        "thread_file",
        "env_items",
        "env_file",
    }:
        raise LaunchError(f"Thread setting {name!r} is not supported.")
    if field_name not in {
        "model",
        "agent_name",
        "variant",
        "session_mode",
        "disable_extensions",
        "title",
        "cwd",
        "prompt_template_file",
        "thread_max_chars",
        "read_roots",
        "write_roots",
        "output_mode",
        "view_mode",
        "verbosity",
        "codex_sandbox",
        "codex_profile",
        "codex_add_dirs",
        "codex_config_overrides",
        "codex_dangerously_bypass_approvals_and_sandbox",
        "copilot_permission_preset",
        "copilot_add_dirs",
        "copilot_allow_all_paths",
        "copilot_allow_tools",
        "copilot_deny_tools",
        "copilot_allow_urls",
        "copilot_deny_urls",
        "copilot_allow_all_urls",
        "copilot_continue",
        "copilot_resume",
        "opencode_auto_title",
        "opencode_title_prefix",
        "opencode_disable_prune",
        "opencode_disable_autocompact",
        "opencode_disable_claude_code_skills",
        "opencode_disable_default_plugins",
        "opencode_permission_json",
        "pi_provider",
        "pi_thinking",
        "pi_tools",
        "pi_no_tools",
        "pi_session_dir",
        "pi_continue",
        "pi_resume",
        "pi_offline",
    }:
        raise LaunchError(f"Thread setting {name!r} is not supported.")


def _thread_creation_options(
    base: CLIOptions,
    *,
    harness: str | None,
    model: str | None,
    profile: str | None,
    cwd: Path | None,
) -> CLIOptions:
    local = CLIOptions.empty()
    local.harness = harness
    local.model = model
    local.config_profile = profile
    local.cwd = cwd
    return overlay_cli_options(base, local)


def _thread_payload(
    thread: StoredThread,
    *,
    active_id: str | None,
) -> dict[str, object]:
    return {
        "id": thread.id,
        "name": thread.name,
        "title": thread.title,
        "active": thread.id == active_id,
        "thread_file": str(thread.thread_file),
        "state_file": str(thread.state_file),
        "created_at": thread.created_at.astimezone().isoformat(),
        "updated_at": thread.updated_at.astimezone().isoformat(),
        "settings": thread.settings,
        "turn_count": thread.turn_count,
        "last_result": thread.last_result,
    }


def _emit_thread_payload(payload: dict[str, object], *, options: CLIOptions) -> None:
    if _json_output_requested(options):
        typer.echo(render_payload_json(payload))
        return
    typer.echo(_render_thread_human(payload))


def _render_thread_human(payload: dict[str, object]) -> str:
    lines = [
        f"thread-id: {payload['id']}",
        f"thread-name: {payload['name'] or '-'}",
        f"thread-title: {payload['title'] or '-'}",
        f"active: {'yes' if payload['active'] else 'no'}",
        f"thread-file: {display_path(str(payload['thread_file']))}",
        f"state-file: {display_path(str(payload['state_file']))}",
        f"created-at: {payload['created_at']}",
        f"updated-at: {payload['updated_at']}",
    ]
    settings = payload.get("settings")
    if isinstance(settings, dict):
        for key in ("harness", "model", "cwd", "output_mode", "config_profile"):
            if key in settings:
                lines.append(f"{key.replace('_', '-')}: {settings[key]}")
    last_result = payload.get("last_result")
    if isinstance(last_result, dict):
        lines.append(f"last-result: {json.dumps(last_result, sort_keys=True)}")
    return "\n".join(lines)


def _json_output_requested(options: CLIOptions) -> bool:
    return requested_output_mode(options) == "json"


def _raise_thread_error(exc: HarnessError, *, options: CLIOptions) -> None:
    emit_error(str(exc), json_output=_json_output_requested(options))
    raise typer.Exit(code=1) from exc


__all__ = [
    "apply_shell_thread_selection",
    "thread_add",
    "thread_clear",
    "thread_delete",
    "thread_dry_run",
    "thread_import",
    "thread_list",
    "thread_new",
    "thread_preview",
    "thread_prompt",
    "thread_remove",
    "thread_set",
    "thread_show",
    "thread_status",
    "thread_unset",
    "thread_use",
]
