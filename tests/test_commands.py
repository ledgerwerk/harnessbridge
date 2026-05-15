from __future__ import annotations

from pathlib import Path

import pytest

from harnessbridge.commands import (
    discover_commands,
    expand_slash_commands,
    load_command_definition,
    resolve_command,
)
from harnessbridge.config import ConfigLayer, merge_config_layers
from harnessbridge.errors import LaunchError


def test_load_command_definition_parses_restricted_frontmatter(tmp_path: Path) -> None:
    command_file = tmp_path / "review.md"
    command_file.write_text(
        "\n".join(
            [
                "---",
                'description: "Review files"',
                "agent: review",
                "model: gpt-5",
                "---",
                "Review these files:",
                "$@",
                "",
            ]
        ),
        encoding="utf-8",
    )

    definition = load_command_definition(command_file)

    assert definition.name == "review"
    assert definition.description == "Review files"
    assert definition.agent == "review"
    assert definition.model == "gpt-5"
    assert definition.body == "Review these files:\n$@\n"


def test_load_command_definition_infers_description_from_body(tmp_path: Path) -> None:
    command_file = tmp_path / "coverage.md"
    command_file.write_text(
        "Increase coverage by adding $1 tests.\n",
        encoding="utf-8",
    )

    definition = load_command_definition(command_file)

    assert definition.description == "Increase coverage by adding $1 tests."
    assert definition.body == "Increase coverage by adding $1 tests.\n"


def test_load_command_definition_parses_argument_hint(tmp_path: Path) -> None:
    command_file = tmp_path / "review.md"
    command_file.write_text(
        "---\nargument-hint: \"<PR-URL>\"\n---\nReview $1\n",
        encoding="utf-8",
    )

    definition = load_command_definition(command_file)

    assert definition.description == "Review $1"
    assert definition.argument_hint == "<PR-URL>"


def test_load_command_definition_rejects_unknown_frontmatter_key(
    tmp_path: Path,
) -> None:
    command_file = tmp_path / "review.md"
    command_file.write_text(
        "\n".join(
            [
                "---",
                "description: Review files",
                "unknown: nope",
                "---",
                "Body",
            ]
        ),
        encoding="utf-8",
    )

    with pytest.raises(LaunchError, match="Unknown frontmatter key"):
        load_command_definition(command_file)


def test_discover_commands_respects_layer_precedence(tmp_path: Path) -> None:
    global_root = tmp_path / "global"
    project_root = tmp_path / "project"
    explicit_root = tmp_path / "explicit"
    for root, description in (
        (global_root, "global"),
        (project_root, "project"),
        (explicit_root, "explicit"),
    ):
        commands_dir = root / "commands"
        commands_dir.mkdir(parents=True)
        (commands_dir / "test.md").write_text(
            f"---\ndescription: {description}\n---\n{description}\n",
            encoding="utf-8",
        )

    merged_config = merge_config_layers(
        [
            ConfigLayer("global", global_root, global_root / "config.toml", {}),
            ConfigLayer("project", project_root, project_root / "config.toml", {}),
            ConfigLayer("explicit", explicit_root, explicit_root / "config.toml", {}),
        ],
        primary_root=explicit_root,
    )

    command_files = discover_commands(merged_config)
    definition = resolve_command("test", command_files=command_files)

    assert definition is not None
    assert definition.description == "explicit"
    assert definition.source_path == (explicit_root / "commands" / "test.md").resolve()


def test_discover_prompts_directory_overrides_commands_directory(
    tmp_path: Path,
) -> None:
    commands_dir = tmp_path / "commands"
    prompts_dir = tmp_path / "prompts"
    commands_dir.mkdir()
    prompts_dir.mkdir()
    (commands_dir / "review.md").write_text(
        "---\ndescription: old\n---\nold\n",
        encoding="utf-8",
    )
    (prompts_dir / "review.md").write_text(
        "---\ndescription: new\nargument-hint: \"<path>\"\n---\nnew\n",
        encoding="utf-8",
    )
    merged_config = merge_config_layers(
        [ConfigLayer("project", tmp_path, tmp_path / "config.toml", {})],
        primary_root=tmp_path,
    )

    definition = resolve_command("review", merged_config=merged_config)

    assert definition is not None
    assert definition.description == "new"
    assert definition.argument_hint == "<path>"
    assert definition.source_kind == "prompt"
    assert definition.source_path == (prompts_dir / "review.md").resolve()


def test_expand_slash_commands_supports_placeholders_and_escape(tmp_path: Path) -> None:
    commands_dir = tmp_path / "commands"
    commands_dir.mkdir()
    review_file = commands_dir / "review.md"
    review_file.write_text(
        "\n".join(
            [
                "---",
                "description: Review selected files",
                "agent: review",
                "---",
                "Files:",
                "$@",
                "First: $1",
                "Count: $#",
                "Dollar: $$",
                "",
            ]
        ),
        encoding="utf-8",
    )

    expanded = expand_slash_commands(
        "Intro\n  /review one.py two.py\n//review literal\n",
        command_files={"review": review_file},
    )

    assert expanded.text == (
        "Intro\n"
        "  Files:\n"
        "  one.py two.py\n"
        "  First: one.py\n"
        "  Count: 2\n"
        "  Dollar: $\n"
        "/review literal\n"
    )
    assert expanded.applied_runtime_overrides["agent_name"].value == "review"
    assert expanded.invocations[0].args == ("one.py", "two.py")


def test_expand_slash_commands_supports_argument_slices(tmp_path: Path) -> None:
    command_file = tmp_path / "coverage.md"
    command_file.write_text(
        (
            "---\n"
            "description: coverage\n"
            "---\n"
            "All: $ARGUMENTS\n"
            "Tail: ${@:2}\n"
            "One: ${@:2:1}\n"
        ),
        encoding="utf-8",
    )

    expanded = expand_slash_commands(
        "/coverage a b c\n",
        command_files={"coverage": command_file},
    )

    assert expanded.text == "All: a b c\nTail: b c\nOne: b\n"


def test_expand_slash_commands_applies_external_prompt_args_to_top_level(
    tmp_path: Path,
) -> None:
    command_file = tmp_path / "coverage.md"
    command_file.write_text(
        "---\ndescription: coverage\n---\nIncrease coverage by adding $1 tests.\n",
        encoding="utf-8",
    )

    expanded = expand_slash_commands(
        "/coverage\n",
        command_files={"coverage": command_file},
        prompt_args=("1",),
    )

    assert expanded.text == "Increase coverage by adding 1 tests.\n"
    assert expanded.invocations[0].args == ("1",)


def test_expand_slash_commands_prefers_inline_args_over_external_prompt_args(
    tmp_path: Path,
) -> None:
    command_file = tmp_path / "coverage.md"
    command_file.write_text(
        "---\ndescription: coverage\n---\nIncrease coverage by adding $1 tests.\n",
        encoding="utf-8",
    )

    expanded = expand_slash_commands(
        "/coverage 2\n",
        command_files={"coverage": command_file},
        prompt_args=("1",),
    )

    assert expanded.text == "Increase coverage by adding 2 tests.\n"
    assert expanded.invocations[0].args == ("2",)


def test_expand_slash_commands_detects_cycles(tmp_path: Path) -> None:
    commands_dir = tmp_path / "commands"
    commands_dir.mkdir()
    (commands_dir / "a.md").write_text(
        "---\ndescription: a\n---\n/b\n",
        encoding="utf-8",
    )
    (commands_dir / "b.md").write_text(
        "---\ndescription: b\n---\n/a\n",
        encoding="utf-8",
    )

    with pytest.raises(LaunchError, match="a -> b -> a"):
        expand_slash_commands(
            "/a\n",
            command_files={
                "a": commands_dir / "a.md",
                "b": commands_dir / "b.md",
            },
        )


def test_discover_commands_rejects_invalid_filename(tmp_path: Path) -> None:
    config_root = tmp_path / "config"
    commands_dir = config_root / "commands"
    commands_dir.mkdir(parents=True)
    (commands_dir / "bad name.md").write_text(
        "---\ndescription: bad\n---\nbody\n",
        encoding="utf-8",
    )
    merged_config = merge_config_layers(
        [ConfigLayer("project", config_root, config_root / "config.toml", {})],
        primary_root=config_root,
    )

    with pytest.raises(LaunchError, match="Invalid command filename"):
        discover_commands(merged_config)


def test_expand_slash_commands_rejects_invalid_argument_slice(tmp_path: Path) -> None:
    command_file = tmp_path / "coverage.md"
    command_file.write_text(
        "---\ndescription: coverage\n---\nBad: ${@:0}\n",
        encoding="utf-8",
    )

    with pytest.raises(LaunchError, match="Invalid argument slice placeholder"):
        expand_slash_commands(
            "/coverage a b c\n",
            command_files={"coverage": command_file},
        )
