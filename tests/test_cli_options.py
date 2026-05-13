from __future__ import annotations

from dataclasses import replace

from harnessbridge.cli.cli_artifacts import ArtifactDestinations
from harnessbridge.cli.cli_options import (
    CLIOptions,
    effective_live_view,
    event_filter_set,
    json_requested,
    requested_output_mode,
    resolve_output_mode,
)


def test_cli_options_empty_uses_expected_defaults() -> None:
    options = CLIOptions.empty()

    assert options.harness is None
    assert options.event_filter == ()
    assert options.env_items == ()
    assert options.live_output is False
    assert effective_live_view(options) == "spinner"
    assert options.verbosity == "normal"


def test_cli_options_from_callback_normalizes_lists_and_filter() -> None:
    options = CLIOptions.from_callback(
        harness="copilot",
        model="gpt-5",
        agent_name="build",
        variant="high",
        config_profile="review",
        session_mode="persistent",
        disable_extensions=True,
        title="title",
        codex_ephemeral=None,
        copilot_permission_preset="allow-all",
        copilot_add_dirs=["/tmp/work"],
        copilot_allow_all_paths=True,
        copilot_allow_tools=["shell(ls)"],
        copilot_deny_tools=["shell(rm)"],
        copilot_allow_urls=["github.com"],
        copilot_deny_urls=["example.com"],
        copilot_allow_all_urls=False,
        copilot_continue=True,
        copilot_resume="session-1",
        opencode_auto_title=None,
        opencode_title_prefix=None,
        opencode_disable_prune=None,
        opencode_disable_autocompact=None,
        opencode_disable_claude_code_skills=None,
        opencode_disable_default_plugins=None,
        opencode_permission_json=None,
        pi_provider=None,
        pi_thinking=None,
        pi_tools=None,
        pi_no_tools=None,
        pi_no_session=None,
        pi_session_dir=None,
        pi_continue=None,
        pi_resume=None,
        pi_offline=None,
        config_file=None,
        cwd=None,
        read_roots=None,
        write_roots=None,
        timeout=30.0,
        done_file=None,
        prompt_template_file=None,
        artifact_dir=None,
        transcript_dir=None,
        stdout_transcript_path=None,
        stderr_transcript_path=None,
        event_transcript_path=None,
        result_file=None,
        save_final_message_path=None,
        markdown_report_path=None,
        capture_strategy="tail",
        max_stdout_bytes=10,
        max_stderr_bytes=20,
        max_combined_output_bytes=30,
        collect_events=False,
        collect_usage=True,
        event_filter="turn.completed, turn.started",
        show_events=False,
        hide_stdout=True,
        env_items=["FROM_CLI=1"],
        env_file=None,
        output_mode="json",
        view_mode=None,
        json_output=None,
        live_output=True,
        live_view="events",
        present_live=False,
        live_style="plain",
        live_max_steps=12,
        live_include_stdout=False,
        rich_output=True,
        verbosity="verbose",
        run_output_command=True,
        yes=True,
    )

    assert options.copilot_add_dirs == ("/tmp/work",)
    assert options.copilot_allow_tools == ("shell(ls)",)
    assert options.copilot_deny_tools == ("shell(rm)",)
    assert options.copilot_allow_urls == ("github.com",)
    assert options.copilot_deny_urls == ("example.com",)
    assert options.event_filter == ("turn.completed", "turn.started")
    assert event_filter_set(options) == frozenset({"turn.completed", "turn.started"})
    assert effective_live_view(options) == "events"
    assert options.config_profile == "review"
    assert options.session_mode == "persistent"
    assert options.disable_extensions is True
    assert options.run_output_command is True
    assert options.yes is True


def test_cli_options_kwargs_merge_env_and_collect_events(tmp_path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("FROM_FILE=file\nSHARED=file\n", encoding="utf-8")
    artifacts = ArtifactDestinations(
        stdout_transcript_path="/tmp/stdout.log",
        stderr_transcript_path="/tmp/stderr.log",
        event_transcript_path="/tmp/events.jsonl",
        result_file_path=None,
        final_message_file_path=None,
        markdown_report_path=None,
    )
    options = replace(
        CLIOptions.empty(),
        harness="codex",
        config_profile="review",
        env_file=env_file,
        env_items=("FROM_CLI=cli", "SHARED=cli"),
        show_events=True,
        collect_usage=True,
        read_roots=("/repo/read",),
        write_roots=("/repo/write",),
        thread_file=tmp_path / "thread.md",
        thread_max_chars=123,
    )

    runtime_kwargs = options.runtime_kwargs()
    execution_kwargs = options.execution_kwargs(artifacts=artifacts)
    prepare_kwargs = options.prepare_kwargs()

    assert runtime_kwargs["env"] == {
        "FROM_FILE": "file",
        "FROM_CLI": "cli",
        "SHARED": "cli",
    }
    assert runtime_kwargs["config_profile"] == "review"
    assert runtime_kwargs["collect_events"] is None
    assert runtime_kwargs["collect_usage"] is True
    assert runtime_kwargs["read_roots"] == ("/repo/read",)
    assert runtime_kwargs["write_roots"] == ("/repo/write",)
    assert runtime_kwargs["thread_file"] == str(tmp_path / "thread.md")
    assert runtime_kwargs["thread_max_chars"] == 123
    assert execution_kwargs["collect_events"] is True
    assert execution_kwargs["collect_usage"] is True
    assert execution_kwargs["stdout_transcript_path"] == "/tmp/stdout.log"
    assert execution_kwargs["stderr_transcript_path"] == "/tmp/stderr.log"
    assert execution_kwargs["event_transcript_path"] == "/tmp/events.jsonl"
    assert execution_kwargs["read_roots"] == ("/repo/read",)
    assert execution_kwargs["write_roots"] == ("/repo/write",)
    assert execution_kwargs["thread_file"] == str(tmp_path / "thread.md")
    assert execution_kwargs["thread_max_chars"] == 123
    assert prepare_kwargs["collect_events"] is True
    assert prepare_kwargs["collect_usage"] is True
    assert prepare_kwargs["read_roots"] == ("/repo/read",)
    assert prepare_kwargs["write_roots"] == ("/repo/write",)
    assert prepare_kwargs["thread_file"] == str(tmp_path / "thread.md")
    assert prepare_kwargs["thread_max_chars"] == 123


def test_output_mode_helpers_preserve_precedence() -> None:
    options = replace(CLIOptions.empty(), json_output=True)

    assert requested_output_mode(options) == "json"
    assert json_requested(options) is True
    assert resolve_output_mode(options, runtime_json_output=True) == "json"

    human_override = replace(options, output_mode="human")

    assert requested_output_mode(human_override) == "human"
    assert resolve_output_mode(human_override, runtime_json_output=True) == "human"
    assert resolve_output_mode(CLIOptions.empty(), runtime_json_output=True) == "json"


def test_present_live_forces_live_output_and_presentation_view() -> None:
    options = CLIOptions.from_callback(
        harness="codex",
        model=None,
        agent_name=None,
        variant=None,
        session_mode="transient",
        disable_extensions=None,
        title=None,
        codex_ephemeral=True,
        copilot_permission_preset=None,
        copilot_add_dirs=None,
        copilot_allow_all_paths=None,
        copilot_allow_tools=None,
        copilot_deny_tools=None,
        copilot_allow_urls=None,
        copilot_deny_urls=None,
        copilot_allow_all_urls=None,
        copilot_continue=None,
        copilot_resume=None,
        opencode_auto_title=None,
        opencode_title_prefix=None,
        opencode_disable_prune=None,
        opencode_disable_autocompact=None,
        opencode_disable_claude_code_skills=None,
        opencode_disable_default_plugins=None,
        opencode_permission_json=None,
        pi_provider=None,
        pi_thinking=None,
        pi_tools=None,
        pi_no_tools=None,
        pi_no_session=None,
        pi_session_dir=None,
        pi_continue=None,
        pi_resume=None,
        pi_offline=None,
        config_file=None,
        cwd=None,
        read_roots=None,
        write_roots=None,
        timeout=None,
        done_file=None,
        prompt_template_file=None,
        artifact_dir=None,
        transcript_dir=None,
        stdout_transcript_path=None,
        stderr_transcript_path=None,
        event_transcript_path=None,
        result_file=None,
        save_final_message_path=None,
        markdown_report_path=None,
        capture_strategy=None,
        max_stdout_bytes=None,
        max_stderr_bytes=None,
        max_combined_output_bytes=None,
        collect_events=None,
        collect_usage=None,
        event_filter=None,
        show_events=False,
        hide_stdout=False,
        env_items=None,
        env_file=None,
        output_mode=None,
        view_mode=None,
        json_output=None,
        live_output=False,
        live_view=None,
        present_live=True,
        live_style="rich",
        live_max_steps=6,
        live_include_stdout=True,
        rich_output=None,
        verbosity="normal",
        run_output_command=False,
        yes=False,
    )

    assert options.live_output is True
    assert effective_live_view(options) == "presentation"
    assert options.codex_ephemeral is True
    assert options.session_mode == "transient"
