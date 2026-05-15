from __future__ import annotations

import json
from pathlib import Path
from shutil import copyfile
from typing import Annotated

import click
import typer

from harnessbridge.cli.cli_commands import (
    _emit_error,
    _expanded_payload,
    _lint_command_definition,
    _load_command_definitions,
    _load_merged_config,
    _print_expansion_details,
    merged_config_command_files,
)
from harnessbridge.cli.cli_options import (
    json_requested,
    options_from_context,
)
from harnessbridge.commands import (
    CommandDefinition,
    command_definition_payload,
    expand_slash_commands,
    resolve_command,
    validate_command_name,
)
from harnessbridge.errors import HarnessError, LaunchError
from harnessbridge.paths import prompts_dir

prompts_app = typer.Typer(
    add_completion=False,
    help="Manage reusable slash prompt templates.",
)


@prompts_app.command("list")
def prompts_list_command(ctx: typer.Context) -> None:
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
        typer.echo("no prompts found")
        return
    for definition in definitions:
        typer.echo(_prompt_summary_line(definition))


@prompts_app.command("show")
def prompts_show_command(
    ctx: typer.Context,
    name: Annotated[
        str,
        typer.Argument(..., help="Slash prompt name without the leading slash."),
    ],
) -> None:
    options = options_from_context(ctx)
    try:
        merged_config = _load_merged_config(options)
        definition = resolve_command(name, merged_config=merged_config)
        if definition is None:
            raise LaunchError(f"Unknown slash prompt '/{name}'.")
    except HarnessError as exc:
        _emit_error(str(exc), json_output=json_requested(options))
        raise typer.Exit(code=1) from exc
    if json_requested(options):
        typer.echo(json.dumps(command_definition_payload(definition)))
        return
    _emit_definition(definition)


@prompts_app.command("lint")
def prompts_lint_command(
    ctx: typer.Context,
    name: Annotated[
        str | None,
        typer.Argument(help="Optional slash prompt name without the leading slash."),
    ] = None,
) -> None:
    options = options_from_context(ctx)
    try:
        merged_config = _load_merged_config(options)
        command_files = dict(sorted(merged_config_command_files(merged_config).items()))
        if name is not None and name not in command_files:
            raise LaunchError(f"Unknown slash prompt '/{name}'.")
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
        typer.echo("no prompts found")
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
    typer.echo(f"linted {len(results)} prompt(s)")


@prompts_app.command("expand")
def prompts_expand_command(
    ctx: typer.Context,
    text: Annotated[
        str,
        typer.Argument(
            ...,
            help='Input text to expand, for example "/coverage 1".',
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


@prompts_app.command("test")
def prompts_test_command(
    ctx: typer.Context,
    name: Annotated[
        str,
        typer.Argument(..., help="Slash prompt name without the leading slash."),
    ],
    args: Annotated[
        list[str] | None,
        typer.Argument(
            help="Optional arguments passed through to the prompt.",
        ),
    ] = None,
) -> None:
    options = options_from_context(ctx)
    try:
        merged_config = _load_merged_config(options)
        command_files = merged_config_command_files(merged_config)
        if name not in command_files:
            raise LaunchError(f"Unknown slash prompt '/{name}'.")
        invocation = "/" + name
        if args:
            invocation += " " + " ".join(args)
        expanded = expand_slash_commands(invocation + "\n", command_files=command_files)
        payload = _expanded_payload(text=invocation, expanded=expanded)
        payload["kind"] = "prompt_test"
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


@prompts_app.command("add")
def prompts_add_command(
    name: Annotated[
        str,
        typer.Argument(..., help="Slash prompt name without the leading slash."),
    ],
    description: Annotated[
        str | None,
        typer.Option("--description", help="Optional prompt description."),
    ] = None,
    argument_hint: Annotated[
        str | None,
        typer.Option("--argument-hint", help="Optional autocomplete argument hint."),
    ] = None,
    body: Annotated[
        str | None,
        typer.Option("--body", help="Prompt body text to write below frontmatter."),
    ] = None,
    from_file: Annotated[
        Path | None,
        typer.Option("--from-file", exists=True, dir_okay=False, readable=True),
    ] = None,
    global_scope: Annotated[
        bool,
        typer.Option("--global", help="Write to ~/.harnessbridge/prompts."),
    ] = False,
    project: Annotated[
        bool,
        typer.Option("--project", help="Write to ./.harnessbridge/prompts."),
    ] = False,
    force: Annotated[
        bool,
        typer.Option("--force", help="Overwrite an existing prompt file."),
    ] = False,
    editor: Annotated[
        bool,
        typer.Option("--editor", help="Open the prompt in $VISUAL or $EDITOR."),
    ] = False,
) -> None:
    try:
        prompt_path = _target_prompt_path(
            name,
            global_scope=global_scope,
            project=project,
        )
        _validate_add_mode(body=body, from_file=from_file, editor=editor)
        if prompt_path.exists() and not force:
            raise LaunchError(f"Prompt already exists: {prompt_path}")
        prompt_path.parent.mkdir(parents=True, exist_ok=True)
        if from_file is not None:
            copyfile(from_file, prompt_path)
        elif editor:
            existed = prompt_path.exists()
            prompt_path.write_text(
                _render_prompt_text(
                    description=description,
                    argument_hint=argument_hint,
                    body_text="",
                ),
                encoding="utf-8",
            )
            edited = click.edit(filename=str(prompt_path))
            if edited is None:
                if not existed and prompt_path.exists():
                    prompt_path.unlink()
                raise LaunchError(
                    f"Editor did not modify prompt file {prompt_path}."
                )
        else:
            assert body is not None
            prompt_path.write_text(
                _render_prompt_text(
                    description=description,
                    argument_hint=argument_hint,
                    body_text=body,
                ),
                encoding="utf-8",
            )
    except HarnessError as exc:
        _emit_error(str(exc), json_output=False)
        raise typer.Exit(code=1) from exc
    typer.echo(f"wrote {prompt_path}")


@prompts_app.command("edit")
def prompts_edit_command(
    ctx: typer.Context,
    name: Annotated[
        str,
        typer.Argument(..., help="Slash prompt name without the leading slash."),
    ],
) -> None:
    options = options_from_context(ctx)
    try:
        merged_config = _load_merged_config(options)
        definition = resolve_command(name, merged_config=merged_config)
        if definition is None or definition.source_path is None:
            raise LaunchError(
                f"Unknown slash prompt '/{name}'. "
                f"Run 'hbridge prompts add {name}' first."
            )
        typer.echo(f"editing {definition.source_path}")
        edited = click.edit(filename=str(definition.source_path))
        if edited is None:
            raise LaunchError(
                f"Editor did not modify prompt file {definition.source_path}."
            )
    except HarnessError as exc:
        _emit_error(str(exc), json_output=json_requested(options))
        raise typer.Exit(code=1) from exc


def _prompt_summary_line(definition: CommandDefinition) -> str:
    line = f"/{definition.name}"
    if definition.argument_hint:
        line = f"{line} {definition.argument_hint}"
    return f"{line} — {definition.description}"


def _emit_definition(definition: CommandDefinition) -> None:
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


def _target_prompt_path(
    name: str,
    *,
    global_scope: bool,
    project: bool,
) -> Path:
    validated_name = validate_command_name(name)
    if global_scope and project:
        raise LaunchError("Choose only one of --global or --project.")
    root = Path.cwd() / ".harnessbridge" / "prompts" if project else prompts_dir()
    return root / f"{validated_name}.md"


def _validate_add_mode(
    *,
    body: str | None,
    from_file: Path | None,
    editor: bool,
) -> None:
    selected = int(body is not None) + int(from_file is not None) + int(editor)
    if selected != 1:
        raise LaunchError(
            "Exactly one of --body, --from-file, or --editor must be provided."
        )


def _render_prompt_text(
    *,
    description: str | None,
    argument_hint: str | None,
    body_text: str,
) -> str:
    normalized_body = (
        body_text
        if body_text.endswith("\n") or not body_text
        else f"{body_text}\n"
    )
    frontmatter: list[str] = []
    if description is not None:
        frontmatter.append(f"description: {description}")
    if argument_hint is not None:
        frontmatter.append(f"argument-hint: {argument_hint}")
    if not frontmatter:
        return normalized_body
    rendered = ["---", *frontmatter, "---", ""]
    if normalized_body:
        rendered.append(normalized_body.rstrip("\n"))
    return "\n".join(rendered).rstrip() + "\n"
