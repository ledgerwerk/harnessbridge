from __future__ import annotations

from harnessbridge.adapters.copilot import CopilotHarness
from harnessbridge.adapters.copilot_support import CopilotRuntimeConfig
from harnessbridge.config import ResolvedProvider
from harnessbridge.models import RunStatus


def test_copilot_build_command() -> None:
    harness = CopilotHarness()

    assert harness.build_command("fix tests") == [
        "copilot",
        "-p",
        "fix tests",
        "--no-ask-user",
        "--stream",
        "off",
        "--allow-all-tools",
        "-s",
    ]
    assert harness.build_command("fix tests", live_output=True) == [
        "copilot",
        "-p",
        "fix tests",
        "--no-ask-user",
        "--stream",
        "on",
        "--allow-all-tools",
        "-s",
    ]
    assert harness.build_command("fix tests", model="gpt-4") == [
        "copilot",
        "-p",
        "fix tests",
        "--no-ask-user",
        "--stream",
        "off",
        "--model",
        "gpt-4",
        "--allow-all-tools",
        "-s",
    ]
    assert harness.build_command("fix tests", agent_name="review", variant="high") == [
        "copilot",
        "-p",
        "fix tests",
        "--no-ask-user",
        "--stream",
        "off",
        "--agent",
        "review",
        "--effort",
        "high",
        "--allow-all-tools",
        "-s",
    ]
    assert harness.build_command("fix tests", structured_output=True) == [
        "copilot",
        "-p",
        "fix tests",
        "--no-ask-user",
        "--stream",
        "off",
        "--allow-all-tools",
        "--output-format",
        "json",
    ]


def test_copilot_build_command_supports_permission_and_resume_flags() -> None:
    harness = CopilotHarness()
    extensions = ResolvedProvider(
        name="copilot",
        config=CopilotRuntimeConfig(
            permission_preset="allow-all",
            add_dirs=("/tmp/workspace", "/tmp/shared"),
            allow_all_paths=True,
            allow_tools=("shell(git:*)",),
            deny_tools=("shell(git push)",),
            allow_urls=("github.com",),
            deny_urls=("malicious-site.com",),
            allow_all_urls=True,
            continue_last=True,
        ),
    )

    assert harness.build_command("fix tests", extensions=extensions) == [
        "copilot",
        "-p",
        "fix tests",
        "--no-ask-user",
        "--stream",
        "off",
        "--allow-all",
        "--add-dir",
        "/tmp/workspace",
        "--add-dir",
        "/tmp/shared",
        "--allow-all-paths",
        "--allow-tool=shell(git:*)",
        "--deny-tool=shell(git push)",
        "--allow-url=github.com",
        "--deny-url=malicious-site.com",
        "--allow-all-urls",
        "--continue",
        "-s",
    ]


def test_copilot_build_command_supports_resume_picker_and_session_id() -> None:
    harness = CopilotHarness()

    picker_extensions = ResolvedProvider(
        name="copilot", config=CopilotRuntimeConfig(resume="picker")
    )
    session_extensions = ResolvedProvider(
        name="copilot", config=CopilotRuntimeConfig(resume="1234-session")
    )

    assert "--resume" in harness.build_command(
        "fix tests", extensions=picker_extensions
    )
    assert "--resume=1234-session" in harness.build_command(
        "fix tests", extensions=session_extensions
    )


def test_copilot_prompt_suffix_only_when_done_file_provided() -> None:
    harness = CopilotHarness()

    assert harness.inject_prompt_suffix("fix tests", None) == "fix tests"
    assert "done.json" in harness.inject_prompt_suffix("fix tests", "/tmp/done.json")


def test_copilot_availability_handles_missing_executable(monkeypatch) -> None:
    harness = CopilotHarness()
    monkeypatch.setattr("shutil.which", lambda _: None)

    assert harness.is_available() is False


def test_copilot_classifies_terminal_events() -> None:
    harness = CopilotHarness()

    assert (
        harness.classify_terminal_event({"event": "sessionEnd"}) == RunStatus.SUCCEEDED
    )
    assert (
        harness.classify_terminal_event({"type": "sessionEnd"}) == RunStatus.SUCCEEDED
    )
    assert (
        harness.classify_terminal_event({"hookEventName": "sessionEnd"})
        == RunStatus.SUCCEEDED
    )
    assert harness.classify_terminal_event({"event": "turnStart"}) is None


def test_copilot_capabilities() -> None:
    capabilities = CopilotHarness().capabilities()

    assert capabilities.supports_native_completion is True
    assert capabilities.supports_structured_output is True
    assert capabilities.default_structured_output is True
    assert capabilities.supports_final_message_file is False
    assert capabilities.supports_usage is True
    assert capabilities.completion_mode == "hybrid"
    assert capabilities.supports_live_events is True
    assert capabilities.supports_sessions is True
    assert capabilities.structured_output_mode == "json-lines"


def test_copilot_default_structured_output_is_enabled() -> None:
    assert CopilotHarness().default_structured_output() is True


def test_copilot_config_env_uses_primary_root(tmp_path) -> None:
    harness_root = tmp_path / "harnesses" / "copilot"
    harness_root.mkdir(parents=True)

    assert CopilotHarness().config_env(primary_config_root=tmp_path) == {
        "COPILOT_HOME": str(harness_root)
    }


def test_copilot_config_env_omits_missing_harness_root(tmp_path) -> None:
    assert CopilotHarness().config_env(primary_config_root=tmp_path) == {}
