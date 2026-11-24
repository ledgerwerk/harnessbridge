from __future__ import annotations

from harnessbridge.adapters.code import CodeHarness
from harnessbridge.adapters.codex_support import CodexRuntimeConfig
from harnessbridge.config import ResolvedProvider
from harnessbridge.models import RunStatus


def test_code_build_command_reuses_codex_exec_shape() -> None:
    harness = CodeHarness()

    assert harness.build_command("fix tests") == ["code", "exec", "fix tests"]
    assert harness.build_command(
        "fix tests",
        model="gpt-5.1-codex",
        variant="high",
        structured_output=True,
        final_message_path="/tmp/final.txt",
        extensions=ResolvedProvider(
            disable_extensions=True,
            name="codex",
            config=CodexRuntimeConfig(
                ephemeral=True,
                sandbox="workspace-write",
                profile="default",
                add_dirs=("../shared",),
                config_overrides={"sandbox_policy.network_access": "enabled"},
            ),
        ),
    ) == [
        "code",
        "exec",
        "--disable",
        "plugins",
        "--sandbox",
        "workspace-write",
        "--profile",
        "default",
        "--model",
        "gpt-5.1-codex",
        "-c",
        "model_reasoning_effort=high",
        "--add-dir",
        "../shared",
        "-c",
        "sandbox_policy.network_access=enabled",
        "--ephemeral",
        "--json",
        "--output-last-message",
        "/tmp/final.txt",
        "fix tests",
    ]


def test_code_capabilities_match_codex_behavior() -> None:
    capabilities = CodeHarness().capabilities()

    assert capabilities.supports_native_completion is True
    assert capabilities.supports_structured_output is True
    assert capabilities.default_structured_output is True
    assert capabilities.supports_final_message_file is True
    assert capabilities.supports_usage is True
    assert capabilities.completion_mode == "hybrid"
    assert capabilities.supports_live_events is True
    assert capabilities.supports_sessions is False
    assert capabilities.structured_output_mode == "json-lines"


def test_code_classifies_terminal_events_like_codex() -> None:
    harness = CodeHarness()

    assert (
        harness.classify_terminal_event({"type": "turn.completed"})
        == RunStatus.SUCCEEDED
    )
    assert harness.classify_terminal_event({"type": "turn.failed"}) == RunStatus.FAILED
    assert harness.classify_terminal_event({"type": "error"}) == RunStatus.FAILED
    assert harness.classify_terminal_event({"type": "turn.started"}) is None


def test_code_config_env_uses_code_home(tmp_path) -> None:
    harness_root = tmp_path / "harnesses" / "code"
    harness_root.mkdir(parents=True)

    assert CodeHarness().config_env(primary_config_root=tmp_path) == {
        "CODE_HOME": str(harness_root)
    }


def test_code_config_env_omits_missing_harness_root(tmp_path) -> None:
    assert CodeHarness().config_env(primary_config_root=tmp_path) == {}
