from __future__ import annotations

import pytest

from harnessbridge.adapters.pi import PiHarness
from harnessbridge.adapters.pi_support import PiRuntimeConfig
from harnessbridge.config import ResolvedProvider
from harnessbridge.errors import LaunchError
from harnessbridge.models import RunStatus


def test_pi_build_command_defaults_to_one_shot_text_mode() -> None:
    harness = PiHarness()

    assert harness.build_command("fix tests") == [
        "pi",
        "-p",
        "--mode",
        "text",
        "--no-session",
    ]


def test_pi_build_command_supports_structured_output_mode() -> None:
    harness = PiHarness()

    assert harness.build_command("fix tests", structured_output=True) == [
        "pi",
        "-p",
        "--mode",
        "json",
        "--no-session",
    ]


def test_pi_default_structured_output_is_enabled() -> None:
    assert PiHarness().default_structured_output() is True


def test_pi_build_command_disables_extensions() -> None:
    harness = PiHarness()

    assert harness.build_command(
        "fix tests",
        extensions=ResolvedProvider(disable_extensions=True),
    ) == ["pi", "-p", "--mode", "text", "--no-extensions", "--no-session"]


def test_pi_build_command_does_not_duplicate_provider_in_prefixed_model() -> None:
    harness = PiHarness()

    command = harness.build_command(
        "fix tests",
        model="openai/gpt-5",
        extensions=ResolvedProvider(
            name="pi",
            config=PiRuntimeConfig(
                provider="openai",
                variant="high",
                thinking="high",
                tools=("read", "grep"),
                no_session=True,
                offline=True,
            ),
        ),
    )

    assert command == [
        "pi",
        "-p",
        "--mode",
        "text",
        "--model",
        "openai/gpt-5",
        "--thinking",
        "high",
        "--tools",
        "read,grep",
        "--no-session",
        "--offline",
    ]


def test_pi_build_command_uses_provider_flag_for_bare_model() -> None:
    harness = PiHarness()

    command = harness.build_command(
        "fix tests",
        model="gpt-5",
        extensions=ResolvedProvider(
            name="pi",
            config=PiRuntimeConfig(
                provider="openai",
                variant="high",
                thinking="high",
                no_session=True,
            ),
        ),
    )

    assert command == [
        "pi",
        "-p",
        "--mode",
        "text",
        "--model",
        "gpt-5",
        "--provider",
        "openai",
        "--thinking",
        "high",
        "--no-session",
    ]


def test_pi_build_command_supports_session_resume_modes() -> None:
    harness = PiHarness()

    command = harness.build_command(
        "summarize the latest changes",
        extensions=ResolvedProvider(
            name="pi",
            config=PiRuntimeConfig(
                no_session=False,
                continue_last=True,
                session_dir="/tmp/pi-sessions",
            ),
        ),
    )

    assert command == [
        "pi",
        "-p",
        "--mode",
        "text",
        "--continue",
        "--session-dir",
        "/tmp/pi-sessions",
    ]


def test_pi_build_command_uses_normalized_variant() -> None:
    harness = PiHarness()

    with pytest.raises(LaunchError, match="does not support --agent"):
        harness.build_command("fix tests", agent_name="review")
    assert harness.build_command("fix tests", variant="high") == [
        "pi",
        "-p",
        "--mode",
        "text",
        "--thinking",
        "high",
        "--no-session",
    ]


def test_pi_build_command_rejects_conflicting_variant_and_legacy_thinking() -> None:
    harness = PiHarness()

    with pytest.raises(LaunchError, match="--variant and --pi-thinking conflict"):
        harness.build_command(
            "fix tests",
            variant="high",
            extensions=ResolvedProvider(
                name="pi",
                config=PiRuntimeConfig(
                    variant="low",
                    thinking="low",
                ),
            ),
        )


def test_pi_build_command_emits_resume_flag() -> None:
    harness = PiHarness()

    command = harness.build_command(
        "resume the previous work",
        extensions=ResolvedProvider(
            name="pi",
            config=PiRuntimeConfig(
                no_session=False,
                resume="session-123",
            ),
        ),
    )

    assert command == [
        "pi",
        "-p",
        "--mode",
        "text",
        "--resume",
        "session-123",
    ]


def test_pi_build_interactive_command_preserves_native_message_argv() -> None:
    harness = PiHarness()

    assert harness.build_interactive_command(
        ["Read package.json", "What dependencies do we have?"],
    ) == [
        "pi",
        "Read package.json",
        "What dependencies do we have?",
    ]


def test_pi_build_interactive_command_supports_provider_flags() -> None:
    harness = PiHarness()

    command = harness.build_interactive_command(
        ["/login"],
        model="gpt-5",
        extensions=ResolvedProvider(
            name="pi",
            config=PiRuntimeConfig(
                provider="openai",
                thinking="high",
                variant="high",
                no_session=False,
            ),
        ),
    )

    assert command == [
        "pi",
        "--model",
        "gpt-5",
        "--provider",
        "openai",
        "--thinking",
        "high",
        "/login",
    ]


def test_pi_build_list_models_command_supports_search() -> None:
    harness = PiHarness()

    assert harness.build_list_models_command("gpt") == [
        "pi",
        "--list-models",
        "gpt",
    ]


def test_pi_build_list_models_command_supports_provider() -> None:
    harness = PiHarness()

    command = harness.build_list_models_command(
        "gpt",
        extensions=ResolvedProvider(
            name="pi", config=PiRuntimeConfig(provider="openai", no_session=False)
        ),
    )

    assert command == [
        "pi",
        "--provider",
        "openai",
        "--list-models",
        "gpt",
    ]


def test_pi_build_install_command_supports_npm_source() -> None:
    harness = PiHarness()

    assert harness.build_install_command("npm:@thesethrose/pi-zai-provider") == [
        "pi",
        "install",
        "npm:@thesethrose/pi-zai-provider",
    ]


def test_pi_build_install_command_supports_project_local_flag() -> None:
    harness = PiHarness()

    assert harness.build_install_command("npm:@foo/bar", local=True) == [
        "pi",
        "install",
        "npm:@foo/bar",
        "-l",
    ]


def test_pi_build_install_command_rejects_blank_source() -> None:
    harness = PiHarness()

    with pytest.raises(LaunchError, match="install source"):
        harness.build_install_command("   ")


def test_pi_capabilities() -> None:
    capabilities = PiHarness().capabilities()

    assert capabilities.supports_native_completion is True
    assert capabilities.supports_structured_output is True
    assert capabilities.default_structured_output is True
    assert capabilities.supports_final_message_file is False
    assert capabilities.supports_usage is True
    assert capabilities.completion_mode == "hybrid"
    assert capabilities.supports_live_events is True
    assert capabilities.supports_sessions is True
    assert capabilities.structured_output_mode == "event-stream"


def test_pi_requests_prompt_via_stdin() -> None:
    assert PiHarness().prompt_via_stdin() is True


def test_pi_session_update_uses_session_event_id() -> None:
    harness = PiHarness()

    assert harness.session_update_from_event(
        {"type": "session", "id": "session-123"}
    ) == {"session_id": "session-123"}


def test_pi_classifies_agent_end_as_success() -> None:
    harness = PiHarness()

    assert harness.classify_terminal_event({"type": "agent_end"}) == RunStatus.SUCCEEDED


def test_pi_does_not_classify_tool_use_turn_end_as_terminal() -> None:
    harness = PiHarness()

    assert (
        harness.classify_terminal_event(
            {
                "type": "turn_end",
                "message": {
                    "role": "assistant",
                    "stopReason": "toolUse",
                    "content": [
                        {
                            "type": "toolCall",
                            "name": "bash",
                            "arguments": {"command": "pytest -q"},
                        }
                    ],
                },
            }
        )
        is None
    )


def test_pi_classifies_final_text_turn_end_as_success() -> None:
    harness = PiHarness()

    assert (
        harness.classify_terminal_event(
            {
                "type": "turn_end",
                "message": {
                    "role": "assistant",
                    "stopReason": "stop",
                    "content": [{"type": "text", "text": "done"}],
                },
            }
        )
        == RunStatus.SUCCEEDED
    )


def test_pi_config_env_uses_primary_root(tmp_path) -> None:
    harness_root = tmp_path / "harnesses" / "pi"
    harness_root.mkdir(parents=True)
    (harness_root / "settings.json").write_text("{}", encoding="utf-8")

    assert PiHarness().config_env(primary_config_root=tmp_path) == {
        "PI_CODING_AGENT_DIR": str(harness_root)
    }


def test_pi_config_env_uses_primary_root_with_auth(tmp_path) -> None:
    harness_root = tmp_path / "harnesses" / "pi"
    harness_root.mkdir(parents=True)
    (harness_root / "auth.json").write_text('{"opencode-go": {}}', encoding="utf-8")

    assert PiHarness().config_env(primary_config_root=tmp_path) == {
        "PI_CODING_AGENT_DIR": str(harness_root)
    }


def test_pi_config_env_omits_empty_auth_only_harness_root(tmp_path) -> None:
    harness_root = tmp_path / "harnesses" / "pi"
    harness_root.mkdir(parents=True)
    (harness_root / "auth.json").write_text("{}", encoding="utf-8")

    assert PiHarness().config_env(primary_config_root=tmp_path) == {}


def test_pi_config_env_omits_missing_harness_root(tmp_path) -> None:
    assert PiHarness().config_env(primary_config_root=tmp_path) == {}
