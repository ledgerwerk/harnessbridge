from __future__ import annotations

import pytest

from harnessbridge.adapters.codex import CodexHarness
from harnessbridge.adapters.codex_support import CodexRuntimeConfig
from harnessbridge.config import ResolvedProvider
from harnessbridge.errors import LaunchError
from harnessbridge.models import RunStatus


def test_codex_build_command() -> None:
    harness = CodexHarness()

    assert harness.build_command("fix tests") == ["codex", "exec", "fix tests"]
    assert harness.build_command("fix tests", model="gpt-4") == [
        "codex",
        "exec",
        "--model",
        "gpt-4",
        "fix tests",
    ]
    assert harness.build_command(
        "fix tests",
        variant="high",
    ) == [
        "codex",
        "exec",
        "-c",
        "model_reasoning_effort=high",
        "fix tests",
    ]
    assert harness.build_command(
        "fix tests",
        model="gpt-4",
        variant="high",
        structured_output=True,
        final_message_path="/tmp/final.txt",
        extensions=ResolvedProvider(
            name="codex", config=CodexRuntimeConfig(ephemeral=True)
        ),
    ) == [
        "codex",
        "exec",
        "--model",
        "gpt-4",
        "-c",
        "model_reasoning_effort=high",
        "--ephemeral",
        "--json",
        "--output-last-message",
        "/tmp/final.txt",
        "fix tests",
    ]
    assert harness.build_command(
        "fix tests",
        extensions=ResolvedProvider(
            name="codex", config=CodexRuntimeConfig(ephemeral=False)
        ),
    ) == ["codex", "exec", "fix tests"]


def test_codex_build_interactive_command() -> None:
    harness = CodexHarness()
    assert harness.build_interactive_command(("Inspect repo",)) == [
        "codex",
        "Inspect repo",
    ]
    assert harness.build_interactive_command(
        ("Inspect repo",),
        model="gpt-5",
        variant="high",
        cwd="/repo",
        extensions=ResolvedProvider(
            name="codex", config=CodexRuntimeConfig(profile="readonly")
        ),
    ) == [
        "codex",
        "-C",
        "/repo",
        "--profile",
        "readonly",
        "--model",
        "gpt-5",
        "-c",
        "model_reasoning_effort=high",
        "Inspect repo",
    ]


def test_codex_build_command_disables_plugins() -> None:
    harness = CodexHarness()

    assert harness.build_command(
        "fix tests",
        extensions=ResolvedProvider(disable_extensions=True),
    ) == ["codex", "exec", "--disable", "plugins", "fix tests"]


def test_codex_rejects_agent_name() -> None:
    harness = CodexHarness()

    with pytest.raises(LaunchError, match="does not support --agent"):
        harness.build_command("fix tests", agent_name="build")


def test_codex_prompt_suffix_only_when_done_file_provided() -> None:
    harness = CodexHarness()

    assert harness.inject_prompt_suffix("fix tests", None) == "fix tests"
    assert "done.json" in harness.inject_prompt_suffix("fix tests", "/tmp/done.json")


def test_codex_availability_handles_missing_executable(monkeypatch) -> None:
    harness = CodexHarness()
    monkeypatch.setattr("shutil.which", lambda _: None)

    assert harness.is_available() is False


def test_codex_classifies_terminal_events() -> None:
    harness = CodexHarness()

    assert (
        harness.classify_terminal_event({"type": "turn.completed"})
        == RunStatus.SUCCEEDED
    )
    assert harness.classify_terminal_event({"type": "turn.failed"}) == RunStatus.FAILED
    assert harness.classify_terminal_event({"type": "error"}) == RunStatus.FAILED
    assert harness.classify_terminal_event({"type": "turn.started"}) is None


def test_codex_capabilities() -> None:
    capabilities = CodexHarness().capabilities()

    assert capabilities.supports_native_completion is True
    assert capabilities.supports_structured_output is True
    assert capabilities.default_structured_output is True
    assert capabilities.supports_final_message_file is True
    assert capabilities.supports_usage is True
    assert capabilities.completion_mode == "hybrid"
    assert capabilities.supports_live_events is True
    assert capabilities.supports_sessions is False
    assert capabilities.structured_output_mode == "json-lines"


def test_codex_config_env_uses_primary_root(tmp_path) -> None:
    harness_root = tmp_path / "harnesses" / "codex"
    harness_root.mkdir(parents=True)

    assert CodexHarness().config_env(primary_config_root=tmp_path) == {
        "CODEX_HOME": str(harness_root)
    }


def test_codex_config_env_omits_missing_harness_root(tmp_path) -> None:
    assert CodexHarness().config_env(primary_config_root=tmp_path) == {}


def test_codex_build_command_full_flag_order() -> None:
    """Verify full documented flag order: -C → --disable plugins → --sandbox →
    --profile → --model → -c reasoning → --add-dir → -c overrides →
    --ephemeral → --dangerously-bypass → --json → --output-last-message → prompt."""
    harness = CodexHarness()

    cmd = harness.build_command(
        "fix tests",
        cwd="/workspace",
        model="o4-mini",
        variant="high",
        structured_output=True,
        final_message_path="/tmp/final.txt",
        extensions=ResolvedProvider(
            disable_extensions=True,
            name="codex",
            config=CodexRuntimeConfig(
                ephemeral=True,
                sandbox="network-disabled",
                profile="strict",
                add_dirs=("/extra/dir",),
                config_overrides={"foo": "bar", "baz": "qux"},
            ),
        ),
    )

    assert cmd[0:3] == ["codex", "exec", "-C"]
    assert "/workspace" in cmd
    cwd_idx = cmd.index("-C")
    assert cmd[cwd_idx + 1] == "/workspace"
    assert "--disable" in cmd
    assert "plugins" in cmd
    assert "--sandbox" in cmd
    sandbox_idx = cmd.index("--sandbox")
    assert cmd[sandbox_idx + 1] == "network-disabled"
    assert "--profile" in cmd
    profile_idx = cmd.index("--profile")
    assert cmd[profile_idx + 1] == "strict"
    assert "--model" in cmd
    model_idx = cmd.index("--model")
    assert cmd[model_idx + 1] == "o4-mini"
    assert "--add-dir" in cmd
    add_dir_idx = cmd.index("--add-dir")
    assert cmd[add_dir_idx + 1] == "/extra/dir"
    assert "--ephemeral" in cmd
    assert "--json" in cmd
    assert "--output-last-message" in cmd
    final_idx = cmd.index("--output-last-message")
    assert cmd[final_idx + 1] == "/tmp/final.txt"
    assert cmd[-1] == "fix tests"

    # Verify flag ordering is correct
    assert cwd_idx < cmd.index("--disable")
    assert cmd.index("--disable") < sandbox_idx
    assert sandbox_idx < profile_idx
    assert profile_idx < model_idx
    assert model_idx < add_dir_idx
    assert add_dir_idx < cmd.index("--ephemeral")
    assert cmd.index("--ephemeral") < cmd.index("--json")


def test_codex_build_command_dangerously_bypass() -> None:
    harness = CodexHarness()

    cmd = harness.build_command(
        "fix tests",
        extensions=ResolvedProvider(
            name="codex",
            config=CodexRuntimeConfig(dangerously_bypass_approvals_and_sandbox=True),
        ),
    )

    assert "--dangerously-bypass-approvals-and-sandbox" in cmd
    assert "--sandbox" not in cmd


def test_codex_build_command_multiple_add_dirs() -> None:
    harness = CodexHarness()

    cmd = harness.build_command(
        "fix tests",
        extensions=ResolvedProvider(
            name="codex",
            config=CodexRuntimeConfig(add_dirs=("/dir1", "/dir2", "/dir3")),
        ),
    )

    assert cmd.count("--add-dir") == 3
    assert "/dir1" in cmd
    assert "/dir2" in cmd
    assert "/dir3" in cmd


def test_codex_build_command_config_overrides() -> None:
    harness = CodexHarness()

    cmd = harness.build_command(
        "fix tests",
        extensions=ResolvedProvider(
            name="codex",
            config=CodexRuntimeConfig(
                config_overrides={"key1": "val1", "key2": "val2"}
            ),
        ),
    )

    assert "-c" in cmd
    c_indices = [i for i, v in enumerate(cmd) if v == "-c"]
    pairs = {cmd[i + 1].split("=")[0]: cmd[i + 1].split("=")[1] for i in c_indices}
    assert pairs.get("key1") == "val1"
    assert pairs.get("key2") == "val2"
