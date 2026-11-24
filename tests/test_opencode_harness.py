from __future__ import annotations

from harnessbridge.adapters.opencode import OpenCodeHarness
from harnessbridge.adapters.opencode_support import OpenCodeRuntimeConfig
from harnessbridge.config import ResolvedProvider
from harnessbridge.models import RunStatus


def test_opencode_build_command() -> None:
    harness = OpenCodeHarness()

    assert harness.build_command("fix tests") == ["opencode", "run", "fix tests"]
    assert harness.build_command("fix tests", model="gpt-4") == [
        "opencode",
        "run",
        "--model",
        "gpt-4",
        "fix tests",
    ]
    assert harness.build_command("fix tests", agent_name="build", variant="high") == [
        "opencode",
        "run",
        "--agent",
        "build",
        "--variant",
        "high",
        "fix tests",
    ]
    assert harness.build_command("fix tests", structured_output=True) == [
        "opencode",
        "run",
        "--format",
        "json",
        "fix tests",
    ]
    assert harness.build_command(
        "fix tests",
        session_title="rtd:12345678: fix tests",
    ) == [
        "opencode",
        "run",
        "--title",
        "rtd:12345678: fix tests",
        "fix tests",
    ]


def test_opencode_build_interactive_command() -> None:
    harness = OpenCodeHarness()
    assert harness.build_interactive_command(("Inspect repo",)) == [
        "opencode",
        "Inspect repo",
    ]
    assert harness.build_interactive_command(
        ("Inspect repo",),
        model="gpt-5",
        agent_name="architect",
        variant="high",
        cwd="/repo",
        extensions=ResolvedProvider(disable_extensions=True),
    ) == [
        "opencode",
        "--dir",
        "/repo",
        "--pure",
        "--model",
        "gpt-5",
        "--agent",
        "architect",
        "--variant",
        "high",
        "Inspect repo",
    ]


def test_opencode_build_command_disables_extensions() -> None:
    harness = OpenCodeHarness()

    assert harness.build_command(
        "fix tests",
        extensions=ResolvedProvider(disable_extensions=True),
    ) == ["opencode", "run", "--pure", "fix tests"]


def test_opencode_prompt_suffix_only_when_done_file_provided() -> None:
    harness = OpenCodeHarness()

    assert harness.inject_prompt_suffix("fix tests", None) == "fix tests"
    assert "done.json" in harness.inject_prompt_suffix("fix tests", "/tmp/done.json")


def test_opencode_availability_handles_missing_executable(monkeypatch) -> None:
    harness = OpenCodeHarness()
    monkeypatch.setattr("shutil.which", lambda _: None)

    assert harness.is_available() is False


def test_opencode_classifies_terminal_events() -> None:
    harness = OpenCodeHarness()

    assert (
        harness.classify_terminal_event({"type": "session.completed"})
        == RunStatus.SUCCEEDED
    )
    assert (
        harness.classify_terminal_event({"event": "session.completed"})
        == RunStatus.SUCCEEDED
    )
    assert harness.classify_terminal_event({"type": "session.started"}) is None


def test_opencode_capabilities() -> None:
    capabilities = OpenCodeHarness().capabilities()

    assert capabilities.supports_native_completion is True
    assert capabilities.supports_structured_output is True
    assert capabilities.default_structured_output is True
    assert capabilities.supports_final_message_file is False
    assert capabilities.supports_usage is True
    assert capabilities.completion_mode == "hybrid"
    assert capabilities.supports_live_events is True
    assert capabilities.supports_sessions is True
    assert capabilities.structured_output_mode == "json-lines"


def test_opencode_default_structured_output_is_enabled() -> None:
    assert OpenCodeHarness().default_structured_output() is True


def test_opencode_config_env_prefers_config_file(tmp_path) -> None:
    harness_root = tmp_path / "harnesses" / "opencode"
    harness_root.mkdir(parents=True)
    config_file = harness_root / "config.json"
    config_file.write_text("{}", encoding="utf-8")

    assert OpenCodeHarness().config_env(primary_config_root=tmp_path) == {
        "OPENCODE_CONFIG": str(config_file)
    }


def test_opencode_config_env_falls_back_to_config_dir(tmp_path) -> None:
    harness_root = tmp_path / "harnesses" / "opencode"
    harness_root.mkdir(parents=True)

    assert OpenCodeHarness().config_env(primary_config_root=tmp_path) == {
        "OPENCODE_CONFIG_DIR": str(harness_root)
    }


def test_opencode_config_env_omits_missing_harness_root(tmp_path) -> None:
    assert OpenCodeHarness().config_env(primary_config_root=tmp_path) == {}


def test_opencode_runtime_env_uses_provider_settings() -> None:
    env = OpenCodeHarness().runtime_env(
        extensions=ResolvedProvider(
            name="opencode",
            config=OpenCodeRuntimeConfig(
                disable_prune=True,
                disable_autocompact=False,
                permission_json='{"mode":"accept"}',
            ),
        )
    )

    assert env == {
        "OPENCODE_DISABLE_PRUNE": "true",
        "OPENCODE_DISABLE_AUTOCOMPACT": "false",
        "OPENCODE_PERMISSION": '{"mode":"accept"}',
    }
