from __future__ import annotations

import pytest

from harnessbridge.adapters.codex import CodexHarness
from harnessbridge.adapters.codex_support import CodexRuntimeConfig
from harnessbridge.config import HarnessExtensions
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
        extensions=HarnessExtensions(codex=CodexRuntimeConfig(ephemeral=True)),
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
        extensions=HarnessExtensions(codex=CodexRuntimeConfig(ephemeral=False)),
    ) == ["codex", "exec", "fix tests"]


def test_codex_build_command_disables_plugins() -> None:
    harness = CodexHarness()

    assert harness.build_command(
        "fix tests",
        extensions=HarnessExtensions(disable_extensions=True),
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
