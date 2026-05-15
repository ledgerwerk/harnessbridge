from __future__ import annotations

import json
import shlex
from pathlib import Path
from typing import Annotated

import typer

from harnessbridge.cli.cli_options import (
    CLIOptions,
    json_requested,
    options_from_context,
)
from harnessbridge.commands import (
    CommandDefinition,
    CommandRuntimeOverride,
    ExpandedCommandsResult,
    command_definition_payload,
    command_invocation_payloads,
    command_runtime_override_payloads,
    discover_commands,
    expand_slash_commands,
    list_command_definitions,
    resolve_command,
)
from harnessbridge.config import MergedConfig, load_merged_config
from harnessbridge.errors import HarnessError, LaunchError

commands_app = typer.Typer(
    add_completion=False,
    help="Inspect and validate resolved slash command definitions.",
)


@commands_app.command("list")
def commands_list_command(ctx: typer.Context) -> None:
    options = options_from_context(ctx)
    try:
        definitions = _load_command_definitions(options)
    except HarnessError as exc:
        _emit_error(str(exc), json_output=json_requested(options))
        raise typer.Exit(code=1) from exc
    if json_requested(options):
        typer.echo(
            json.dumps(
                [command_definition_payload(definition) for definition in definitions]
            )
        )
        return
    if not definitions:
        typer.echo("no commands found")
        return
    for definition in definitions:
        bindings = _bindings_text(definition)
        line = f"/{definition.name} - {definition.description}"
        if definition.source_path is not None:
            line = f"{line} [{definition.source_path}]"
        typer.echo(line)
        if bindings:
            typer.echo(f"  bindings: {bindings}")


@commands_app.command("show")
def commands_show_command(
    ctx: typer.Context,
    name: Annotated[
        str,
        typer.Argument(..., help="Slash command name without the leading slash."),
    ],
) -> None:
    options = options_from_context(ctx)
    try:
        merged_config = _load_merged_config(options)
        definition = resolve_command(name, merged_config=merged_config)
        if definition is None:
            raise LaunchError(f"Unknown slash command '/{name}'.")
    except HarnessError as exc:
        _emit_error(str(exc), json_output=json_requested(options))
        raise typer.Exit(code=1) from exc
    if json_requested(options):
        typer.echo(json.dumps(command_definition_payload(definition)))
        return
    typer.echo(f"/{definition.name}")
    typer.echo(f"Description: {definition.description}")
    if definition.argument_hint is not None:
        typer.echo(f"Argument hint: {definition.argument_hint}")
    if definition.source_path is not None:
        typer.echo(f"Source: {definition.source_path}")
    for label, value in (
        ("Harness", definition.harness),
        ("Agent", definition.agent),
        ("Model", definition.model),
        ("Variant", definition.variant),
    ):
        if value is not None:
            typer.echo(f"{label}: {value}")
    typer.echo("")
    typer.echo("Body:")
    typer.echo(definition.body.rstrip())


@commands_app.command("lint")
def commands_lint_command(
    ctx: typer.Context,
    name: Annotated[
        str | None,
        typer.Argument(
            help="Optional slash command name without the leading slash to lint."
        ),
    ] = None,
) -> None:
    options = options_from_context(ctx)
    try:
        merged_config = _load_merged_config(options)
        command_files = dict(sorted(merged_config_command_files(merged_config).items()))
        if name is not None and name not in command_files:
            raise LaunchError(f"Unknown slash command '/{name}'.")
        selected_names = (name,) if name is not None else tuple(command_files)
        results = [
            _lint_command_definition(command_name, command_files=command_files)
            for command_name in selected_names
        ]
    except HarnessError as exc:
        _emit_error(str(exc), json_output=json_requested(options))
        raise typer.Exit(code=1) from exc
    if json_requested(options):
        typer.echo(json.dumps(results))
        return
    if not results:
        typer.echo("no commands found")
        return
    for result in results:
        typer.echo(
            "OK "
            f"/{result['name']} [{result['source_path']}] "
            f"nested={result['nested_command_count']}"
        )
        overrides = result["runtime_overrides"]
        assert isinstance(overrides, dict)
        if overrides:
            typer.echo(
                "  runtime overrides: "
                + ", ".join(
                    f"{field}={payload['value']}"
                    for field, payload in overrides.items()
                    if isinstance(payload, dict)
                )
            )
    typer.echo(f"linted {len(results)} command(s)")


@commands_app.command("expand")
def commands_expand_command(
    ctx: typer.Context,
    text: Annotated[
        str,
        typer.Argument(
            ...,
            help='Input text to expand, for example "/review foo.py".',
        ),
    ],
) -> None:
    options = options_from_context(ctx)
    try:
        merged_config = _load_merged_config(options)
        expanded = expand_slash_commands(
            text,
            command_files=merged_config_command_files(merged_config),
        )
        payload = _expanded_payload(text=text, expanded=expanded)
    except HarnessError as exc:
        _emit_error(str(exc), json_output=json_requested(options))
        raise typer.Exit(code=1) from exc
    if json_requested(options):
        typer.echo(json.dumps(payload))
        return
    typer.echo("Expanded text:")
    typer.echo(payload["expanded_text"])
    _print_expansion_details(payload)


@commands_app.command("test")
def commands_test_command(
    ctx: typer.Context,
    name: Annotated[
        str,
        typer.Argument(..., help="Slash command name without the leading slash."),
    ],
    args: Annotated[
        list[str] | None,
        typer.Argument(
            help="Optional arguments passed through to the command.",
        ),
    ] = None,
) -> None:
    options = options_from_context(ctx)
    try:
        merged_config = _load_merged_config(options)
        command_files = merged_config_command_files(merged_config)
        if name not in command_files:
            raise LaunchError(f"Unknown slash command '/{name}'.")
        invocation = "/" + name
        if args:
            invocation += " " + shlex.join(args)
        expanded = expand_slash_commands(invocation + "\n", command_files=command_files)
        payload = _expanded_payload(text=invocation, expanded=expanded)
        payload["kind"] = "command_test"
        payload["command_name"] = name
    except HarnessError as exc:
        _emit_error(str(exc), json_output=json_requested(options))
        raise typer.Exit(code=1) from exc
    if json_requested(options):
        typer.echo(json.dumps(payload))
        return
    typer.echo(f"Tested /{name}")
    typer.echo("Expanded text:")
    typer.echo(payload["expanded_text"])
    _print_expansion_details(payload)


def _load_merged_config(options: CLIOptions) -> MergedConfig:
    config_file = options.config_file
    return load_merged_config(str(config_file) if config_file is not None else None)


def merged_config_command_files(merged_config: MergedConfig) -> dict[str, Path]:
    return discover_commands(merged_config)


def _load_command_definitions(options: CLIOptions) -> tuple[CommandDefinition, ...]:
    return list_command_definitions(_load_merged_config(options))


def _bindings_text(definition: CommandDefinition) -> str:
    return ", ".join(
        f"{label}={value}"
        for label, value in (
            ("harness", getattr(definition, "harness", None)),
            ("agent", getattr(definition, "agent", None)),
            ("model", getattr(definition, "model", None)),
            ("variant", getattr(definition, "variant", None)),
        )
        if value is not None
    )


def _lint_command_definition(
    name: str, *, command_files: dict[str, Path]
) -> dict[str, object]:
    definition = resolve_command(name, command_files=command_files)
    assert definition is not None
    expanded = expand_slash_commands(definition.body, command_files=command_files)
    nested_names = sorted({invocation.name for invocation in expanded.invocations})
    runtime_overrides = dict(expanded.applied_runtime_overrides)
    for field_name, value in (
        ("harness", definition.harness),
        ("agent_name", definition.agent),
        ("model", definition.model),
        ("variant", definition.variant),
    ):
        if value is None or field_name in runtime_overrides:
            continue
        runtime_overrides[field_name] = CommandRuntimeOverride(
            field_name=field_name,
            value=value,
            command_name=definition.name,
            source_path=definition.source_path,
        )
    return {
        **command_definition_payload(definition),
        "valid": True,
        "nested_command_count": len(nested_names),
        "nested_commands": nested_names,
        "runtime_overrides": command_runtime_override_payloads(runtime_overrides),
    }


def _expanded_payload(
    *, text: str, expanded: ExpandedCommandsResult
) -> dict[str, object]:
    return {
        "kind": "command_expansion",
        "input_text": text,
        "expanded_text": expanded.text,
        "invocations": command_invocation_payloads(expanded.invocations),
        "runtime_overrides": command_runtime_override_payloads(
            expanded.applied_runtime_overrides
        ),
    }


def _print_expansion_details(payload: dict[str, object]) -> None:
    invocations = payload["invocations"]
    assert isinstance(invocations, list)
    typer.echo("")
    typer.echo("Invocations:")
    if not invocations:
        typer.echo("- none")
    else:
        for invocation in invocations:
            assert isinstance(invocation, dict)
            name = invocation["name"]
            raw_line = invocation["raw_line"]
            typer.echo(f"- /{name}: {raw_line}")
    overrides = payload["runtime_overrides"]
    assert isinstance(overrides, dict)
    typer.echo("")
    typer.echo("Runtime overrides:")
    if not overrides:
        typer.echo("- none")
        return
    for field_name, override in overrides.items():
        assert isinstance(override, dict)
        typer.echo(
            f"- {field_name}={override['value']} (from /{override['command_name']})"
        )


def _emit_error(message: str, *, json_output: bool) -> None:
    if json_output:
        typer.echo(json.dumps({"error": {"message": message}}))
        return
    typer.echo(message, err=True)
