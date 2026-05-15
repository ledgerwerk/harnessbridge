from __future__ import annotations

import json
import os
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any

import typer

from harnessbridge.adapters import get_harness
from harnessbridge.cli.cli_io_common import (
    emit_error as _common_emit_error,
)
from harnessbridge.cli.cli_options import json_requested, options_from_context
from harnessbridge.config import (
    HARNESSBRIDGE_HOME_ENV,
    ResolvedRuntimeContext,
    RuntimeConfig,
    default_global_config_root,
    discover_profiles,
    provider_settings_payload,
    resolve_runtime_context,
    value_source_to_dict,
)
from harnessbridge.errors import HarnessError, LaunchError
from harnessbridge.next_steps import extend_suggested_command_lines
from harnessbridge.rendering.json_payloads import render_payload_json

config_app = typer.Typer(add_completion=False, help="Inspect configuration.")

CONFIG_EXAMPLE = """default_harness = "pi"

[default_profile]
pi = "readonly"
opencode = "readonly"
copilot = "readonly"
codex = "review"
code = "review"
"""

PROFILE_EXAMPLES = {
    "readonly.toml": """[harness.pi]
model = "deepseek-v4-flash"
provider = "opencode-go"
variant = "high"
timeout = 300
session_mode = "harnessbridge"
capture_strategy = "tail"
max_combined_output_bytes = 65536
collect_events = true
json = false
tools = ["shell", "web"]
no_tools = false

[harness.pi.env]
EXAMPLE = "1"

[harness.opencode]
model = "github-copilot/gpt-5-mini"
timeout = 180
auto_title = true
title_prefix = "rtd"
disable_autocompact = true
permission_json = '{"edit":"allow"}'

[harness.copilot]
model = "gpt-5"
permission_preset = "default"
allow_tools = ["shell(ls)", "shell(grep)"]
deny_tools = ["shell(rm)"]
allow_all_paths = false
""",
    "review.toml": """[harness.codex]
model = "gpt-4"
variant = "high"
timeout = 180
session_mode = "harnessbridge"
prompt_template_file = "../templates/codex-review.md"
json = true

[harness.code]
model = "gpt-4"
variant = "high"
timeout = 180
session_mode = "harnessbridge"
prompt_template_file = "../templates/codex-review.md"
json = true

[harness.pi]
model = "deepseek-v4-flash"
provider = "opencode-go"
variant = "high"
collect_events = true
""",
    "local.toml": """[harness.opencode]
model = "github-copilot/gpt-5-mini"
auto_title = true
title_prefix = "local"
permission_json = '{"edit":"allow"}'
""",
}

CONFIG_INIT_DIRS = (
    "profiles",
    "harnesses/opencode",
    "harnesses/copilot",
    "harnesses/codex",
    "harnesses/code",
    "harnesses/pi",
    "templates",
    "prompts",
    "commands",
)
TRACE_FIELDS = (
    "config_profile",
    "harness",
    "model",
    "agent_name",
    "variant",
    "session_mode",
    "cwd",
    "timeout",
    "done_file",
    "prompt_template_file",
    "capture_strategy",
    "max_stdout_bytes",
    "max_stderr_bytes",
    "max_combined_output_bytes",
    "collect_events",
    "disable_extensions",
    "json_output",
)


@config_app.command("show")
def config_show_command(ctx: typer.Context) -> None:
    options = options_from_context(ctx)
    try:
        runtime_context = resolve_runtime_context(**options.runtime_kwargs())
    except HarnessError as exc:
        _emit_error(str(exc), json_output=json_requested(options))
        raise typer.Exit(code=1) from exc

    payload = runtime_context_dict(runtime_context)
    if json_requested(options):
        typer.echo(render_payload_json(payload))
    else:
        typer.echo("config files:")
        discovered_config_files = payload["discovered_config_files"]
        assert isinstance(discovered_config_files, list)
        if discovered_config_files:
            for path in discovered_config_files:
                typer.echo(f"- {path}")
        else:
            typer.echo("- none")
        typer.echo(f"primary_config_root: {payload['primary_config_root']}")
        typer.echo(f"selected_profile: {payload['selected_profile']}")
        typer.echo("harness_config_env:")
        harness_config_env = payload["harness_config_env"]
        assert isinstance(harness_config_env, dict)
        if harness_config_env:
            for key, value in harness_config_env.items():
                typer.echo(f"  {key}: {value}")
        else:
            typer.echo("  none")
        typer.echo("provider_env:")
        provider_env = payload["provider_env"]
        assert isinstance(provider_env, dict)
        if provider_env:
            for key, value in provider_env.items():
                typer.echo(f"  {key}: {value}")
        else:
            typer.echo("  none")
        typer.echo("value sources:")
        value_sources = payload["value_sources"]
        assert isinstance(value_sources, dict)
        if value_sources:
            for key, value in value_sources.items():
                assert isinstance(value, dict)
                typer.echo(f"  {key}: {format_value_source(value)}")
        else:
            typer.echo("  none")
        typer.echo("resolved values:")
        for key in (
            "config_profile",
            "harness",
            "model",
            "agent_name",
            "variant",
            "session_mode",
            "cwd",
            "timeout",
            "done_file",
            "prompt_template_file",
            "poll_interval_seconds",
            "terminate_grace_seconds",
            "kill_grace_seconds",
            "thread_join_timeout_seconds",
            "capture_strategy",
            "max_stdout_bytes",
            "max_stderr_bytes",
            "max_combined_output_bytes",
            "collect_events",
            "disable_extensions",
            "env",
            "json_output",
        ):
            typer.echo(f"{key}: {payload[key]}")
        provider_settings = payload.get("provider_settings")
        if isinstance(provider_settings, dict):
            typer.echo("provider_settings:")
            for key, value in provider_settings.items():
                typer.echo(f"  {key}: {value}")
        session_ledger = payload.get("session_ledger")
        if isinstance(session_ledger, dict):
            typer.echo("session_ledger:")
            for key, value in session_ledger.items():
                typer.echo(f"  {key}: {value}")


@config_app.command("profiles")
def config_profiles_command(
    ctx: typer.Context,
    harness: Annotated[
        str | None,
        typer.Option("--harness", help="Filter profiles by supported harness."),
    ] = None,
) -> None:
    options = options_from_context(ctx)
    try:
        profiles = discover_profiles(
            config_file=(
                str(options.config_file) if options.config_file is not None else None
            )
        )
    except HarnessError as exc:
        _emit_error(str(exc), json_output=json_requested(options))
        raise typer.Exit(code=1) from exc

    if harness is not None:
        profiles = tuple(
            profile for profile in profiles if harness in set(profile.harnesses)
        )

    payload = {
        "kind": "config_profiles",
        "profiles": [
            {
                "name": profile.name,
                "files": [str(path) for path in profile.files],
                "harnesses": list(profile.harnesses),
            }
            for profile in profiles
        ],
    }
    if json_requested(options):
        typer.echo(render_payload_json(payload))
        return

    typer.echo("profiles:")
    if not profiles:
        typer.echo("- none")
        return
    for profile in profiles:
        typer.echo(f"- {profile.name}")
        typer.echo("  files:")
        for path in profile.files:
            typer.echo(f"    - {path}")
        typer.echo(
            "  harnesses: "
            + (", ".join(profile.harnesses) if profile.harnesses else "none")
        )


@config_app.command("example")
def config_example_command(ctx: typer.Context) -> None:
    if json_requested(options_from_context(ctx)):
        typer.echo(json.dumps({"config": CONFIG_EXAMPLE}))
    else:
        typer.echo(CONFIG_EXAMPLE.rstrip())


@config_app.command("init")
def config_init_command(
    ctx: typer.Context,
    global_root: Annotated[
        bool,
        typer.Option(
            "--global",
            help="Scaffold the default global config root under ~/.harnessbridge.",
        ),
    ] = False,
    project: Annotated[
        bool,
        typer.Option(
            "--project",
            help="Scaffold a ./.harnessbridge config root in the current directory.",
        ),
    ] = False,
    custom_dir: Annotated[
        Path | None,
        typer.Option(
            "--custom-dir",
            help="Scaffold a config root at the provided directory path.",
        ),
    ] = None,
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            help="Overwrite config.toml if it already exists.",
        ),
    ] = False,
) -> None:
    options = options_from_context(ctx)
    selected_modes = sum(
        (
            1 if global_root else 0,
            1 if project else 0,
            1 if custom_dir is not None else 0,
        )
    )
    if selected_modes != 1:
        _emit_error(
            "Choose exactly one of --global, --project, or --custom-dir.",
            json_output=json_requested(options),
        )
        raise typer.Exit(code=1)

    if global_root:
        root = default_global_config_root()
    elif project:
        root = Path.cwd() / ".harnessbridge"
    else:
        assert custom_dir is not None
        root = custom_dir.expanduser()
    root = root.resolve()

    created_paths: list[str] = []
    try:
        root.mkdir(parents=True, exist_ok=True)
        for relative_path in CONFIG_INIT_DIRS:
            directory = root / relative_path
            directory.mkdir(parents=True, exist_ok=True)
            created_paths.append(str(directory))
        config_file = root / "config.toml"
        if config_file.exists() and not force:
            raise LaunchError(
                "config.toml already exists at "
                f"{config_file}; use --force to overwrite it."
            )
        config_file.write_text(CONFIG_EXAMPLE, encoding="utf-8")
        created_paths.append(str(config_file))
        for filename, contents in PROFILE_EXAMPLES.items():
            profile_path = root / "profiles" / filename
            profile_path.write_text(contents, encoding="utf-8")
            created_paths.append(str(profile_path))
    except (LaunchError, OSError) as exc:
        _emit_error(str(exc), json_output=json_requested(options))
        raise typer.Exit(code=1) from exc

    payload = {
        "root": str(root),
        "created": created_paths,
        "config": str(root / "config.toml"),
    }
    if json_requested(options):
        typer.echo(json.dumps(payload))
    else:
        typer.echo(f"initialized config root: {root}")
        typer.echo(f"config: {root / 'config.toml'}")


@config_app.command("trace")
def config_trace_command(ctx: typer.Context) -> None:
    options = options_from_context(ctx)
    try:
        runtime_context = resolve_runtime_context(**options.runtime_kwargs())
    except HarnessError as exc:
        _emit_error(str(exc), json_output=json_requested(options))
        raise typer.Exit(code=1) from exc
    payload = _config_trace_payload(runtime_context)
    if json_requested(options):
        typer.echo(render_payload_json(payload))
        return
    typer.echo("config trace:")
    for field in payload["fields"]:
        assert isinstance(field, dict)
        typer.echo(
            f"- {field['field']}: {field['value']} "
            f"({field['origin']} from {field['source']})"
        )


@config_app.command("why")
def config_why_command(
    ctx: typer.Context,
    field: Annotated[str, typer.Argument(..., help="Resolved config field name.")],
) -> None:
    options = options_from_context(ctx)
    try:
        runtime_context = resolve_runtime_context(**options.runtime_kwargs())
        payload = _config_why_payload(runtime_context, field)
    except HarnessError as exc:
        _emit_error(str(exc), json_output=json_requested(options))
        raise typer.Exit(code=1) from exc
    if json_requested(options):
        typer.echo(render_payload_json(payload))
        return
    typer.echo(f"field: {payload['field']}")
    typer.echo(f"value: {payload['value']}")
    typer.echo(f"origin: {payload['origin']}")
    typer.echo(f"source: {payload['source']}")
    typer.echo(f"section: {payload['section']}")


@config_app.command("doctor")
def config_doctor_command(ctx: typer.Context) -> None:
    options = options_from_context(ctx)
    try:
        runtime_context = resolve_runtime_context(**options.runtime_kwargs())
        payload = _config_doctor_payload(runtime_context)
    except HarnessError as exc:
        payload = _config_doctor_error_payload(str(exc))
    if json_requested(options):
        typer.echo(render_payload_json(payload))
        raise typer.Exit(code=0 if payload["healthy"] else 1)
    typer.echo(f"config doctor: {'healthy' if payload['healthy'] else 'unhealthy'}")
    warnings = payload["warnings"]
    errors = payload["errors"]
    assert isinstance(warnings, list)
    assert isinstance(errors, list)
    if warnings:
        typer.echo("warnings:")
        for item in warnings:
            typer.echo(f"- {item}")
    if errors:
        typer.echo("errors:")
        for item in errors:
            typer.echo(f"- {item}")
    lines: list[str] = []
    extend_suggested_command_lines(
        lines,
        (
            ["harnessbridge config show", "harnessbridge doctor"]
            if payload["healthy"]
            else ["harnessbridge config trace", "harnessbridge config why harness"]
        ),
    )
    if lines:
        typer.echo("\n".join(lines))
    raise typer.Exit(code=0 if payload["healthy"] else 1)


def runtime_config_dict(runtime_config: RuntimeConfig) -> dict[str, Any]:
    return asdict(runtime_config)


def runtime_context_dict(runtime_context: ResolvedRuntimeContext) -> dict[str, Any]:
    runtime_payload = _resolved_runtime_values(runtime_context)
    harness_config_env = resolved_harness_config_env(runtime_context)
    provider_env = resolved_provider_env(runtime_context)
    return {
        **runtime_payload,
        "resolved_values": runtime_payload,
        "selected_profile": runtime_context.merged_config.selected_profile,
        "discovered_config_files": [
            str(path) for path in runtime_context.discovered_config_files
        ],
        "primary_config_root": (
            str(runtime_context.primary_config_root)
            if runtime_context.primary_config_root is not None
            else None
        ),
        "value_sources": {
            key: value_source_to_dict(source)
            for key, source in runtime_context.resolved_value_sources.items()
            if value_source_to_dict(source) is not None
        },
        "harness_config_env": harness_config_env,
        "provider_env": provider_env,
        "provider_settings": provider_settings_payload(
            runtime_context.runtime_config.harness,
            extensions=runtime_context.extensions,
        ),
        "session_ledger": asdict(runtime_context.session_ledger),
    }


def format_value_source(value: dict[str, Any]) -> str:
    origin = value.get("origin")
    if origin in {"cli", "default"}:
        assert isinstance(origin, str)
        return origin
    path = value.get("path")
    assert path is None or isinstance(path, str)
    section = value.get("section")
    assert section is None or isinstance(section, str)
    if path is None:
        return "<unknown config>"
    if section in {None, "top-level"}:
        return path
    return f"{path} [{section}]"


def _config_trace_payload(runtime_context: ResolvedRuntimeContext) -> dict[str, Any]:
    runtime_payload = _resolved_runtime_values(runtime_context)
    fields = [
        _config_field_payload(runtime_context, field, runtime_payload.get(field))
        for field in TRACE_FIELDS
    ]
    return {
        "kind": "config_trace",
        "primary_config_root": (
            str(runtime_context.primary_config_root)
            if runtime_context.primary_config_root is not None
            else None
        ),
        "fields": fields,
    }


def _config_why_payload(
    runtime_context: ResolvedRuntimeContext, field: str
) -> dict[str, Any]:
    runtime_payload = _resolved_runtime_values(runtime_context)
    if field not in runtime_payload:
        raise LaunchError(f"Unsupported config field: {field}")
    return {
        "kind": "config_why",
        **_config_field_payload(runtime_context, field, runtime_payload[field]),
    }


def _config_field_payload(
    runtime_context: ResolvedRuntimeContext,
    field: str,
    value: Any,
) -> dict[str, Any]:
    source = value_source_to_dict(runtime_context.resolved_value_sources.get(field))
    origin = source["origin"] if isinstance(source, dict) else "default"
    source_path = source.get("path") if isinstance(source, dict) else None
    section = source.get("section") if isinstance(source, dict) else None
    return {
        "field": field,
        "value": value,
        "origin": origin,
        "source": source_path or "builtin",
        "section": section or "default",
    }


def _config_doctor_payload(runtime_context: ResolvedRuntimeContext) -> dict[str, Any]:
    warnings: list[str] = []
    errors: list[str] = []
    runtime = runtime_context.runtime_config
    if not runtime_context.discovered_config_files:
        warnings.append("no config files discovered")
    if HARNESSBRIDGE_HOME_ENV in os.environ:
        warnings.append(f"{HARNESSBRIDGE_HOME_ENV} overrides the default global home")
    cwd_path = _resolve_runtime_path(runtime_context, runtime.cwd)
    if cwd_path is not None and not cwd_path.exists():
        errors.append(f"cwd does not exist: {cwd_path}")
    elif cwd_path is not None and not cwd_path.is_dir():
        errors.append(f"cwd is not a directory: {cwd_path}")
    prompt_template_path = _resolve_runtime_path(
        runtime_context, runtime.prompt_template_file
    )
    if prompt_template_path is not None and not prompt_template_path.exists():
        errors.append(f"prompt_template_file does not exist: {prompt_template_path}")
    elif prompt_template_path is not None and not prompt_template_path.is_file():
        errors.append(f"prompt_template_file is not a file: {prompt_template_path}")
    done_file_path = _resolve_runtime_path(runtime_context, runtime.done_file)
    if done_file_path is not None and not done_file_path.parent.exists():
        errors.append(f"done_file parent does not exist: {done_file_path.parent}")
    return {
        "kind": "config_doctor",
        "healthy": not errors,
        "warnings": warnings,
        "errors": errors,
        "primary_config_root": (
            str(runtime_context.primary_config_root)
            if runtime_context.primary_config_root is not None
            else None
        ),
    }


def _config_doctor_error_payload(message: str) -> dict[str, Any]:
    if (
        "PI session options require" in message
        or "Native session options require" in message
    ):
        message = (
            "[harness.pi] session options such as session_dir, resume, or "
            'continue_last require session_mode = "native".'
        )
    return {
        "kind": "config_doctor",
        "healthy": False,
        "warnings": [],
        "errors": [message],
        "primary_config_root": None,
    }


def _resolve_runtime_path(
    runtime_context: ResolvedRuntimeContext, value: str | None
) -> Path | None:
    if value is None:
        return None
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    base = runtime_context.primary_config_root or Path.cwd()
    return (base / path).resolve()


def _resolved_runtime_values(runtime_context: ResolvedRuntimeContext) -> dict[str, Any]:
    runtime_payload = runtime_config_dict(runtime_context.runtime_config)
    runtime_payload["config_profile"] = runtime_context.merged_config.selected_profile
    return runtime_payload


def resolved_harness_config_env(
    runtime_context: ResolvedRuntimeContext,
) -> dict[str, str]:
    harness_name = runtime_context.runtime_config.harness
    if harness_name is None:
        return {}
    return get_harness(harness_name).config_env(
        primary_config_root=runtime_context.primary_config_root
    )


def resolved_provider_env(runtime_context: ResolvedRuntimeContext) -> dict[str, str]:
    harness_name = runtime_context.runtime_config.harness
    if harness_name is None:
        return {}
    return get_harness(harness_name).runtime_env(extensions=runtime_context.extensions)


def _emit_error(message: str, *, json_output: bool) -> None:
    _common_emit_error(
        message,
        json_output=json_output,
        render_json=lambda payload: render_payload_json(payload),
    )
