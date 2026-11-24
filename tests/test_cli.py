from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError
from pathlib import Path

import pytest
from harnessbridge_pi.harness import PiHarness
from typer.testing import CliRunner

import harnessbridge.config as config_module
from harnessbridge import __version__
from harnessbridge.adapters.base import BaseHarness
from harnessbridge.adapters.code import CodeHarness
from harnessbridge.adapters.codex import CodexHarness
from harnessbridge.adapters.copilot import CopilotHarness
from harnessbridge.adapters.copilot_sessions import CopilotSession
from harnessbridge.adapters.opencode import OpenCodeHarness
from harnessbridge.adapters.opencode_support import OpenCodeSession
from harnessbridge.cli.cli_options import CLIOptions
from harnessbridge.errors import LaunchError, UnsupportedHarnessError
from harnessbridge.models import (
    AssistantFrame,
    HarnessCapabilities,
    PreviewResult,
    RunResult,
    RunStatus,
    RunStreamItem,
    TokenCost,
    TokenUsage,
)
from harnessbridge.rendering.live import live_event_text, live_status_text
from harnessbridge.runtime._internal_cli_root import _should_use_rich_output, app
from harnessbridge.runtime._internal_supervisor import (
    build_dry_run_payload,
    prepare_run,
)
from harnessbridge.runtime.registry import ListedRun
from harnessbridge.slash_prompts import SlashPromptInvocation
from harnessbridge.thread_store import ThreadStore
from harnessbridge.threads import append_thread_turn
from harnessbridge.utils import result_to_dict
from harnessbridge.versioning import get_version

_CLI_MOD = "harnessbridge.runtime._internal_cli"
_CLI_ROOT_MOD = "harnessbridge.runtime._internal_cli_root"
_THREAD_ROOT_MOD = "harnessbridge.runtime.cli_root_threads"
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def normalize_cli_output(text: str) -> str:
    return " ".join(_ANSI_RE.sub("", text).split())


def _make_runner() -> CliRunner:
    try:
        return CliRunner(mix_stderr=False)
    except TypeError:
        return CliRunner()


runner = _make_runner()
_ORIGINAL_SUBPROCESS_POPEN = subprocess.Popen


@pytest.fixture(autouse=True)
def _isolate_cli_config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    global_root = tmp_path / "global-config"
    monkeypatch.setenv(config_module.HARNESSBRIDGE_HOME_ENV, str(global_root))
    monkeypatch.setattr(config_module, "DEFAULT_CONFIG_ROOT", global_root)
    monkeypatch.setattr(
        config_module,
        "DEFAULT_CONFIG_FILE",
        global_root / "config.toml",
    )
    monkeypatch.setattr(config_module, "LOCAL_CONFIG_DIR_NAME", ".absent-harnessbridge")


def _write_cli_profiled_config(
    root: Path,
    *,
    harness: str,
    profile: str,
    profile_body: str,
) -> Path:
    (root / "profiles").mkdir(parents=True, exist_ok=True)
    config_file = root / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                f'default_harness = "{harness}"',
                "",
                "[default_profile]",
                f'{harness} = "{profile}"',
            ]
        ),
        encoding="utf-8",
    )
    (root / "profiles" / f"{profile}.toml").write_text(
        f"{profile_body.strip()}\n",
        encoding="utf-8",
    )
    return config_file


class FakeCLIAdapter(BaseHarness):
    def __init__(
        self,
        name: str,
        *,
        available: bool = True,
        structured_output: bool = True,
        final_message_file: bool = False,
        completion_hint: str | None = None,
    ) -> None:
        self.name = name
        self.executable = name
        self._available = available
        self._structured_output = structured_output
        self._final_message_file = final_message_file
        self._completion_hint = completion_hint
        self._reject_agent_name = name == "codex"

    def is_available(self) -> bool:
        return self._available

    def supports_native_completion(self) -> bool:
        return True

    def supports_structured_output(self) -> bool:
        return self._structured_output

    def default_structured_output(self) -> bool:
        return self._structured_output

    def supports_final_message_file(self) -> bool:
        return self._final_message_file

    def completion_hint(self) -> str | None:
        return self._completion_hint

    def inject_prompt_suffix(self, prompt: str, done_file: str | None) -> str:
        if done_file is None:
            return prompt
        return f"{prompt}\n\n{done_file}"

    def config_env(self, *, primary_config_root: Path | None) -> dict[str, str]:
        if primary_config_root is None:
            return {}
        harness_root = primary_config_root / "harnesses" / self.name
        if self.name == "opencode":
            config_file = harness_root / "config.json"
            if config_file.exists() and config_file.is_file():
                return {"OPENCODE_CONFIG": str(config_file)}
            if harness_root.exists() and harness_root.is_dir():
                return {"OPENCODE_CONFIG_DIR": str(harness_root)}
            return {}
        if self.name == "codex" and harness_root.exists() and harness_root.is_dir():
            return {"CODEX_HOME": str(harness_root)}
        if self.name == "copilot" and harness_root.exists() and harness_root.is_dir():
            return {"COPILOT_HOME": str(harness_root)}
        if self.name == "pi" and harness_root.exists() and harness_root.is_dir():
            return {"PI_CODING_AGENT_DIR": str(harness_root)}
        return {}

    def build_command(
        self,
        prompt: str,
        *,
        model: str | None = None,
        agent_name: str | None = None,
        variant: str | None = None,
        live_output: bool = False,
        structured_output: bool = False,
        final_message_path: str | None = None,
        session_title: str | None = None,
        extensions: object | None = None,
        cwd: str | None = None,
    ) -> list[str]:
        del (
            model,
            variant,
            live_output,
            structured_output,
            final_message_path,
            session_title,
            extensions,
            cwd,
        )
        if self._reject_agent_name and agent_name:
            raise LaunchError(f"Harness {self.name!r} does not support --agent.")
        return [self.executable, prompt]


def _sample_result() -> RunResult:
    timestamp = datetime(2026, 4, 16, tzinfo=timezone.utc)
    return RunResult(
        harness="codex",
        status=RunStatus.SUCCEEDED,
        prompt="fix tests",
        cwd="/tmp/project",
        command=["codex", "exec", "fix tests"],
        returncode=0,
        pid=123,
        started_at=timestamp,
        finished_at=timestamp,
        duration_seconds=0.0,
        completion_method="process_exit",
        stdout="done",
        stderr="",
        done_file=None,
        event_count=0,
        stdout_bytes=4,
        stderr_bytes=0,
        capture_strategy="full",
    )


def _sample_preview(*, final_prompt: str = "wrapped prompt") -> PreviewResult:
    return PreviewResult(
        harness_name="opencode",
        resolved_model="github-copilot/gpt-5-mini",
        resolved_agent_name="build",
        resolved_variant="high",
        resolved_session_mode="harnessbridge",
        run_cwd="/repo",
        resolved_done_file=None,
        resolved_prompt_template_file="/repo/prompt_template.md",
        session_title="rtd:abcd1234: wrapped prompt",
        structured_output=False,
        final_message_path=None,
        command=[
            "opencode",
            "run",
            "--model",
            "github-copilot/gpt-5-mini",
            "--variant",
            "high",
            final_prompt,
        ],
        command_display=(
            "opencode run --model github-copilot/gpt-5-mini --variant high "
            f"'{final_prompt}'"
        ),
        discovered_config_files=["/repo/.harnessbridge/config.toml"],
        primary_config_root="/repo/.harnessbridge",
        value_sources={
            "harness": {"origin": "cli", "path": None, "section": None},
            "model": {"origin": "cli", "path": None, "section": None},
            "variant": {
                "origin": "config",
                "path": "/repo/.harnessbridge/config.toml",
                "section": "harness.opencode",
            },
        },
        harness_config_env={
            "OPENCODE_CONFIG_DIR": "/repo/.harnessbridge/harnesses/opencode"
        },
        provider_env={"OPENCODE_DISABLE_AUTOCOMPACT": "true"},
        env_keys_applied=["OPENCODE_CONFIG_DIR", "OPENCODE_DISABLE_AUTOCOMPACT"],
        provider_settings={
            "auto_title": True,
            "title_prefix": "rtd",
            "disable_autocompact": True,
            "permission_json": "<set>",
        },
        provider_metadata={
            "provider": "opencode",
            "auto_title": True,
            "title_prefix": "rtd",
            "disable_autocompact": True,
            "permission_json_set": True,
        },
        harness_capabilities=HarnessCapabilities(
            supports_native_completion=True,
            supports_structured_output=True,
            default_structured_output=False,
            supports_final_message_file=False,
            completion_mode="hybrid",
            supports_live_events=True,
        ),
        original_prompt="wrapped prompt",
        final_prompt=final_prompt,
        prompt_hash="abcd1234",
        prompt_preview=final_prompt,
        original_chars=len("wrapped prompt"),
        final_chars=len(final_prompt),
        templated=False,
        done_file_suffix_injected=False,
        prompt_tokens_estimated=42,
        prompt_after_template="wrapped prompt",
        prompt_after_slash_prompt_expansion=final_prompt,
        slash_prompt_invocations=(
            SlashPromptInvocation(
                name="review",
                raw_line="/review harnessbridge/cli.py",
                args=("harnessbridge/cli.py",),
                source_path=Path("/repo/.harnessbridge/prompts/review.md"),
            ),
        ),
    )


def _sample_listed_run(
    *,
    state: str = "stale",
    age_seconds: float = 5.0,
) -> ListedRun:
    return ListedRun(
        run_id="run-123",
        pid=123,
        pgid=123,
        parent_pid=99,
        harness="codex",
        command=["codex", "exec", "fix tests"],
        cwd="/tmp/project",
        started_at="2026-04-16T00:00:00+00:00",
        prompt_hash="abc123",
        provider=None,
        session_id=None,
        session_title=None,
        hostname="host",
        registry_path="/tmp/harnessbridge/runs/run-123.json",
        state=state,
        age_seconds=age_seconds,
    )


def _sample_cli_options(**overrides: object) -> CLIOptions:
    values: dict[str, object] = {
        "harness": None,
        "model": None,
        "agent_name": None,
        "variant": None,
        "session_mode": None,
        "disable_extensions": None,
        "title": None,
        "codex_sandbox": None,
        "codex_profile": None,
        "codex_add_dirs": None,
        "codex_config_overrides": None,
        "codex_dangerously_bypass_approvals_and_sandbox": None,
        "copilot_permission_preset": None,
        "copilot_add_dirs": None,
        "copilot_allow_all_paths": None,
        "copilot_allow_tools": None,
        "copilot_deny_tools": None,
        "copilot_allow_urls": None,
        "copilot_deny_urls": None,
        "copilot_allow_all_urls": None,
        "copilot_continue": None,
        "copilot_resume": None,
        "opencode_auto_title": None,
        "opencode_title_prefix": None,
        "opencode_disable_prune": None,
        "opencode_disable_autocompact": None,
        "opencode_disable_claude_code_skills": None,
        "opencode_disable_default_plugins": None,
        "opencode_permission_json": None,
        "pi_provider": None,
        "pi_thinking": None,
        "pi_tools": None,
        "pi_no_tools": None,
        "pi_session_dir": None,
        "pi_continue": None,
        "pi_resume": None,
        "pi_offline": None,
        "config_profile": None,
        "config_file": None,
        "cwd": None,
        "read_roots": None,
        "write_roots": None,
        "timeout": None,
        "done_file": None,
        "prompt_template_file": None,
        "thread_file": None,
        "thread_max_chars": None,
        "artifact_dir": None,
        "transcript_dir": None,
        "stdout_transcript_path": None,
        "stderr_transcript_path": None,
        "event_transcript_path": None,
        "result_file": None,
        "save_final_message_path": None,
        "markdown_report_path": None,
        "capture_strategy": None,
        "max_stdout_bytes": None,
        "max_stderr_bytes": None,
        "max_combined_output_bytes": None,
        "collect_events": None,
        "event_filter": (),
        "show_events": False,
        "hide_stdout": False,
        "env_items": (),
        "env_file": None,
        "output_mode": None,
        "view_mode": None,
        "json_output": None,
        "live_output": False,
        "live_view": None,
        "present_live": False,
        "live_style": "plain",
        "live_max_steps": 12,
        "live_include_stdout": False,
        "rich_output": None,
        "verbosity": "normal",
        "run_output_command": False,
        "yes": False,
        "custom_profile": None,
    }
    values.update(overrides)
    return CLIOptions(**values)


def _sample_opencode_session(
    session_id: str = "ses_123",
    title: str = "rtd:12345678: fix tests",
) -> OpenCodeSession:
    return OpenCodeSession(
        session_id=session_id,
        title=title,
        raw_line=title,
    )


def _sample_copilot_session(
    session_id: str = "copilot-123",
    title: str = "rtd:12345678: fix tests",
) -> CopilotSession:
    return CopilotSession(
        session_id=session_id,
        title=title,
        raw_line=title,
        path=f"/tmp/{session_id}",
    )


def test_prompt_command_works(monkeypatch) -> None:
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: _sample_result())

    result = runner.invoke(app, ["prompt", "fix tests"])

    assert result.exit_code == 0
    assert "SUCCESS  codex" in result.stdout
    assert "Duration: 0.0s" in result.stdout
    assert "Completion: process_exit" in result.stdout
    assert "Stop: completed normally" in result.stdout
    assert "CWD: /tmp/project" in result.stdout
    assert "Capture: full" not in result.stdout
    assert "Event summary:" not in result.stdout
    assert "Stdout: 4 bytes" not in result.stdout
    assert "Stderr: 0 bytes" not in result.stdout


def test_human_output_renders_compact_usage_line(monkeypatch) -> None:
    sample = _sample_result()
    sample.usage = TokenUsage(input_tokens=177, output_tokens=47, total_tokens=224)
    sample.usage_source = "message_end"
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(app, ["prompt", "fix tests"])

    assert result.exit_code == 0
    assert "Usage:" not in result.stdout
    assert "token usage: total=224 input=177 output=47" in result.stdout
    assert "Source: message_end" not in result.stdout


def test_human_output_verbose_usage_line_includes_diagnostics(monkeypatch) -> None:
    sample = _sample_result()
    sample.usage = TokenUsage(
        input_tokens=177,
        output_tokens=47,
        reasoning_tokens=11,
        cache_read_tokens=4736,
        total_tokens=224,
        cost=TokenCost(total=0.000152),
    )
    sample.usage_source = "message_end"
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(app, ["--verbosity", "verbose", "prompt", "fix tests"])

    assert result.exit_code == 0
    assert (
        "token usage: total=224 input=177 (+4,736 cached) "
        "output=47 (reasoning 11) cost=0.000152 source=message_end"
    ) in result.stdout


def test_file_command_combines_files_in_order(monkeypatch, tmp_path) -> None:
    first = tmp_path / "first.txt"
    second = tmp_path / "second.txt"
    first.write_text("fix tests", encoding="utf-8")
    second.write_text("run lint", encoding="utf-8")
    captured: dict[str, object] = {}

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(app, ["file", str(first), str(second)])

    assert result.exit_code == 0
    assert captured["prompt"] == "fix tests\n\nrun lint"


def test_file_command_reads_stdin(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(app, ["file", "-"], input="fix tests from stdin")

    assert result.exit_code == 0
    assert captured["prompt"] == "fix tests from stdin"


def test_global_options_are_forwarded(monkeypatch, tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    profiles_dir = tmp_path / "profiles"
    prompt_template_file = tmp_path / "prompt_template.md"
    env_file = tmp_path / ".env"
    stdout_transcript = tmp_path / "stdout.log"
    stderr_transcript = tmp_path / "stderr.log"
    event_transcript = tmp_path / "events.jsonl"
    config_file.write_text("", encoding="utf-8")
    profiles_dir.mkdir()
    (profiles_dir / "review.toml").write_text(
        """
[harness.codex]
model = "gpt-5"
""".strip(),
        encoding="utf-8",
    )
    prompt_template_file.write_text("{{prompt}}", encoding="utf-8")
    env_file.write_text("FROM_FILE=file\nSHARED=file\n", encoding="utf-8")
    captured: dict[str, object] = {}

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(
        app,
        [
            "--harness",
            "codex",
            "--model",
            "gpt-4",
            "--agent",
            "build",
            "--variant",
            "high",
            "--profile",
            "review",
            "--config-file",
            str(config_file),
            "--prompt-template-file",
            str(prompt_template_file),
            "--stdout-transcript",
            str(stdout_transcript),
            "--stderr-transcript",
            str(stderr_transcript),
            "--event-transcript",
            str(event_transcript),
            "--capture-strategy",
            "tail",
            "--max-stdout-bytes",
            "100",
            "--max-stderr-bytes",
            "200",
            "--max-combined-output-bytes",
            "300",
            "--collect-events",
            "--env-file",
            str(env_file),
            "--env",
            "FROM_CLI=cli",
            "--env",
            "SHARED=cli",
            "prompt",
            "fix tests",
        ],
    )

    assert result.exit_code == 0
    assert captured["harness"] == "codex"
    assert captured["model"] == "gpt-4"
    assert captured["agent_name"] == "build"
    assert captured["variant"] == "high"
    assert captured["config_profile"] == "review"
    assert captured["config_file"] == str(config_file)
    assert captured["prompt_template_file"] == str(prompt_template_file)
    assert captured["stdout_transcript_path"] == str(stdout_transcript)
    assert captured["stderr_transcript_path"] == str(stderr_transcript)
    assert captured["event_transcript_path"] == str(event_transcript)
    assert captured["capture_strategy"] == "tail"
    assert captured["max_stdout_bytes"] == 100
    assert captured["max_stderr_bytes"] == 200
    assert captured["max_combined_output_bytes"] == 300
    assert captured["collect_events"] is True
    assert captured["env"] == {
        "FROM_FILE": "file",
        "FROM_CLI": "cli",
        "SHARED": "cli",
    }


def test_live_option_is_forwarded(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(app, ["--harness", "codex", "--live", "prompt", "fix tests"])

    assert result.exit_code == 0
    assert captured["live_output"] is True
    assert callable(captured["on_stdout_line"])
    assert callable(captured["on_stderr_line"])


def test_present_live_alias_enables_presentation_callbacks(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(
        app,
        ["--harness", "codex", "--present-live", "prompt", "fix tests"],
    )

    assert result.exit_code == 0
    assert captured["live_output"] is True
    assert callable(captured["on_event"])


def test_live_view_presentation_falls_back_to_spinner_without_structured_support(
    monkeypatch,
) -> None:
    captured: dict[str, object] = {}

    class FakeCapabilities:
        supports_structured_output = False
        default_structured_output = False

    class FakeHarness:
        def capabilities(self):
            return FakeCapabilities()

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(
        f"{_CLI_MOD}.get_harness",
        lambda name: FakeHarness(),
    )
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(
        app,
        ["--harness", "codex", "--present-live", "prompt", "fix tests"],
    )

    assert result.exit_code == 0
    assert captured["on_event"] is None


def test_output_json_keeps_stdout_machine_readable_with_present_live(
    monkeypatch,
) -> None:
    def fake_run_once(**kwargs):
        on_event = kwargs.get("on_event")
        on_stderr = kwargs.get("on_stderr_line")
        if callable(on_event):
            on_event({"type": "turn.started", "message": "running"}, "")
            on_event({"type": "turn.completed", "message": "done"}, "")
        if callable(on_stderr):
            on_stderr("warn\n")
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(
        app,
        [
            "--harness",
            "codex",
            "--output",
            "json",
            "--present-live",
            "prompt",
            "fix tests",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["harness"] == "codex"
    assert "[live]" in result.stderr


def test_transcript_dir_sets_default_transcript_paths(monkeypatch, tmp_path) -> None:
    captured: dict[str, object] = {}

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    transcript_dir = tmp_path / "artifacts"
    result = runner.invoke(
        app,
        ["--transcript-dir", str(transcript_dir), "prompt", "fix tests"],
    )

    assert result.exit_code == 0
    assert captured["stdout_transcript_path"] == str(transcript_dir / "stdout.log")
    assert captured["stderr_transcript_path"] == str(transcript_dir / "stderr.log")
    assert captured["event_transcript_path"] == str(transcript_dir / "events.jsonl")


def test_thread_new_creates_and_activates_stored_thread() -> None:
    result = runner.invoke(app, ["thread", "new", "test", "--harness", "opencode"])

    store = ThreadStore()
    active = store.get_active_required()

    assert result.exit_code == 0
    assert active.name == "test"
    assert active.settings["harness"] == "opencode"
    assert f"thread-id: {active.id}" in result.stdout
    assert "thread-file:" in result.stdout


def test_thread_set_updates_active_thread_settings() -> None:
    store = ThreadStore()
    store.create(name="test", initial_options=_sample_cli_options(harness="opencode"))

    result = runner.invoke(
        app,
        ["thread", "set", "model", "opencode-go/deepseek-v4-flash"],
    )

    assert result.exit_code == 0
    assert (
        store.get_active_required().settings["model"] == "opencode-go/deepseek-v4-flash"
    )


def test_thread_prompt_uses_active_thread_file_and_stored_model(monkeypatch) -> None:
    store = ThreadStore()
    stored = store.create(
        name="test",
        initial_options=_sample_cli_options(
            harness="opencode",
            model="opencode-go/deepseek-v4-flash",
        ),
    )
    captured: dict[str, object] = {}

    def fake_prompt_run(
        options: CLIOptions,
        *,
        prompt_text: str,
        prompt_args: tuple[str, ...] = (),
        harness: str | None = None,
    ) -> RunResult:
        captured["thread_file"] = options.thread_file
        captured["model"] = options.model
        captured["prompt_text"] = prompt_text
        result = _sample_result()
        result.harness = harness or "opencode"
        result.prompt = prompt_text
        result.final_message = "thread hello"
        result.resolved_model = options.model
        result.command = ["opencode", "run", prompt_text]
        append_thread_turn(
            str(options.thread_file),
            result=result,
            user_prompt=prompt_text,
            assistant_text=result.final_message,
        )
        return result

    monkeypatch.setattr(
        f"{_THREAD_ROOT_MOD}.prompt_run_from_cli_options",
        fake_prompt_run,
    )

    result = runner.invoke(app, ["thread", "prompt", "Hello"])

    reloaded = store.get_active_required()
    assert result.exit_code == 0
    assert result.stdout == "thread hello\n"
    assert captured["thread_file"] == stored.thread_file
    assert captured["model"] == "opencode-go/deepseek-v4-flash"
    assert reloaded.last_result is not None
    assert reloaded.last_result["turns"] == 1


def test_thread_setting_mutations_reuse_shell_semantics() -> None:
    store = ThreadStore()
    store.create(
        name="test",
        initial_options=_sample_cli_options(
            harness="opencode",
            model="opencode-go/deepseek-v4-flash",
            write_roots=("src",),
        ),
    )

    add_result = runner.invoke(app, ["thread", "add", "write-root", "tests"])
    remove_result = runner.invoke(app, ["thread", "remove", "write-root", "src"])
    unset_result = runner.invoke(app, ["thread", "unset", "model"])

    active = store.get_active_required()
    assert add_result.exit_code == 0
    assert remove_result.exit_code == 0
    assert unset_result.exit_code == 0
    assert active.settings["write_roots"] == ["tests"]
    assert "model" not in active.settings


def test_thread_prompt_twice_reuses_existing_markdown_context(monkeypatch) -> None:
    store = ThreadStore()
    stored = store.create(
        name="test",
        initial_options=_sample_cli_options(
            harness="opencode",
            model="opencode-go/deepseek-v4-flash",
        ),
    )
    observed_previous: list[str] = []

    def fake_prompt_run(
        options: CLIOptions,
        *,
        prompt_text: str,
        prompt_args: tuple[str, ...] = (),
        harness: str | None = None,
    ) -> RunResult:
        existing = options.thread_file.read_text(encoding="utf-8")
        observed_previous.append(existing)
        result = _sample_result()
        result.harness = harness or "opencode"
        result.prompt = prompt_text
        result.command = ["opencode", "run", prompt_text]
        result.resolved_model = options.model
        if "Hello this is a test." in existing:
            result.final_message = "You asked: Hello this is a test."
        else:
            result.final_message = "Stored first turn."
        append_thread_turn(
            str(options.thread_file),
            result=result,
            user_prompt=prompt_text,
            assistant_text=result.final_message,
        )
        return result

    monkeypatch.setattr(
        f"{_THREAD_ROOT_MOD}.prompt_run_from_cli_options",
        fake_prompt_run,
    )

    first = runner.invoke(app, ["thread", "prompt", "Hello this is a test."])
    second = runner.invoke(app, ["thread", "prompt", "what did I ask before?"])

    assert first.exit_code == 0
    assert second.exit_code == 0
    assert second.stdout == "You asked: Hello this is a test.\n"
    assert observed_previous[0] == ""
    assert "Hello this is a test." in observed_previous[1]
    assert stored.thread_file.read_text(encoding="utf-8").count("## Turn ") == 2


def test_thread_preview_and_dry_run_use_active_thread(monkeypatch) -> None:
    store = ThreadStore()
    stored = store.create(
        name="test",
        initial_options=_sample_cli_options(
            harness="opencode",
            model="opencode-go/deepseek-v4-flash",
        ),
    )
    preview_captured: dict[str, object] = {}
    dry_run_captured: dict[str, object] = {}

    def fake_preview(
        options: CLIOptions,
        *,
        prompt_text: str,
        prompt_args: tuple[str, ...] = (),
        harness: str | None = None,
    ) -> PreviewResult:
        preview_captured["thread_file"] = options.thread_file
        preview_captured["model"] = options.model
        preview_captured["prompt_text"] = prompt_text
        return _sample_preview(final_prompt=prompt_text)

    def fake_emit_preview(preview: PreviewResult, *, options: CLIOptions) -> None:
        preview_captured["emitted_output_mode"] = options.output_mode
        preview_captured["preview"] = preview

    def fake_dry_run(
        options: CLIOptions,
        *,
        prompt_text: str,
        prompt_args: tuple[str, ...] = (),
        harness: str | None = None,
    ) -> dict[str, object]:
        dry_run_captured["thread_file"] = options.thread_file
        dry_run_captured["model"] = options.model
        dry_run_captured["prompt_text"] = prompt_text
        return {"kind": "dry_run", "thread_file": str(options.thread_file)}

    def fake_emit_dry_run(payload: dict[str, object], *, options: CLIOptions) -> None:
        dry_run_captured["payload"] = payload
        dry_run_captured["output_mode"] = options.output_mode

    monkeypatch.setattr(f"{_THREAD_ROOT_MOD}.preview_from_cli_options", fake_preview)
    monkeypatch.setattr(f"{_THREAD_ROOT_MOD}.emit_preview", fake_emit_preview)
    monkeypatch.setattr(
        f"{_THREAD_ROOT_MOD}.dry_run_payload_from_cli_options",
        fake_dry_run,
    )
    monkeypatch.setattr(f"{_THREAD_ROOT_MOD}.emit_dry_run", fake_emit_dry_run)

    preview_result = runner.invoke(app, ["thread", "preview", "hello"])
    dry_run_result = runner.invoke(app, ["thread", "dry-run", "hello"])

    assert preview_result.exit_code == 0
    assert dry_run_result.exit_code == 0
    assert preview_captured["thread_file"] == stored.thread_file
    assert preview_captured["model"] == "opencode-go/deepseek-v4-flash"
    assert dry_run_captured["thread_file"] == stored.thread_file
    assert dry_run_captured["payload"] == {
        "kind": "dry_run",
        "thread_file": str(stored.thread_file),
    }


def test_thread_clear_and_prompt_without_active_thread_report_recovery(
    monkeypatch,
) -> None:
    store = ThreadStore()
    store.create(name="test", initial_options=_sample_cli_options(harness="opencode"))

    clear_result = runner.invoke(app, ["thread", "clear"])
    prompt_result = runner.invoke(app, ["thread", "prompt", "hi"])

    assert clear_result.exit_code == 0
    assert store.get_active() is None
    assert prompt_result.exit_code == 1
    assert "No active thread. Run `hbridge thread new [NAME]`" in prompt_result.stderr


def test_thread_show_full_delete_requires_yes_and_import(monkeypatch, tmp_path) -> None:
    source = tmp_path / "existing.md"
    source.write_text("# harnessbridge thread\n\nImported content", encoding="utf-8")

    import_result = runner.invoke(
        app,
        ["thread", "import", str(source), "--name", "imported"],
    )
    store = ThreadStore()
    imported = store.get_active_required()

    show_result = runner.invoke(app, ["thread", "show", imported.id, "--full"])
    delete_result = runner.invoke(app, ["thread", "delete", imported.id])

    assert import_result.exit_code == 0
    assert imported.name == "imported"
    assert show_result.exit_code == 0
    assert "Imported content" in show_result.stdout
    assert delete_result.exit_code == 1
    assert "--yes" in delete_result.stderr


def test_active_thread_does_not_affect_provider_run(monkeypatch) -> None:
    captured: dict[str, object] = {}
    ThreadStore().create(
        name="test",
        initial_options=_sample_cli_options(
            harness="opencode",
            model="opencode-go/deepseek-v4-flash",
        ),
    )

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(app, ["pi", "run", "hi"])

    assert result.exit_code == 0
    assert captured["harness"] == "pi"
    assert captured["thread_file"] is None


def test_ps_command_renders_tracked_runs(monkeypatch) -> None:
    monkeypatch.setattr(
        f"{_CLI_MOD}.list_registered_runs",
        lambda: [_sample_listed_run()],
    )

    result = runner.invoke(app, ["ps"])

    assert result.exit_code == 0
    assert (
        "stale run-123 harness=codex pid=123 pgid=123 age=5.0s cwd=/tmp/project"
        in result.stdout
    )


def test_ps_command_prints_json(monkeypatch) -> None:
    monkeypatch.setattr(
        f"{_CLI_MOD}.list_registered_runs",
        lambda: [_sample_listed_run(state="running", age_seconds=1.5)],
    )

    result = runner.invoke(app, ["--output", "json", "ps"])

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload[0]["run_id"] == "run-123"
    assert payload[0]["state"] == "running"


def test_kill_command_targets_registered_run(monkeypatch) -> None:
    monkeypatch.setattr(
        f"{_CLI_MOD}.stop_registered_run",
        lambda run_id: {
            "run_id": run_id,
            "state": "dead",
            "stop_method": "sigterm",
            "pid": 123,
            "pgid": 123,
        },
    )

    result = runner.invoke(app, ["kill", "run-123"])

    assert result.exit_code == 0
    assert "stopped run-123 state=dead via sigterm pid=123 pgid=123" in result.stdout


def test_cleanup_stale_command_renders_cleaned_runs(monkeypatch) -> None:
    monkeypatch.setattr(
        f"{_CLI_MOD}.cleanup_stale_runs",
        lambda: [
            {
                "run_id": "run-123",
                "state": "dead",
                "stop_method": "sigkill",
                "pid": 123,
                "pgid": 123,
            }
        ],
    )

    result = runner.invoke(app, ["cleanup", "--stale"])

    assert result.exit_code == 0
    assert "cleaned run-123 state=dead via sigkill pid=123 pgid=123" in result.stdout


def test_opencode_sessions_list_renders_human_output(monkeypatch) -> None:
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}._list_opencode_sessions",
        lambda max_count=None: [
            _sample_opencode_session("ses_1", "rtd:11111111: fix tests"),
            _sample_opencode_session("ses_2", "manual title"),
        ],
    )

    result = runner.invoke(app, ["opencode", "sessions", "list"])

    assert result.exit_code == 0
    assert "ses_1 rtd:11111111: fix tests" in result.stdout
    assert "ses_2 manual title" in result.stdout


def test_opencode_sessions_list_prints_json(monkeypatch) -> None:
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}._list_opencode_sessions",
        lambda max_count=None: [_sample_opencode_session()],
    )

    result = runner.invoke(app, ["--output", "json", "opencode", "sessions", "list"])

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload[0]["session_id"] == "ses_123"


def test_opencode_sessions_delete_requires_yes(monkeypatch) -> None:
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}._delete_opencode_session",
        lambda session_id: None,
    )

    result = runner.invoke(app, ["opencode", "sessions", "delete", "ses_123"])

    assert result.exit_code == 1
    assert "--yes" in result.stderr


def test_opencode_sessions_delete_calls_cli_with_yes(monkeypatch) -> None:
    captured: dict[str, str] = {}

    def fake_delete(session_id: str) -> None:
        captured["session_id"] = session_id

    monkeypatch.setattr(f"{_CLI_ROOT_MOD}._delete_opencode_session", fake_delete)

    result = runner.invoke(
        app,
        ["opencode", "sessions", "delete", "ses_123", "--yes"],
    )

    assert result.exit_code == 0
    assert captured["session_id"] == "ses_123"


def test_opencode_sessions_clear_harnessbridge_uses_resolved_prefix(
    monkeypatch,
) -> None:
    deleted: list[str] = []
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}._resolved_opencode_title_prefix",
        lambda options: "rtd",
    )
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}._list_opencode_sessions",
        lambda max_count=None: [
            _sample_opencode_session("ses_1", "rtd:11111111: fix tests"),
            _sample_opencode_session("ses_2", "manual title"),
        ],
    )
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}._delete_opencode_session",
        lambda session_id: deleted.append(session_id),
    )

    result = runner.invoke(
        app,
        ["opencode", "sessions", "clear-harnessbridge", "--yes"],
    )

    assert result.exit_code == 0
    assert deleted == ["ses_1"]
    assert "deleted 1 opencode session" in result.stdout


def test_opencode_sessions_clear_harnessbridge_strict_filters_titles(
    monkeypatch,
) -> None:
    deleted: list[str] = []
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}._resolved_opencode_title_prefix",
        lambda options: "rtd",
    )
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}._list_opencode_sessions",
        lambda max_count=None: [
            _sample_opencode_session("ses_1", "rtd:11111111: fix tests"),
            _sample_opencode_session("ses_2", "rtd: fix tests"),
        ],
    )
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}._delete_opencode_session",
        lambda session_id: deleted.append(session_id),
    )

    result = runner.invoke(
        app,
        ["opencode", "sessions", "clear-harnessbridge", "--strict", "--yes"],
    )

    assert result.exit_code == 0
    assert deleted == ["ses_1"]


def test_copilot_sessions_list_command(monkeypatch) -> None:
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}._resolved_copilot_home",
        lambda options: Path("/tmp/copilot-home"),
    )
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}._list_copilot_sessions",
        lambda *, copilot_home, max_count=None: [
            _sample_copilot_session("copilot-1", "rtd:11111111: fix tests")
        ],
    )

    result = runner.invoke(app, ["copilot", "sessions", "list"])

    assert result.exit_code == 0
    assert "copilot-1 rtd:11111111: fix tests" in result.stdout


def test_copilot_sessions_delete_calls_backend_with_yes(monkeypatch) -> None:
    captured: dict[str, str] = {}
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}._resolved_copilot_home",
        lambda options: Path("/tmp/copilot-home"),
    )

    def fake_delete(*, copilot_home: Path, session_id: str) -> None:
        captured["copilot_home"] = str(copilot_home)
        captured["session_id"] = session_id

    monkeypatch.setattr(f"{_CLI_ROOT_MOD}._delete_copilot_session", fake_delete)

    result = runner.invoke(
        app,
        ["copilot", "sessions", "delete", "copilot-1", "--yes"],
    )

    assert result.exit_code == 0
    assert captured == {
        "copilot_home": "/tmp/copilot-home",
        "session_id": "copilot-1",
    }


def test_copilot_sessions_clear_harnessbridge_uses_resolved_prefix(monkeypatch) -> None:
    deleted: list[str] = []
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}._resolved_copilot_title_prefix",
        lambda options: "rtd",
    )
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}._resolved_copilot_home",
        lambda options: Path("/tmp/copilot-home"),
    )
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}._list_copilot_sessions",
        lambda *, copilot_home, max_count=None: [
            _sample_copilot_session("copilot-1", "rtd:11111111: fix tests"),
            _sample_copilot_session("copilot-2", "manual title"),
        ],
    )
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}._delete_copilot_session",
        lambda *, copilot_home, session_id: deleted.append(session_id),
    )

    result = runner.invoke(
        app,
        ["copilot", "sessions", "clear-harnessbridge", "--yes"],
    )

    assert result.exit_code == 0
    assert deleted == ["copilot-1"]
    assert "deleted 1 copilot session" in result.stdout


def test_copilot_sessions_list_json_output(monkeypatch) -> None:
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}._resolved_copilot_home",
        lambda options: Path("/tmp/copilot-home"),
    )
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}._list_copilot_sessions",
        lambda *, copilot_home, max_count=None: [
            _sample_copilot_session("copilot-1", "rtd:11111111: fix tests")
        ],
    )

    result = runner.invoke(
        app,
        ["--output", "json", "copilot", "sessions", "list"],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload[0]["session_id"] == "copilot-1"


def test_auto_rich_output_uses_tty_and_dependency(monkeypatch) -> None:
    options = _sample_cli_options()
    monkeypatch.setattr(f"{_CLI_ROOT_MOD}.rich_available", lambda: True)
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}.sys.stdout",
        type("Stdout", (), {"isatty": lambda self: True})(),
    )

    assert _should_use_rich_output(options, "human") is True


def test_compact_verbosity_keeps_human_output_minimal(monkeypatch) -> None:
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: _sample_result())

    result = runner.invoke(app, ["--verbosity", "compact", "prompt", "fix tests"])

    assert result.exit_code == 0
    assert "SUCCESS  codex" in result.stdout
    assert "CWD: /tmp/project" not in result.stdout
    assert "Stdout: 4 bytes" not in result.stdout


def test_verbose_verbosity_adds_diagnostics(monkeypatch) -> None:
    sample = _sample_result()
    sample.prompt_hash = "abc123"
    sample.provider_metadata = {"provider": "pi", "no_session": True}
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(app, ["--verbosity", "verbose", "prompt", "fix tests"])

    assert result.exit_code == 0
    assert "Event summary:" in result.stdout
    assert "Capture: full" in result.stdout
    assert "Stdout: 4 bytes" in result.stdout
    assert "Provider / no_session: true" in result.stdout
    assert "PID: 123" in result.stdout
    assert "Prompt hash: abc123" in result.stdout


def test_audit_view_enables_verbose_output_and_events(monkeypatch) -> None:
    sample = _sample_result()
    sample.prompt_hash = "abc123"
    sample.event_count = 1
    sample.events = [
        type(
            "Event",
            (),
            {
                "timestamp": datetime(2026, 4, 16, tzinfo=timezone.utc),
                "source": "event",
                "raw_line": '{"type":"turn.completed"}\n',
                "event": {"type": "turn.completed", "message": "done"},
            },
        )()
    ]
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(app, ["--view", "audit", "prompt", "fix tests"])

    assert result.exit_code == 0
    assert "PID: 123" in result.stdout
    assert "Prompt hash: abc123" in result.stdout
    assert "Events:" in result.stdout
    assert '"type": "turn.completed"' in result.stdout


def test_compact_view_matches_compact_human_output(monkeypatch) -> None:
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: _sample_result())

    result = runner.invoke(app, ["--view", "compact", "prompt", "fix tests"])

    assert result.exit_code == 0
    assert "SUCCESS  codex" in result.stdout
    assert "CWD: /tmp/project" not in result.stdout
    assert "Stdout: 4 bytes" not in result.stdout


def test_config_show_lists_discovered_layers_and_harness_env(
    monkeypatch,
    tmp_path,
) -> None:
    config_root = tmp_path / "config-root"
    harness_root = config_root / "harnesses" / "codex"
    harness_root.mkdir(parents=True)
    config_file = _write_cli_profiled_config(
        config_root,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        model = "gpt-5"
        """,
    )
    monkeypatch.setattr(
        "harnessbridge.cli.cli_config.get_harness", lambda name: FakeCLIAdapter(name)
    )

    result = runner.invoke(app, ["--config-file", str(config_file), "config", "show"])

    assert result.exit_code == 0
    assert "config files:" in result.stdout
    assert str(config_file.resolve()) in result.stdout
    assert str((config_root / "profiles" / "review.toml").resolve()) in result.stdout
    assert f"primary_config_root: {config_root.resolve()}" in result.stdout
    assert "selected_profile: review" in result.stdout
    assert "CODEX_HOME" in result.stdout


def test_config_show_json_includes_layers_and_primary_root(
    monkeypatch,
    tmp_path,
) -> None:
    config_root = tmp_path / "config-root"
    harness_root = config_root / "harnesses" / "codex"
    harness_root.mkdir(parents=True)
    config_file = _write_cli_profiled_config(
        config_root,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        model = "gpt-5"
        """,
    )
    monkeypatch.setattr(
        "harnessbridge.cli.cli_config.get_harness", lambda name: FakeCLIAdapter(name)
    )

    result = runner.invoke(
        app,
        ["--config-file", str(config_file), "--output", "json", "config", "show"],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["selected_profile"] == "review"
    assert payload["config_profile"] == "review"
    assert payload["discovered_config_files"] == [
        str(config_file.resolve()),
        str((config_root / "profiles" / "review.toml").resolve()),
    ]
    assert payload["primary_config_root"] == str(config_root.resolve())
    assert payload["harness_config_env"] == {"CODEX_HOME": str(harness_root)}


def test_config_profiles_lists_discovered_profiles(tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        model = "gpt-5"

        [harness.pi]
        model = "openai/gpt-5"
        provider = "openai"
        """,
    )
    (tmp_path / "profiles" / "readonly.toml").write_text(
        """
[harness.copilot]
model = "gpt-5"
""".strip(),
        encoding="utf-8",
    )

    result = runner.invoke(
        app,
        ["--config-file", str(config_file), "--output", "json", "config", "profiles"],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["kind"] == "config_profiles"
    assert [item["name"] for item in payload["profiles"]] == ["readonly", "review"]
    assert payload["profiles"][1]["harnesses"] == ["codex", "pi"]


def test_config_profiles_can_filter_by_harness(tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        model = "gpt-5"
        """,
    )
    (tmp_path / "profiles" / "readonly.toml").write_text(
        """
[harness.pi]
model = "openai/gpt-5"
provider = "openai"
""".strip(),
        encoding="utf-8",
    )

    result = runner.invoke(
        app,
        [
            "--config-file",
            str(config_file),
            "--output",
            "json",
            "config",
            "profiles",
            "--harness",
            "codex",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert [item["name"] for item in payload["profiles"]] == ["review"]


def test_config_init_scaffolds_project_root(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(app, ["config", "init", "--project"])

    assert result.exit_code == 0
    config_root = tmp_path / ".harnessbridge"
    assert (config_root / "config.toml").exists()
    assert (config_root / "harnesses" / "codex").is_dir()
    assert (config_root / "harnesses" / "copilot").is_dir()
    assert (config_root / "harnesses" / "opencode").is_dir()
    assert (config_root / "harnesses" / "pi").is_dir()
    assert (config_root / "profiles").is_dir()
    assert (config_root / "profiles" / "readonly.toml").exists()
    assert (config_root / "profiles" / "review.toml").exists()
    assert (config_root / "templates").is_dir()
    assert (config_root / "prompts").is_dir()
    assert not (config_root / "commands").exists()
    dry_run = runner.invoke(
        app,
        [
            "--config-file",
            str(config_root / "config.toml"),
            "pi",
            "run",
            "--dry-run",
            "Fix tests",
        ],
    )
    assert dry_run.exit_code == 0


def test_config_doctor_reports_pi_session_conflict(tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="pi",
        profile="readonly",
        profile_body="""
        [harness.pi]
        session_mode = "harnessbridge"
        session_dir = ".harnessbridge/pi-sessions"
        """,
    )

    result = runner.invoke(
        app,
        ["--config-file", str(config_file), "config", "doctor"],
    )

    assert result.exit_code == 1
    assert "config doctor: unhealthy" in result.stdout
    assert "[harness.pi] session options" in result.stdout
    assert 'session_mode = "native"' in result.stdout


def test_preview_prompt_renders_human_summary(monkeypatch) -> None:
    monkeypatch.setattr(
        "harnessbridge.cli.cli_preview.build_preview",
        lambda **kwargs: _sample_preview(),
    )
    monkeypatch.setattr(
        f"{_CLI_MOD}.run_once",
        lambda **kwargs: (_ for _ in ()).throw(
            AssertionError("run_once should not be called")
        ),
    )

    result = runner.invoke(app, ["preview", "prompt", "fix tests"])

    assert result.exit_code == 0
    assert "PREVIEW  opencode/github-copilot/gpt-5-mini" in result.stdout
    assert "Value sources:" in result.stdout
    assert "Slash prompts:" in result.stdout
    assert "Command:" in result.stdout
    assert "Prompt preview:" in result.stdout


def test_preview_file_reads_stdin(monkeypatch) -> None:
    captured: dict[str, object] = {}

    monkeypatch.setattr(
        "harnessbridge.cli.cli_preview.build_preview",
        lambda **kwargs: (
            captured.update(kwargs) or _sample_preview(final_prompt=kwargs["prompt"])
        ),
    )

    result = runner.invoke(app, ["preview", "file", "-"], input="stdin preview")

    assert result.exit_code == 0
    assert captured["prompt"] == "stdin preview"
    assert "stdin preview" in result.stdout


def test_preview_prompt_json_emits_full_preview_payload(monkeypatch) -> None:
    monkeypatch.setattr(
        "harnessbridge.cli.cli_preview.build_preview",
        lambda **kwargs: _sample_preview(),
    )

    result = runner.invoke(
        app,
        ["--output", "json", "preview", "prompt", "fix tests"],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["kind"] == "preview"
    assert payload["version"] == 1
    assert payload["schema_version"] == 1
    assert payload["generated_at"]
    assert payload["summary"]["harness"] == "opencode"
    assert payload["config"]["value_sources"]["variant"]["section"] == (
        "harness.opencode"
    )
    assert payload["harness"]["provider_settings"]["permission_json"] == "<set>"
    assert payload["command"]["display"].startswith("opencode run")
    assert payload["prepared"]["slash_prompt_invocations"][0]["name"] == "review"
    assert payload["prompt"]["arguments"] == []
    assert payload["prompt"]["final_text"] == "wrapped prompt"
    assert payload["prompt"]["estimated_tokens"] == 42


def test_preview_prompt_includes_disable_extensions_from_config(tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        disable_extensions = true
        """,
    )

    result = runner.invoke(
        app,
        [
            "--output",
            "json",
            "--config-file",
            str(config_file),
            "preview",
            "prompt",
            "fix tests",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    argv = payload["command"]["argv"]
    assert argv[0:4] == ["codex", "exec", "--disable", "plugins"]
    assert "fix tests" in argv


def test_preview_prompt_shell_emits_command_only(monkeypatch) -> None:
    monkeypatch.setattr(
        "harnessbridge.cli.cli_preview.build_preview",
        lambda **kwargs: _sample_preview(),
    )

    result = runner.invoke(app, ["preview", "--shell", "prompt", "fix tests"])

    assert result.exit_code == 0
    assert result.stdout == (
        "opencode run --model github-copilot/gpt-5-mini --variant high "
        "'wrapped prompt'\n"
    )


def test_preview_shell_rejects_json_output(monkeypatch) -> None:
    monkeypatch.setattr(
        "harnessbridge.cli.cli_preview.build_preview",
        lambda **kwargs: _sample_preview(),
    )

    result = runner.invoke(
        app,
        ["--output", "json", "preview", "--shell", "prompt", "fix tests"],
    )

    assert result.exit_code == 2
    assert "preview --shell cannot be combined with JSON output" in result.stderr


def test_top_level_version_prints_package_version() -> None:
    result = runner.invoke(app, ["--version"])

    assert result.exit_code == 0
    assert result.stdout.strip() == __version__


def test_get_version_falls_back_to_package_metadata(monkeypatch) -> None:
    def fake_import_module(name: str) -> object:
        raise ImportError(name)

    monkeypatch.setattr("harnessbridge.versioning.import_module", fake_import_module)
    monkeypatch.setattr("harnessbridge.versioning.pkg_version", lambda name: "9.9.9")

    assert get_version() == "9.9.9"


def test_get_version_returns_unknown_without_generated_or_installed_version(
    monkeypatch,
) -> None:
    def fake_import_module(name: str) -> object:
        raise ImportError(name)

    def fake_pkg_version(name: str) -> str:
        raise PackageNotFoundError(name)

    monkeypatch.setattr("harnessbridge.versioning.import_module", fake_import_module)
    monkeypatch.setattr("harnessbridge.versioning.pkg_version", fake_pkg_version)

    assert get_version() == "0+unknown"


def test_python_module_execution_prints_help(monkeypatch) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    monkeypatch.setattr(subprocess, "Popen", _ORIGINAL_SUBPROCESS_POPEN)
    env = dict(os.environ)
    pythonpath = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        str(repo_root) if not pythonpath else f"{repo_root}{os.pathsep}{pythonpath}"
    )

    result = subprocess.run(
        [sys.executable, "-m", "harnessbridge.cli.main", "--help"],
        cwd=repo_root,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0
    assert result.stdout.strip()
    assert "--version" in result.stdout


def test_python_module_execution_prints_help_without_generated_version_file(
    tmp_path: Path, monkeypatch
) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    package_root = repo_root / "harnessbridge"
    copied_package_root = tmp_path / "harnessbridge"

    shutil.copytree(
        package_root,
        copied_package_root,
        ignore=shutil.ignore_patterns("__pycache__", "_version.py"),
    )
    monkeypatch.setattr(subprocess, "Popen", _ORIGINAL_SUBPROCESS_POPEN)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(tmp_path)

    result = subprocess.run(
        [sys.executable, "-m", "harnessbridge.cli.main", "--help"],
        cwd=tmp_path,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0
    assert result.stdout.strip()
    assert "--version" in result.stdout


def test_hbridge_commands_subcommand_is_removed(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text("", encoding="utf-8")

    result = runner.invoke(
        app,
        ["--config-file", str(config_file), "commands", "list"],
    )

    assert result.exit_code != 0
    assert "No such command 'commands'" in (result.stderr or result.stdout)


def test_prompts_list_and_show_use_prompt_metadata(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    config_file.write_text("", encoding="utf-8")
    (prompts_dir / "coverage.md").write_text(
        "\n".join(
            [
                "---",
                "description: Increase unit test coverage",
                "argument-hint: <count>",
                "---",
                "Increase coverage by adding $1 tests.",
                "",
            ]
        ),
        encoding="utf-8",
    )

    list_result = runner.invoke(
        app,
        ["--config-file", str(config_file), "prompts", "list"],
    )
    show_result = runner.invoke(
        app,
        ["--config-file", str(config_file), "prompts", "show", "coverage"],
    )
    json_result = runner.invoke(
        app,
        [
            "--config-file",
            str(config_file),
            "--output",
            "json",
            "prompts",
            "show",
            "coverage",
        ],
    )

    assert list_result.exit_code == 0
    assert "/coverage <count> — Increase unit test coverage" in list_result.stdout
    assert show_result.exit_code == 0
    assert "Description: Increase unit test coverage" in show_result.stdout
    assert "Argument hint: <count>" in show_result.stdout
    assert "Body:" in show_result.stdout
    assert json_result.exit_code == 0
    payload = json.loads(json_result.stdout)
    assert payload["argument_hint"] == "<count>"
    assert payload["source_kind"] == "prompt"


def test_prompts_add_writes_project_prompt_file(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(
        app,
        [
            "prompts",
            "add",
            "coverage",
            "--project",
            "--description",
            "Increase unit test coverage",
            "--argument-hint",
            "<count>",
            "--body",
            "Increase coverage by adding $1 tests.",
        ],
    )

    prompt_path = tmp_path / ".harnessbridge" / "prompts" / "coverage.md"

    assert result.exit_code == 0
    assert prompt_path.exists()
    assert prompt_path.read_text(encoding="utf-8") == (
        "---\n"
        "description: Increase unit test coverage\n"
        "argument-hint: <count>\n"
        "---\n"
        "\n"
        "Increase coverage by adding $1 tests.\n"
    )


def test_pi_run_dry_run_applies_top_level_prompt_args(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    config_file.write_text("", encoding="utf-8")
    (prompts_dir / "coverage.md").write_text(
        "\n".join(
            [
                "---",
                "description: Increase unit test coverage",
                "argument-hint: <count>",
                "---",
                "Increase coverage by adding $1 tests.",
                "",
            ]
        ),
        encoding="utf-8",
    )

    result = runner.invoke(
        app,
        [
            "--config-file",
            str(config_file),
            "--output",
            "json",
            "pi",
            "run",
            "--dry-run",
            "--arg",
            "1",
            "/coverage",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["prompt"]["arguments"] == ["1"]
    assert payload["prompt"]["final_text"].startswith(
        "Increase coverage by adding 1 tests."
    )
    assert payload["prepared"]["slash_prompt_invocations"][0]["args"] == ["1"]


def test_prompts_lint_expand_and_test_prompts(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    config_file.write_text("", encoding="utf-8")
    (prompts_dir / "review.md").write_text(
        "\n".join(
            [
                "---",
                "description: Review selected files",
                "agent: review",
                "---",
                "Review these files:",
                "$@",
                "",
            ]
        ),
        encoding="utf-8",
    )

    lint_result = runner.invoke(
        app,
        ["--config-file", str(config_file), "prompts", "lint", "review"],
    )
    expand_result = runner.invoke(
        app,
        [
            "--config-file",
            str(config_file),
            "prompts",
            "expand",
            "/review foo.py bar.py",
        ],
    )
    test_result = runner.invoke(
        app,
        [
            "--config-file",
            str(config_file),
            "--output",
            "json",
            "prompts",
            "test",
            "review",
            "foo.py",
        ],
    )

    assert lint_result.exit_code == 0
    assert "OK /review" in lint_result.stdout
    assert "runtime overrides: agent_name=review" in lint_result.stdout
    assert expand_result.exit_code == 0
    assert "Expanded text:" in expand_result.stdout
    assert "Review these files:" in expand_result.stdout
    assert "/review: /review foo.py bar.py" in expand_result.stdout
    assert test_result.exit_code == 0
    payload = json.loads(test_result.stdout)
    assert payload["kind"] == "slash_prompt_test"
    assert payload["slash_prompt_name"] == "review"
    assert payload["expanded_text"] == "Review these files:\nfoo.py\n"
    assert payload["runtime_overrides"]["agent_name"]["value"] == "review"


def test_replay_result_file_renders_saved_result(tmp_path) -> None:
    replay_file = tmp_path / "result.json"
    replay_file.write_text(
        json.dumps(result_to_dict(_sample_result())),
        encoding="utf-8",
    )

    result = runner.invoke(app, ["replay", str(replay_file)])

    assert result.exit_code == 0
    assert "SUCCESS  codex" in result.stdout
    assert f"- replayed from: {replay_file}" in result.stdout


def test_replay_events_jsonl_renders_filtered_events(tmp_path) -> None:
    replay_file = tmp_path / "events.jsonl"
    replay_file.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "ts": "2026-04-16T00:00:00+00:00",
                        "kind": "state",
                        "state": "running",
                    }
                ),
                json.dumps(
                    {
                        "ts": "2026-04-16T00:00:01+00:00",
                        "kind": "event",
                        "event": {"type": "turn.completed", "message": "done"},
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = runner.invoke(
        app,
        ["--event-filter", "turn.completed", "replay", str(replay_file)],
    )

    assert result.exit_code == 0
    assert "timeline:" in result.stdout
    assert "state: running" in result.stdout
    assert "[turn.completed] done" in result.stdout
    assert "terminal event: [turn.completed] done" in result.stdout


def test_replay_events_jsonl_groups_repeated_events(tmp_path) -> None:
    replay_file = tmp_path / "events.jsonl"
    replay_file.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "ts": "2026-04-16T00:00:00+00:00",
                        "kind": "event",
                        "event": {"type": "turn.completed", "message": "done"},
                    }
                ),
                json.dumps(
                    {
                        "ts": "2026-04-16T00:00:00+00:00",
                        "kind": "event",
                        "event": {"type": "turn.completed", "message": "done"},
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = runner.invoke(app, ["replay", str(replay_file)])

    assert result.exit_code == 0
    assert "[turn.completed x2] done" in result.stdout


def test_replay_events_jsonl_can_render_live_presentation(tmp_path) -> None:
    replay_file = tmp_path / "events.jsonl"
    replay_file.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "ts": "2026-04-16T00:00:00+00:00",
                        "kind": "state",
                        "state": "running",
                    }
                ),
                json.dumps(
                    {
                        "ts": "2026-04-16T00:00:01+00:00",
                        "kind": "event",
                        "event": {"type": "turn.started", "message": "running checks"},
                    }
                ),
                json.dumps(
                    {
                        "ts": "2026-04-16T00:00:02+00:00",
                        "kind": "event",
                        "event": {"type": "turn.completed", "message": "done"},
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    result = runner.invoke(app, ["--present-live", "replay", str(replay_file)])

    assert result.exit_code == 0
    assert result.stdout == ""
    assert "[live]" in result.stderr
    assert f"replayed from: {replay_file}" in result.stderr


def test_replay_result_file_can_emit_jsonl(tmp_path) -> None:
    replay_file = tmp_path / "result.json"
    replay_file.write_text(
        json.dumps(result_to_dict(_sample_result())),
        encoding="utf-8",
    )

    result = runner.invoke(app, ["--output", "jsonl", "replay", str(replay_file)])

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["kind"] == "result"
    assert payload["result"]["status"] == "succeeded"


def test_config_show_prints_resolved_values(tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        model = "gpt-4"
        prompt_template_file = "template.md"
        """,
    )

    result = runner.invoke(app, ["--config-file", str(config_file), "config", "show"])

    assert result.exit_code == 0
    assert "harness: codex" in result.stdout
    assert "model: gpt-4" in result.stdout
    assert "prompt_template_file: template.md" in result.stdout
    assert "value sources:" in result.stdout
    assert str(config_file.resolve()) in result.stdout


def test_config_show_prints_json(tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        json = true
        """,
    )

    result = runner.invoke(
        app, ["--config-file", str(config_file), "--json", "config", "show"]
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["harness"] == "codex"


def test_config_show_includes_runtime_knobs(tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        capture_strategy = "tail"
        max_stdout_bytes = 100
        max_stderr_bytes = 200
        max_combined_output_bytes = 300
        collect_events = true
        """,
    )

    result = runner.invoke(app, ["--config-file", str(config_file), "config", "show"])

    assert result.exit_code == 0
    assert "capture_strategy: tail" in result.stdout
    assert "max_stdout_bytes: 100" in result.stdout
    assert "collect_events: True" in result.stdout


def test_config_show_rejects_removed_collect_usage_key(tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        collect_usage = true
        """,
    )

    result = runner.invoke(app, ["--config-file", str(config_file), "config", "show"])

    assert result.exit_code != 0
    combined = f"{result.stdout}\n{result.stderr}"
    assert "collect_usage" in combined


def test_config_show_surfaces_opencode_provider_config(tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="opencode",
        profile="readonly",
        profile_body="""
        [harness.opencode]
        title_prefix = "rtd"
        disable_autocompact = true
        permission_json = '{"allow":["read"]}'
        """,
    )

    result = runner.invoke(app, ["--config-file", str(config_file), "config", "show"])

    assert result.exit_code == 0
    assert "provider_env:" in result.stdout
    assert "OPENCODE_DISABLE_AUTOCOMPACT: true" in result.stdout
    assert "OPENCODE_PERMISSION" in result.stdout
    assert "provider_settings:" in result.stdout
    assert "permission_json: <set>" in result.stdout


def test_config_show_surfaces_codex_provider_config(tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        profile = "reviewer"
        """,
    )

    result = runner.invoke(app, ["--config-file", str(config_file), "config", "show"])

    assert result.exit_code == 0
    assert "provider_settings:" in result.stdout
    assert "profile: reviewer" in result.stdout


def test_config_show_and_why_surface_session_mode(tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        session_mode = "native"
        """,
    )

    show_result = runner.invoke(
        app,
        ["--config-file", str(config_file), "config", "show"],
    )
    why_result = runner.invoke(
        app,
        ["--config-file", str(config_file), "config", "why", "session_mode"],
    )

    assert show_result.exit_code == 0
    assert "session_mode: native" in show_result.stdout
    assert why_result.exit_code == 0
    assert "field: session_mode" in why_result.stdout
    assert "value: native" in why_result.stdout


def test_config_show_surfaces_copilot_provider_config(tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="copilot",
        profile="review",
        profile_body="""
        [harness.copilot]
        title_prefix = "rtd"
        permission_preset = "allow-all"
        allow_tools = ["shell(ls)"]
        add_dirs = ["../shared"]
        """,
    )

    result = runner.invoke(app, ["--config-file", str(config_file), "config", "show"])

    assert result.exit_code == 0
    assert "provider_settings:" in result.stdout
    assert "permission_preset: allow-all" in result.stdout
    assert "add_dirs: ['../shared']" in result.stdout


def test_config_trace_and_why_report_value_sources(tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        model = "gpt-4"
        variant = "high"
        """,
    )

    trace_result = runner.invoke(
        app,
        ["--config-file", str(config_file), "config", "trace"],
    )
    why_result = runner.invoke(
        app,
        ["--config-file", str(config_file), "--json", "config", "why", "variant"],
    )

    assert trace_result.exit_code == 0
    assert "- model: gpt-4 (config from " in trace_result.stdout
    assert why_result.exit_code == 0
    payload = json.loads(why_result.stdout)
    assert payload["version"] == 1
    assert payload["schema_version"] == 1
    assert payload["generated_at"]
    assert payload["field"] == "variant"
    assert payload["origin"] == "config"
    assert payload["section"] == "harness.codex"


def test_config_doctor_reports_missing_prompt_template(tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        prompt_template_file = "missing-template.md"
        """,
    )

    result = runner.invoke(
        app,
        ["--config-file", str(config_file), "--json", "config", "doctor"],
    )

    assert result.exit_code == 1
    payload = json.loads(result.stdout)
    assert payload["version"] == 1
    assert payload["schema_version"] == 1
    assert payload["generated_at"]
    assert payload["healthy"] is False
    assert any(
        "prompt_template_file does not exist" in item for item in payload["errors"]
    )


def test_prompt_command_forwards_copilot_cli_options(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(
        app,
        [
            "--harness",
            "copilot",
            "--copilot-permission-preset",
            "allow-all",
            "--copilot-add-dir",
            "/tmp/work",
            "--copilot-allow-tool",
            "shell(ls)",
            "--copilot-allow-url",
            "github.com",
            "--copilot-continue",
            "prompt",
            "fix tests",
        ],
    )

    assert result.exit_code == 0
    assert captured["copilot_permission_preset"] == "allow-all"
    assert captured["copilot_add_dirs"] == ("/tmp/work",)
    assert captured["copilot_allow_tools"] == ("shell(ls)",)
    assert captured["copilot_allow_urls"] == ("github.com",)
    assert captured["copilot_continue"] is True


def test_prompt_command_forwards_pi_cli_options(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(
        app,
        [
            "--harness",
            "pi",
            "--variant",
            "high",
            "--pi-provider",
            "openai",
            "--pi-thinking",
            "high",
            "--pi-tool",
            "read",
            "--pi-tool",
            "grep",
            "--pi-resume",
            "session-1",
            "--pi-offline",
            "prompt",
            "fix tests",
        ],
    )

    assert result.exit_code == 0
    assert captured["variant"] == "high"
    assert captured["pi_provider"] == "openai"
    assert captured["pi_thinking"] == "high"
    assert captured["pi_tools"] == ("read", "grep")
    assert captured["pi_resume"] == "session-1"
    assert captured["pi_offline"] is True


def test_prompt_command_rejects_removed_codex_ephemeral_option() -> None:
    result = runner.invoke(
        app,
        [
            "--harness",
            "codex",
            "--codex-ephemeral",
            "prompt",
            "fix tests",
        ],
    )

    assert result.exit_code != 0
    assert "No such option" in result.output


def test_prompt_command_forwards_session_mode(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(
        app,
        [
            "--harness",
            "codex",
            "--session-mode",
            "native",
            "prompt",
            "fix tests",
        ],
    )

    assert result.exit_code == 0
    assert captured["session_mode"] == "native"


def test_prompt_command_forwards_workspace_roots(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(
        app,
        [
            "--harness",
            "codex",
            "--read-root",
            "../src",
            "--write-root",
            "./workspace",
            "prompt",
            "fix tests",
        ],
    )

    assert result.exit_code == 0
    assert captured["read_roots"] == ("../src",)
    assert captured["write_roots"] == ("./workspace",)


def test_config_show_surfaces_pi_provider_config(tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="pi",
        profile="readonly",
        profile_body="""
        [harness.pi]
        provider = "openai"
        offline = true
        thinking = "high"
        tools = ["read", "grep"]
        """,
    )

    result = runner.invoke(app, ["--config-file", str(config_file), "config", "show"])

    assert result.exit_code == 0
    assert "provider_settings:" in result.stdout
    assert "provider: openai" in result.stdout
    assert "variant: high" in result.stdout
    assert "thinking: high" in result.stdout
    assert "tools: ['read', 'grep']" in result.stdout


def test_config_show_json_masks_opencode_permission_payload(
    monkeypatch,
    tmp_path,
) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="opencode",
        profile="readonly",
        profile_body="""
        [harness.opencode]
        disable_autocompact = true
        permission_json = '{"allow":["read"]}'
        """,
    )
    monkeypatch.setattr(
        "harnessbridge.cli.cli_config.get_harness", lambda name: OpenCodeHarness()
    )

    result = runner.invoke(
        app,
        ["--config-file", str(config_file), "--output", "json", "config", "show"],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["provider_settings"]["permission_json"] == "<set>"
    assert payload["provider_env"]["OPENCODE_DISABLE_AUTOCOMPACT"] == "true"


def test_config_example_prints_template_key() -> None:
    result = runner.invoke(app, ["config", "example"])

    assert result.exit_code == 0
    assert "[default_profile]" in result.stdout


def test_harnesses_print_harness_capabilities(monkeypatch) -> None:
    harnesses = {
        "codex": FakeCLIAdapter(
            "codex",
            completion_hint="codex hint",
            final_message_file=True,
        ),
        "copilot": FakeCLIAdapter("copilot", available=False),
    }
    monkeypatch.setattr(f"{_CLI_MOD}.supported_harnesses", lambda: tuple(harnesses))
    monkeypatch.setattr(
        f"{_CLI_MOD}.iter_harnesses",
        lambda: tuple(
            type(
                "Registration",
                (),
                {"name": name, "harness": harness, "source": "builtin"},
            )()
            for name, harness in harnesses.items()
        ),
    )
    monkeypatch.setattr(f"{_CLI_MOD}.get_harness", lambda name: harnesses[name])

    result = runner.invoke(app, ["harnesses"])

    assert result.exit_code == 0
    assert "codex: source=builtin available=True" in result.stdout
    assert "usage=False" in result.stdout
    assert "live_events=True" in result.stdout
    assert "structured_output_mode=json-lines" in result.stdout
    assert "sessions=False" in result.stdout
    assert "copilot: source=builtin available=False" in result.stdout
    assert "hint: codex hint" in result.stdout


def test_doctor_succeeds_with_valid_setup(monkeypatch, tmp_path) -> None:
    template_file = tmp_path / "prompt_template.md"
    template_file.write_text("{{prompt}}", encoding="utf-8")
    harness_root = tmp_path / "harnesses" / "codex"
    harness_root.mkdir(parents=True)
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body=f"""
        [harness.codex]
        cwd = "{tmp_path}"
        done_file = ".done"
        prompt_template_file = "{template_file}"
        """,
    )
    harnesses = {"codex": FakeCLIAdapter("codex")}
    monkeypatch.setattr(f"{_CLI_MOD}.supported_harnesses", lambda: ("codex",))
    monkeypatch.setattr(f"{_CLI_MOD}.get_harness", lambda name: harnesses[name])

    result = runner.invoke(app, ["--config-file", str(config_file), "doctor"])

    assert result.exit_code == 0
    assert "OK config layer:explicit:" in result.stdout
    assert f"OK primary config root: {tmp_path}" in result.stdout
    assert "OK prompt_template_file:" in result.stdout
    assert "OK harness config env:" in result.stdout
    assert "OK selected harness:" in result.stdout
    assert "Next suggested commands" in result.stdout
    assert "harnessbridge harnesses" in result.stdout


def test_doctor_fails_for_invalid_template(monkeypatch, tmp_path) -> None:
    template_file = tmp_path / "prompt_template.md"
    template_file.write_text("missing placeholder", encoding="utf-8")
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body=f"""
        [harness.codex]
        cwd = "{tmp_path}"
        prompt_template_file = "{template_file}"
        """,
    )
    harnesses = {"codex": FakeCLIAdapter("codex")}
    monkeypatch.setattr(f"{_CLI_MOD}.supported_harnesses", lambda: ("codex",))
    monkeypatch.setattr(f"{_CLI_MOD}.get_harness", lambda name: harnesses[name])

    result = runner.invoke(app, ["--config-file", str(config_file), "doctor"])

    assert result.exit_code == 1
    assert "FAIL prompt_template_file:" in result.stdout


def test_doctor_flags_unsupported_harness_sections(monkeypatch, tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        model = "gpt-5"

        [harness.unknown]
        model = "gpt-4"
        """,
    )
    monkeypatch.setattr(f"{_CLI_MOD}.supported_harnesses", lambda: ("codex",))
    monkeypatch.setattr(f"{_CLI_MOD}.get_harness", lambda name: FakeCLIAdapter(name))

    result = runner.invoke(app, ["--config-file", str(config_file), "doctor"])

    assert result.exit_code == 1
    assert "FAIL config:harness.unknown: unsupported harness section" in result.stdout


def test_doctor_flags_harness_capability_mismatch(monkeypatch, tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        agent_name = "review"
        """,
    )
    monkeypatch.setattr(f"{_CLI_MOD}.supported_harnesses", lambda: ("codex",))
    monkeypatch.setattr(f"{_CLI_MOD}.get_harness", lambda name: FakeCLIAdapter(name))

    result = runner.invoke(app, ["--config-file", str(config_file), "doctor"])

    assert result.exit_code == 1
    assert "FAIL selected harness config:" in result.stdout


def test_doctor_reports_copilot_session_checks(monkeypatch, tmp_path) -> None:
    harness_root = tmp_path / "harnesses" / "copilot"
    (harness_root / "session-state").mkdir(parents=True)
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="copilot",
        profile="review",
        profile_body="""
        [harness.copilot]
        permission_preset = "allow-all-tools"
        """,
    )
    harnesses = {"copilot": FakeCLIAdapter("copilot")}
    monkeypatch.setattr(
        f"{_CLI_MOD}.list_copilot_sessions",
        lambda **kwargs: [],
    )
    monkeypatch.setattr(f"{_CLI_MOD}.supported_harnesses", lambda: ("copilot",))
    monkeypatch.setattr(f"{_CLI_MOD}.get_harness", lambda name: harnesses[name])

    result = runner.invoke(app, ["--config-file", str(config_file), "doctor"])

    assert result.exit_code == 0
    assert "OK copilot permissions: allow-all-tools" in result.stdout
    assert "OK copilot session-state:" in result.stdout
    assert "OK copilot session listing:" in result.stdout


def test_invalid_agent_fails_with_helpful_error(monkeypatch) -> None:
    def raise_error(**kwargs):
        raise UnsupportedHarnessError(
            "Unsupported harness 'bad'. Supported harnesses: codex."
        )

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", raise_error)

    result = runner.invoke(app, ["--harness", "bad", "prompt", "fix tests"])

    assert result.exit_code == 1
    assert "Unsupported harness 'bad'" in result.stderr


def test_json_output_prints_valid_json(monkeypatch) -> None:
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: _sample_result())

    result = runner.invoke(app, ["--json", "prompt", "fix tests"])

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["harness"] == "codex"
    assert payload["status"] == "succeeded"


def test_output_json_prints_valid_json(monkeypatch) -> None:
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: _sample_result())

    result = runner.invoke(app, ["--output", "json", "prompt", "fix tests"])

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["harness"] == "codex"
    assert payload["status"] == "succeeded"


def test_output_jsonl_streams_items_in_order(monkeypatch) -> None:
    timestamp = datetime(2026, 4, 16, tzinfo=timezone.utc)

    def fake_run_stream(**kwargs):
        del kwargs
        yield RunStreamItem(timestamp=timestamp, kind="state", state="starting")
        yield RunStreamItem(timestamp=timestamp, kind="stdout", text="hello\n")
        yield RunStreamItem(
            timestamp=timestamp,
            kind="event",
            raw_line='{"type":"turn.completed"}\n',
            event={"type": "turn.completed"},
        )
        yield RunStreamItem(
            timestamp=timestamp,
            kind="result",
            result=_sample_result(),
        )

    monkeypatch.setattr(f"{_CLI_MOD}.run_stream", fake_run_stream)

    result = runner.invoke(app, ["--output", "jsonl", "prompt", "fix tests"])

    assert result.exit_code == 0
    lines = [json.loads(line) for line in result.stdout.splitlines()]
    assert [line["kind"] for line in lines] == ["state", "stdout", "event", "result"]
    assert lines[0]["state"] == "starting"
    assert lines[1]["text"] == "hello\n"
    assert lines[2]["event"] == {"type": "turn.completed"}
    assert lines[3]["result"]["status"] == "succeeded"


def test_output_jsonl_filters_events_and_hides_stdout(monkeypatch) -> None:
    timestamp = datetime(2026, 4, 16, tzinfo=timezone.utc)

    def fake_run_stream(**kwargs):
        del kwargs
        yield RunStreamItem(timestamp=timestamp, kind="stdout", text="hello\n")
        yield RunStreamItem(
            timestamp=timestamp,
            kind="event",
            raw_line='{"type":"turn.started"}\n',
            event={"type": "turn.started"},
        )
        yield RunStreamItem(
            timestamp=timestamp,
            kind="event",
            raw_line='{"type":"turn.completed"}\n',
            event={"type": "turn.completed"},
        )
        yield RunStreamItem(
            timestamp=timestamp,
            kind="result",
            result=_sample_result(),
        )

    monkeypatch.setattr(f"{_CLI_MOD}.run_stream", fake_run_stream)

    result = runner.invoke(
        app,
        [
            "--output",
            "jsonl",
            "--hide-stdout",
            "--event-filter",
            "turn.completed",
            "prompt",
            "fix tests",
        ],
    )

    assert result.exit_code == 0
    lines = [json.loads(line) for line in result.stdout.splitlines()]
    assert [line["kind"] for line in lines] == ["event", "result"]
    assert lines[0]["event"] == {"type": "turn.completed"}


def test_output_jsonl_keeps_stream_machine_readable_with_live(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_stream(**kwargs):
        captured.update(kwargs)
        yield RunStreamItem(
            timestamp=datetime(2026, 4, 16, tzinfo=timezone.utc),
            kind="result",
            result=_sample_result(),
        )

    monkeypatch.setattr(f"{_CLI_MOD}.run_stream", fake_run_stream)

    result = runner.invoke(
        app,
        ["--harness", "codex", "--live", "--output", "jsonl", "prompt", "fix tests"],
    )

    assert result.exit_code == 0
    assert json.loads(result.stdout)["kind"] == "result"
    assert captured["live_output"] is True


def test_json_output_prints_launch_error_result(monkeypatch) -> None:
    sample = _sample_result()
    sample.status = RunStatus.LAUNCH_ERROR
    sample.completion_method = "launch_error"
    sample.returncode = None
    sample.pid = None
    sample.stderr = "Unsupported harness 'bad'. Supported harnesses: codex."
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(app, ["--json", "prompt", "fix tests"])

    assert result.exit_code == 1
    payload = json.loads(result.stdout)
    assert payload["status"] == "launch_error"
    assert payload["stderr"] == "Unsupported harness 'bad'. Supported harnesses: codex."


def test_jsonl_errors_print_structured_payload() -> None:
    result = runner.invoke(app, ["--output", "jsonl", "prompt", "fix tests"])

    assert result.exit_code == 1
    payload = json.loads(result.stdout)
    assert payload["kind"] == "result"
    assert payload["result"]["status"] == "launch_error"
    assert "No harness configured" in payload["result"]["stderr"]


def test_config_can_enable_json_output(monkeypatch, tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        json = true
        """,
    )
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: _sample_result())

    result = runner.invoke(
        app, ["--config-file", str(config_file), "prompt", "fix tests"]
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["harness"] == "codex"


def test_no_json_overrides_config(monkeypatch, tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        json = true
        """,
    )
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: _sample_result())

    result = runner.invoke(
        app,
        ["--config-file", str(config_file), "--no-json", "prompt", "fix tests"],
    )

    assert result.exit_code == 0
    assert "SUCCESS  codex" in result.stdout


def test_output_human_overrides_config_json(monkeypatch, tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        json = true
        """,
    )
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: _sample_result())

    result = runner.invoke(
        app,
        ["--config-file", str(config_file), "--output", "human", "prompt", "fix tests"],
    )

    assert result.exit_code == 0
    assert "SUCCESS  codex" in result.stdout


def test_human_output_prefers_final_message(monkeypatch) -> None:
    sample = _sample_result()
    sample.final_message = "final answer"
    sample.stdout = '{"type": "turn.completed"}'
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(app, ["prompt", "fix tests"])

    assert result.exit_code == 0
    assert "final answer" in result.stdout
    assert "turn.completed" not in result.stdout


def test_human_output_prefers_normalized_assistant_frames_over_structured_stdout(
    monkeypatch,
) -> None:
    sample = _sample_result()
    sample.harness = "pi"
    sample.structured_output = True
    sample.final_message = None
    sample.stdout = '{"type":"message_end","message":{"role":"assistant"}}'
    sample.assistant_frames = [
        AssistantFrame(
            source_event_type="message_end",
            text="All tests passed.",
            is_partial=False,
            is_final=True,
        )
    ]
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(app, ["prompt", "fix tests"])

    assert result.exit_code == 0
    assert "All tests passed." in result.stdout
    assert '"type":"message_end"' not in result.stdout


def test_pi_present_live_filters_raw_json_event_stream(monkeypatch) -> None:
    sample = _sample_result()
    sample.harness = "pi"
    sample.structured_output = True
    sample.stdout = "\n".join(
        [
            '{"type":"session","id":"ses_1"}',
            (
                '{"type":"message_update","assistantMessageEvent":'
                '{"type":"thinking_delta","delta":"thinking"},"message":'
                '{"role":"assistant","content":[{"type":"thinking",'
                '"thinking":"thinking"}]}}'
            ),
            (
                '{"type":"message_end","message":{"role":"assistant","content":'
                '[{"type":"text","text":"All tests passed."}]}}'
            ),
        ]
    )
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(
        app,
        ["--harness", "pi", "--present-live", "prompt", "run tests"],
    )

    assert result.exit_code == 0
    assert "All tests passed." in result.stdout
    assert '{"type":"session"' not in result.stdout
    assert '"type":"message_update"' not in result.stdout


def test_pi_present_live_hides_json_when_no_assistant_text(monkeypatch) -> None:
    sample = _sample_result()
    sample.harness = "pi"
    sample.structured_output = True
    sample.stdout = "\n".join(
        [
            '{"type":"session","id":"ses_1"}',
            '{"type":"agent_start"}',
            '{"type":"turn_start"}',
            '{"type":"turn_end"}',
        ]
    )
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(
        app,
        ["--harness", "pi", "--present-live", "prompt", "run tests"],
    )

    assert result.exit_code == 0
    assert '{"type":"session"' not in result.stdout
    assert "Final output:" not in result.stdout


def test_pi_present_live_ignores_tokenized_delta_fragments(monkeypatch) -> None:
    sample = _sample_result()
    sample.harness = "pi"
    sample.structured_output = True
    sample.stdout = "\n".join(
        [
            '{"type":"session","id":"ses_1"}',
            (
                '{"type":"message_update","assistantMessageEvent":'
                '{"type":"text_delta","delta":"19"}}'
            ),
            (
                '{"type":"message_update","assistantMessageEvent":'
                '{"type":"text_delta","delta":"s"}}'
            ),
            (
                '{"type":"message_update","assistantMessageEvent":'
                '{"type":"text_delta","delta":"."}}'
            ),
            (
                '{"type":"message_end","message":{"role":"assistant","content":'
                '[{"type":"text","text":"pytest ran: 5 passed in 0.19s."}]}}'
            ),
        ]
    )
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(
        app,
        ["--harness", "pi", "--present-live", "prompt", "run tests"],
    )

    assert result.exit_code == 0
    assert "pytest ran: 5 passed in 0.19s." in result.stdout
    assert "\n19\n" not in result.stdout
    assert "\ns\n" not in result.stdout
    assert "\n.\n" not in result.stdout


def test_pi_present_live_collapses_progressive_partial_updates(monkeypatch) -> None:
    sample = _sample_result()
    sample.harness = "pi"
    sample.structured_output = True
    sample.stdout = "\n".join(
        [
            '{"type":"session","id":"ses_1"}',
            (
                '{"type":"message_update","assistantMessageEvent":'
                '{"type":"text_partial","partial":{"role":"assistant","content":'
                '[{"type":"text","text":"pytest run complete: 5 passed in"}]}}}'
            ),
            (
                '{"type":"message_update","assistantMessageEvent":'
                '{"type":"text_partial","partial":{"role":"assistant","content":'
                '[{"type":"text","text":"pytest run complete: 5 passed in 0"}]}}}'
            ),
            (
                '{"type":"message_update","assistantMessageEvent":'
                '{"type":"text_partial","partial":{"role":"assistant","content":'
                '[{"type":"text","text":"pytest run complete: 5 passed in 0.12s."}]}}}'
            ),
            (
                '{"type":"message_end","message":{"role":"assistant","content":'
                '[{"type":"text","text":"pytest run complete: 5 passed in 0.12s."}]}}'
            ),
        ]
    )
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(
        app,
        ["--harness", "pi", "--present-live", "prompt", "run tests"],
    )

    assert result.exit_code == 0
    assert "pytest run complete: 5 passed in 0.12s." in result.stdout
    assert "pytest run complete: 5 passed in\n" not in result.stdout
    assert "pytest run complete: 5 passed in 0\n" not in result.stdout


def test_pi_present_live_uses_message_end_not_message_update_snapshots(
    monkeypatch,
) -> None:
    sample = _sample_result()
    sample.harness = "pi"
    sample.structured_output = True
    sample.stdout = "\n".join(
        [
            (
                '{"type":"message_update","assistantMessageEvent":{"type":"text_delta",'
                '"delta":" passed","partial":{"role":"assistant","content":'
                '[{"type":"text","text":"All tests in tests/test_cli_options.py '
                'passed (5 passed"}]}},"message":{"role":"assistant","content":'
                '[{"type":"text","text":"All tests in tests/test_cli_options.py '
                'passed (5 passed"}]}}'
            ),
            (
                '{"type":"message_update","assistantMessageEvent":{"type":"text_delta",'
                '"delta":").","partial":{"role":"assistant","content":'
                '[{"type":"text","text":"All tests in tests/test_cli_options.py '
                'passed (5 passed)."}]}},"message":{"role":"assistant","content":'
                '[{"type":"text","text":"All tests in tests/test_cli_options.py '
                'passed (5 passed)."}]}}'
            ),
            (
                '{"type":"message_end","message":{"role":"assistant","content":'
                '[{"type":"text","text":"All tests in tests/test_cli_options.py '
                'passed (5 passed)."}]}}'
            ),
        ]
    )
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(
        app,
        ["--harness", "pi", "--present-live", "prompt", "run tests"],
    )

    assert result.exit_code == 0
    assert "All tests in tests/test_cli_options.py passed (5 passed)." in result.stdout
    assert (
        result.stdout.count("All tests in tests/test_cli_options.py passed (5 passed).")
        == 1
    )


def test_opencode_present_live_filters_raw_json_event_stream(monkeypatch) -> None:
    sample = _sample_result()
    sample.harness = "opencode"
    sample.structured_output = True
    sample.stdout = "\n".join(
        [
            '{"type":"step_start","part":{"type":"step-start"}}',
            (
                '{"type":"text","part":{"type":"text","text":"I will run the '
                'test file `tests/test_cli_options.py` with pytest."}}'
            ),
            (
                '{"type":"tool_use","part":{"type":"tool","state":{"status":'
                '"completed","input":{"command":"pytest -q tests/test_cli_options.py"},'
                '"output":"..... [100%]\\n5 passed in 0.14s\\n"}}}'
            ),
            '{"type":"step_finish","part":{"type":"step-finish"}}',
        ]
    )
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(
        app,
        ["--harness", "opencode", "--present-live", "prompt", "run tests"],
    )

    assert result.exit_code == 0
    assert (
        "I will run the test file `tests/test_cli_options.py` with pytest."
        in result.stdout
    )
    assert "$ pytest -q tests/test_cli_options.py" in result.stdout
    assert "5 passed in 0.14s" in result.stdout
    assert '{"type":"step_start"' not in result.stdout
    assert '"type":"tool_use"' not in result.stdout


def test_opencode_present_live_hides_json_when_only_step_markers(monkeypatch) -> None:
    sample = _sample_result()
    sample.harness = "opencode"
    sample.structured_output = True
    sample.stdout = "\n".join(
        [
            '{"type":"step_start","part":{"type":"step-start"}}',
            '{"type":"step_finish","part":{"type":"step-finish"}}',
        ]
    )
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(
        app,
        ["--harness", "opencode", "--present-live", "prompt", "run tests"],
    )

    assert result.exit_code == 0
    assert '{"type":"step_start"' not in result.stdout
    assert "Final output:" not in result.stdout


def test_human_output_shows_failure_summary(monkeypatch) -> None:
    sample = _sample_result()
    sample.status = RunStatus.FAILED
    sample.stdout = "partial output\n"
    sample.stderr = "boom\n"
    sample.final_message = None
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(app, ["prompt", "fix tests"])

    assert result.exit_code == 1
    assert "FAILED  codex" in result.stdout
    assert "Notices:" in result.stdout
    assert "- status=failed completion=process_exit" in result.stdout
    assert "Last meaningful output:" in result.stdout
    assert "partial output" in result.stdout


def test_human_output_shows_notices_and_events(monkeypatch) -> None:
    sample = _sample_result()
    sample.runtime_warnings = ["stdout truncated at 4 bytes by capture policy"]
    sample.stdout_transcript_path = "/tmp/stdout.log"
    sample.event_transcript_path = "/tmp/events.jsonl"
    sample.event_count = 1
    sample.stdout_truncated = True
    sample.events = [
        type(
            "Event",
            (),
            {
                "timestamp": datetime(2026, 4, 16, tzinfo=timezone.utc),
                "source": "event",
                "raw_line": '{"type":"turn.completed"}\n',
                "event": {"type": "turn.completed"},
            },
        )()
    ]
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(app, ["--show-events", "prompt", "fix tests"])

    assert result.exit_code == 0
    assert "Notices:" in result.stdout
    assert "- stdout truncated at 4 bytes by capture policy" in result.stdout
    assert "- stdout transcript: /tmp/stdout.log" in result.stdout
    assert "- event transcript: /tmp/events.jsonl" in result.stdout
    assert "Events:" in result.stdout
    assert '{"type": "turn.completed"}' in result.stdout


def test_human_output_verbose_includes_prepared_run_metadata(monkeypatch) -> None:
    sample = _sample_result()
    sample.resolved_primary_config_root = "/repo/.harnessbridge"
    sample.resolved_prompt_template_file = "/repo/.harnessbridge/templates/review.md"
    sample.done_file = "/repo/.harnessbridge/done.json"
    sample.slash_prompt_invocations = (
        SlashPromptInvocation(
            name="review",
            raw_line="/review harnessbridge/cli.py",
            args=("harnessbridge/cli.py",),
            source_path=Path("/repo/.harnessbridge/prompts/review.md"),
        ),
    )
    sample.command_display = "codex exec 'wrapped prompt'"
    sample.resolved_value_sources = {
        "harness": {
            "origin": "command",
            "path": "/repo/.harnessbridge/prompts/review.md",
            "section": "/review",
        },
        "model": {"origin": "cli", "path": None, "section": None},
    }
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(app, ["--verbosity", "verbose", "prompt", "fix tests"])

    assert result.exit_code == 0
    assert "Config root: /repo/.harnessbridge" in result.stdout
    assert "Template: /repo/.harnessbridge/templates/review.md" in result.stdout
    assert "Done file: /repo/.harnessbridge/done.json" in result.stdout
    assert "Slash prompts: 1 (/review)" in result.stdout
    assert "Command: codex exec 'wrapped prompt'" in result.stdout
    assert "Value sources:" in result.stdout


def test_show_events_forces_event_collection(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(app, ["--show-events", "prompt", "fix tests"])

    assert result.exit_code == 0
    assert captured["collect_events"] is True


def test_human_output_renders_usage_without_collect_usage_flag(
    monkeypatch,
) -> None:
    captured: dict[str, object] = {}
    sample = _sample_result()
    sample.usage = TokenUsage(
        input_tokens=177,
        output_tokens=47,
        cache_read_tokens=4736,
        total_tokens=4960,
    )
    sample.usage_source = "turn_end"

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return sample

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(app, ["--harness", "pi", "prompt", "run pytest"])

    assert result.exit_code == 0
    assert "collect_usage" not in captured
    assert "Usage:" not in result.stdout
    assert (
        "token usage: total=4,960 input=177 (+4,736 cached) output=47" in result.stdout
    )


def test_usage_json_output_includes_usage_payload_without_flag(monkeypatch) -> None:
    sample = _sample_result()
    sample.usage = TokenUsage(
        input_tokens=177,
        output_tokens=47,
        cache_read_tokens=4736,
        total_tokens=4960,
    )
    sample.usage_source = "turn_end"
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(
        app,
        ["--harness", "pi", "--output", "json", "prompt", "run pytest"],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["usage"]["total_tokens"] == 4960
    assert payload["usage_source"] == "turn_end"


def test_output_raw_can_hide_stdout(monkeypatch) -> None:
    sample = _sample_result()
    sample.stdout = "raw stdout\n"
    sample.stderr = "raw stderr\n"
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(
        app,
        ["--output", "raw", "--hide-stdout", "prompt", "fix tests"],
    )

    assert result.exit_code == 0
    assert result.stdout == ""
    assert result.stderr == "raw stderr\n"


def test_output_raw_prints_captured_streams(monkeypatch) -> None:
    sample = _sample_result()
    sample.stdout = "raw stdout\n"
    sample.stderr = "raw stderr\n"
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(app, ["--output", "raw", "prompt", "fix tests"])

    assert result.exit_code == 0
    assert result.stdout == "raw stdout\n"
    assert result.stderr == "raw stderr\n"


def test_output_final_message_prefers_final_message(monkeypatch) -> None:
    sample = _sample_result()
    sample.final_message = "final answer\n"
    sample.stdout = "fallback stdout\n"
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(app, ["--output", "final-message", "prompt", "fix tests"])

    assert result.exit_code == 0
    assert result.stdout == "final answer\n"


def test_output_shell_command_prints_extracted_command(monkeypatch) -> None:
    sample = _sample_result()
    sample.final_message = "```bash\necho hi\n```"
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(app, ["pi", "run", "--output", "shell-command", "fix tests"])

    assert result.exit_code == 0
    assert result.stdout == "echo hi\n"


def test_output_shell_command_rejects_failed_run(monkeypatch) -> None:
    sample = _sample_result()
    sample.status = RunStatus.FAILED
    sample.final_message = "```bash\necho hi\n```"
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(app, ["pi", "run", "--output", "shell-command", "fix tests"])

    assert result.exit_code == 1
    assert "Cannot extract shell command from failed run." in result.stderr


def test_run_output_command_confirms_and_executes(monkeypatch) -> None:
    sample = _sample_result()
    sample.final_message = "```bash\necho hi\n```"
    calls: list[list[str]] = []

    class Completed:
        returncode = 7

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)
    monkeypatch.setattr(
        f"{_CLI_MOD}.subprocess.run",
        lambda command, check: calls.append(command) or Completed(),
    )

    result = runner.invoke(
        app,
        ["pi", "run", "--run-output-command", "fix tests"],
        input="y\n",
    )

    assert result.exit_code == 7
    assert calls == [["sh", "-c", "echo hi"]]
    assert "Command:" in result.stderr
    assert "echo hi" in result.stderr


def test_run_output_command_decline_does_not_execute(monkeypatch) -> None:
    sample = _sample_result()
    sample.final_message = "```bash\necho hi\n```"
    calls: list[list[str]] = []
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)
    monkeypatch.setattr(
        f"{_CLI_MOD}.subprocess.run",
        lambda command, check: calls.append(command),
    )

    result = runner.invoke(
        app,
        ["pi", "run", "--run-output-command", "fix tests"],
        input="\n",
    )

    assert result.exit_code == 1
    assert calls == []
    assert "Command execution declined." in result.stderr


def test_run_output_command_yes_skips_confirmation(monkeypatch) -> None:
    sample = _sample_result()
    sample.final_message = "```bash\necho hi\n```"
    calls: list[list[str]] = []

    class Completed:
        returncode = 0

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)
    monkeypatch.setattr(
        f"{_CLI_MOD}.subprocess.run",
        lambda command, check: calls.append(command) or Completed(),
    )

    result = runner.invoke(
        app,
        ["pi", "run", "--run-output-command", "--yes", "fix tests"],
    )

    assert result.exit_code == 0
    assert calls == [["sh", "-c", "echo hi"]]
    assert "Execute?" not in result.stderr


def test_run_output_command_does_not_execute_failed_run(monkeypatch) -> None:
    sample = _sample_result()
    sample.status = RunStatus.FAILED
    sample.final_message = "```bash\necho hi\n```"
    calls: list[list[str]] = []
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)
    monkeypatch.setattr(
        f"{_CLI_MOD}.subprocess.run",
        lambda command, check: calls.append(command),
    )

    result = runner.invoke(
        app,
        ["pi", "run", "--run-output-command", "--yes", "fix tests"],
    )

    assert result.exit_code == 1
    assert calls == []
    assert "Cannot extract shell command from failed run." in result.stderr


def test_output_markdown_emits_structured_report(monkeypatch) -> None:
    sample = _sample_result()
    sample.final_message = "final answer\n"
    sample.event_count = 1
    sample.output_preview = "final answer"
    sample.events = [
        type(
            "Event",
            (),
            {
                "timestamp": datetime(2026, 4, 16, tzinfo=timezone.utc),
                "source": "event",
                "raw_line": '{"type":"turn.completed"}\n',
                "event": {"type": "turn.completed", "message": "done"},
            },
        )()
    ]
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(
        app,
        ["--output", "markdown", "--verbosity", "verbose", "prompt", "fix tests"],
    )

    assert result.exit_code == 0
    assert "# SUCCESS  codex" in result.stdout
    assert "## Run details" in result.stdout
    assert "- **Completion:** process_exit" in result.stdout
    assert "- **Prompt preview:** fix tests" in result.stdout
    assert "- **Response preview:** final answer" in result.stdout
    assert "## Event summary" in result.stdout
    assert "## Final output" in result.stdout
    assert "final answer" in result.stdout


def test_output_quiet_suppresses_result_text(monkeypatch) -> None:
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: _sample_result())

    result = runner.invoke(app, ["--output", "quiet", "prompt", "fix tests"])

    assert result.exit_code == 0
    assert result.stdout == ""
    assert result.stderr == ""


def test_result_file_writes_normalized_json(monkeypatch, tmp_path) -> None:
    result_file = tmp_path / "result.json"
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: _sample_result())

    result = runner.invoke(
        app,
        ["--result-file", str(result_file), "prompt", "fix tests"],
    )

    assert result.exit_code == 0
    payload = json.loads(result_file.read_text(encoding="utf-8"))
    assert payload["status"] == "succeeded"
    assert f"result file: {result_file}" in result.stdout


def test_save_final_message_writes_best_text(monkeypatch, tmp_path) -> None:
    message_path = tmp_path / "final.txt"
    sample = _sample_result()
    sample.final_message = "final answer"
    sample.stdout = "fallback"
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(
        app,
        ["--save-final-message", str(message_path), "prompt", "fix tests"],
    )

    assert result.exit_code == 0
    assert message_path.read_text(encoding="utf-8") == "final answer\n"
    assert f"final message file: {message_path}" in result.stdout


def test_markdown_report_writes_summary(monkeypatch, tmp_path) -> None:
    report_path = tmp_path / "report.md"
    sample = _sample_result()
    sample.final_message = "final answer"
    sample.session_id = "ses_123"
    sample.session_title = "rtd:12345678: fix tests"
    sample.provider_metadata = {"provider": "opencode", "disable_autocompact": True}
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: sample)

    result = runner.invoke(
        app,
        ["--markdown-report", str(report_path), "prompt", "fix tests"],
    )

    assert result.exit_code == 0
    report = report_path.read_text(encoding="utf-8")
    assert "# harnessbridge report" in report
    assert "- Headline: SUCCEEDED  codex" in report
    assert "- Status: succeeded" in report
    assert "- Stop: completed normally" in report
    assert "- Session id: ses_123" in report
    assert "## Final output" in report
    assert "final answer" in report
    assert f"markdown report: {report_path}" in result.stdout


def test_artifact_dir_writes_one_shot_bundle(monkeypatch, tmp_path) -> None:
    bundle_dir = tmp_path / "bundle"
    captured: dict[str, object] = {}
    sample = _sample_result()
    sample.final_message = "final answer\n"

    monkeypatch.setattr(
        f"{_CLI_MOD}.build_preview",
        lambda **kwargs: _sample_preview(),
    )

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        sample.stdout_transcript_path = kwargs["stdout_transcript_path"]
        sample.stderr_transcript_path = kwargs["stderr_transcript_path"]
        sample.event_transcript_path = kwargs["event_transcript_path"]
        return sample

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(
        app,
        ["--artifact-dir", str(bundle_dir), "prompt", "fix tests"],
    )

    assert result.exit_code == 0
    assert captured["stdout_transcript_path"] == str(bundle_dir / "stdout.log")
    assert captured["stderr_transcript_path"] == str(bundle_dir / "stderr.log")
    assert captured["event_transcript_path"] == str(bundle_dir / "events.jsonl")
    assert (bundle_dir / "prompt.txt").exists()
    assert (bundle_dir / "preview.json").exists()
    assert (bundle_dir / "result.json").exists()
    assert (bundle_dir / "final-message.txt").exists()
    assert (bundle_dir / "report.md").exists()
    assert f"prompt file: {bundle_dir / 'prompt.txt'}" in result.stdout
    assert f"preview file: {bundle_dir / 'preview.json'}" in result.stdout


def test_doctor_checks_transcript_destinations(monkeypatch, tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body=f"""
        [harness.codex]
        cwd = "{tmp_path}"
        """,
    )
    monkeypatch.setattr(f"{_CLI_MOD}.supported_harnesses", lambda: ("codex",))
    monkeypatch.setattr(f"{_CLI_MOD}.get_harness", lambda name: FakeCLIAdapter(name))

    result = runner.invoke(
        app,
        [
            "--config-file",
            str(config_file),
            "--stdout-transcript",
            str(tmp_path / "missing" / "stdout.log"),
            "doctor",
        ],
    )

    assert result.exit_code == 1
    assert "FAIL stdout_transcript:" in result.stdout


def test_doctor_checks_result_file_destination(monkeypatch, tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body=f"""
        [harness.codex]
        cwd = "{tmp_path}"
        """,
    )
    monkeypatch.setattr(f"{_CLI_MOD}.supported_harnesses", lambda: ("codex",))
    monkeypatch.setattr(f"{_CLI_MOD}.get_harness", lambda name: FakeCLIAdapter(name))

    result = runner.invoke(
        app,
        [
            "--config-file",
            str(config_file),
            "--result-file",
            str(tmp_path / "missing" / "result.json"),
            "doctor",
        ],
    )

    assert result.exit_code == 1
    assert "FAIL result_file:" in result.stdout


def test_rich_output_falls_back_when_dependency_is_missing(monkeypatch) -> None:
    monkeypatch.setattr(
        "harnessbridge.rendering.rich_optional._load_rich",
        lambda: None,
    )
    monkeypatch.setattr(f"{_CLI_MOD}.run_once", lambda **kwargs: _sample_result())

    result = runner.invoke(app, ["--rich", "prompt", "fix tests"])

    assert result.exit_code == 0
    assert "SUCCESS  codex" in result.stdout


def test_live_status_text_formats_context() -> None:
    status = live_status_text(
        activity="event",
        elapsed_seconds=1.5,
        harness="codex",
        model="gpt-5",
        text="working through the plan",
    )

    assert status == "| 1.5s codex/gpt-5 [event] working through the plan"


def test_live_event_text_formats_opencode_session_events() -> None:
    created = live_event_text(
        {
            "type": "session.created",
            "session": {
                "id": "ses_123",
                "title": "rtd:12345678: fix tests",
            },
        }
    )
    compacted = live_event_text({"type": "session.compacted"})

    assert created == "session created rtd:12345678: fix tests (ses_123)"
    assert compacted == "session compacted"


# --- CLI refactor tests ---


def test_root_help_has_no_run_command() -> None:
    result = runner.invoke(app, ["--help"])
    output = result.output
    assert result.exit_code == 0
    assert " run " not in output
    assert "opencode" in output
    assert "copilot" in output
    assert "codex" in output
    assert "pi" in output


def test_root_run_command_removed() -> None:
    result = runner.invoke(app, ["run", "--help"])
    assert result.exit_code != 0


def test_pi_run_help_has_old_run_options() -> None:
    result = runner.invoke(app, ["pi", "run", "--help"])
    output = result.output
    normalized = normalize_cli_output(output)
    assert result.exit_code == 0

    for option in [
        "--model",
        "--variant",
        "--session-mode",
        "--disable-extensions",
        "--title",
        "--cwd",
        "--timeout",
        "--done-file",
        "--prompt-template-file",
        "--thread",
        "--thread-max-chars",
        "--read-root",
        "--write-root",
        "--env",
        "--env-file",
        "--dry-run",
        "--artifact-dir",
        "--transcript-dir",
        "--stdout-transcript",
        "--stderr-transcript",
        "--event-transcript",
        "--result-file",
        "--save-final-message",
        "--markdown-report",
        "--collect-events",
        "--event-filter",
        "--show-events",
        "--hide-stdout",
        "--output",
        "--view",
        "--json",
        "--live",
        "--live-view",
        "--present-live",
        "--live-style",
        "--live-max-steps",
        "--rich",
        "--verbosity",
    ]:
        assert option in normalized
    assert "--collect-usage" not in normalized


def test_pi_run_help_has_short_pi_options() -> None:
    result = runner.invoke(app, ["pi", "run", "--help"])
    output = result.output
    assert result.exit_code == 0

    assert "--provider" in output
    assert "--thinking" in output
    assert "--tool" in output
    assert "--no-tools" in output
    assert "--session-dir" in output
    assert "--continue" in output
    assert "--resume" in output
    assert "--offline" in output
    assert "--no-extensions" in output
    assert "-ne" in output

    assert "--pi-provider" not in output
    assert "--pi-thinking" not in output
    assert "--pi-tool" not in output


def test_pi_run_forwards_generic_and_pi_options(monkeypatch, tmp_path) -> None:
    captured: dict[str, object] = {}

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)
    result = runner.invoke(
        app,
        [
            "pi",
            "run",
            "--model",
            "gpt-5-mini",
            "--variant",
            "high",
            "--provider",
            "openai",
            "--thinking",
            "high",
            "--thread",
            str(tmp_path / "pi-thread.md"),
            "--thread-max-chars",
            "123",
            "--artifact-dir",
            str(tmp_path / "artifacts"),
            "--disable-extensions",
            "Fix tests",
        ],
    )

    assert result.exit_code == 0
    assert captured["harness"] == "pi"
    assert captured["model"] == "gpt-5-mini"
    assert captured["variant"] == "high"
    assert "collect_usage" not in captured
    assert captured["disable_extensions"] is True
    assert captured["pi_provider"] == "openai"
    assert captured["pi_thinking"] == "high"
    assert captured["thread_file"] == str(tmp_path / "pi-thread.md")
    assert captured["thread_max_chars"] == 123


def test_opencode_run_forwards_thread_options(monkeypatch, tmp_path) -> None:
    captured: dict[str, object] = {}

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)
    result = runner.invoke(
        app,
        [
            "opencode",
            "run",
            "--thread",
            str(tmp_path / "opencode-thread.md"),
            "--thread-max-chars",
            "321",
            "Fix tests",
        ],
    )

    assert result.exit_code == 0
    assert captured["harness"] == "opencode"
    assert captured["thread_file"] == str(tmp_path / "opencode-thread.md")
    assert captured["thread_max_chars"] == 321


def test_codex_run_forwards_config_profile_and_codex_profile(
    monkeypatch, tmp_path
) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        model = "gpt-5"
        """,
    )
    captured: dict[str, object] = {}

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(
        app,
        [
            "--config-file",
            str(config_file),
            "codex",
            "run",
            "--profile",
            "review",
            "--codex-profile",
            "strict",
            "Fix tests",
        ],
    )

    assert result.exit_code == 0
    assert captured["harness"] == "codex"
    assert captured["config_profile"] == "review"
    assert captured["codex_profile"] == "strict"


def test_code_run_forwards_config_profile_and_code_profile(
    monkeypatch, tmp_path
) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="code",
        profile="review",
        profile_body="""
        [harness.code]
        model = "gpt-5"
        """,
    )
    captured: dict[str, object] = {}

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(
        app,
        [
            "--config-file",
            str(config_file),
            "code",
            "run",
            "--profile",
            "review",
            "--code-profile",
            "strict",
            "Fix tests",
        ],
    )

    assert result.exit_code == 0
    assert captured["harness"] == "code"
    assert captured["config_profile"] == "review"
    assert captured["codex_profile"] == "strict"


def test_custom_run_forwards_config_profile_and_custom_profile(
    monkeypatch, tmp_path
) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="custom",
        profile="review",
        profile_body="""
        [harness.custom]

        [harness.custom.profiles.local]
        command = "my-agent"
        args = ["run"]
        prompt_arg = "--prompt"
        """,
    )
    captured: dict[str, object] = {}

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(
        app,
        [
            "--config-file",
            str(config_file),
            "custom",
            "run",
            "--profile",
            "review",
            "--custom-profile",
            "local",
            "Fix tests",
        ],
    )

    assert result.exit_code == 0
    assert captured["harness"] == "custom"
    assert captured["config_profile"] == "review"
    assert captured["custom_profile"] == "local"


def test_provider_run_reads_prompt_from_stdin(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(app, ["pi", "run"], input="Fix tests from stdin")

    assert result.exit_code == 0
    assert captured["harness"] == "pi"
    assert captured["prompt"] == "Fix tests from stdin"


def test_provider_wrapper_sets_harness(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_once(**kwargs):
        captured["harness"] = kwargs.get("harness")
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)
    result = runner.invoke(app, ["opencode", "run", "Fix tests"])
    assert result.exit_code == 0
    assert captured["harness"] == "opencode"


def test_prompt_command_forwards_codex_options_for_code_harness(monkeypatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_once(**kwargs):
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr(f"{_CLI_MOD}.run_once", fake_run_once)

    result = runner.invoke(
        app,
        [
            "--harness",
            "code",
            "--codex-sandbox",
            "workspace-write",
            "prompt",
            "fix tests",
        ],
    )

    assert result.exit_code == 0
    assert captured["harness"] == "code"
    assert captured["codex_sandbox"] == "workspace-write"


def test_cli_root_module_does_not_import_legacy_run_command() -> None:
    import harnessbridge.runtime._internal_cli_root as cli_root_module

    assert "run_command" not in cli_root_module.__dict__


def test_opencode_run_uses_short_options_not_prefixed() -> None:
    result = runner.invoke(app, ["opencode", "run", "--help"])
    output = result.output

    assert "--disable-autocompact" in output
    assert "--opencode-disable-autocompact" not in output
    assert "--artifact-dir" in output


def test_copilot_run_uses_short_options_not_prefixed() -> None:
    result = runner.invoke(app, ["copilot", "run", "--help"])
    output = result.output

    assert "--permission-preset" in output
    assert "--copilot-permission-preset" not in output
    assert "--artifact-dir" in output


def test_codex_run_help_omits_removed_session_flags() -> None:
    result = runner.invoke(app, ["codex", "run", "--help"])
    output = result.output

    assert "--session-mode" in output
    assert "--codex-profile" in output
    assert "--ephemeral" not in output
    assert "--codex-ephemeral" not in output


def test_code_run_help_uses_code_profile_option() -> None:
    result = runner.invoke(app, ["code", "run", "--help"])
    output = result.output

    assert "--code-profile" in output
    assert "--codex-profile" not in output
    assert "--session-mode" in output


def test_custom_run_uses_custom_profile_option_name() -> None:
    result = runner.invoke(app, ["custom", "run", "--help"])
    output = result.output

    assert "--custom-profile" in output


def test_provider_run_help_includes_dry_run() -> None:
    for provider in ["pi", "code", "codex", "copilot", "opencode"]:
        result = runner.invoke(app, [provider, "run", "--help"])
        assert result.exit_code == 0
        assert "--dry-run" in normalize_cli_output(result.output)


def test_provider_run_dry_run_does_not_launch_subprocess() -> None:
    result = runner.invoke(app, ["pi", "run", "--dry-run", "Fix tests"])
    assert result.exit_code == 0
    assert "DRY RUN  pi" in result.stdout
    assert "prompt:\nFix tests" in result.stdout


def test_provider_run_dry_run_json_payload() -> None:
    previous = os.environ.get("BASE_ENV")
    os.environ["BASE_ENV"] = "base"
    try:
        result = runner.invoke(
            app,
            [
                "--output",
                "json",
                "opencode",
                "run",
                "--dry-run",
                "--env",
                "FROM_CLI=cli",
                "--disable-prune",
                "Fix tests",
            ],
        )
    finally:
        if previous is None:
            os.environ.pop("BASE_ENV", None)
        else:
            os.environ["BASE_ENV"] = previous

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["kind"] == "dry_run"
    assert payload["summary"]["harness"] == "opencode"
    assert payload["command"]["argv"]
    assert payload["environment"]["sources"]["runtime_env"]["FROM_CLI"] == "cli"
    assert payload["environment"]["overlay"]["FROM_CLI"] == "cli"
    assert payload["environment"]["effective"]["FROM_CLI"] == "cli"
    assert payload["environment"]["effective"]["BASE_ENV"] == "base"
    assert payload["prompt"]["original_text"] == "Fix tests"
    assert payload["prompt"]["final_text"] == "Fix tests"


def test_provider_run_dry_run_json_includes_selected_profile(tmp_path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        model = "gpt-5"
        """,
    )

    result = runner.invoke(
        app,
        [
            "--config-file",
            str(config_file),
            "--output",
            "json",
            "codex",
            "run",
            "--dry-run",
            "Fix tests",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["config"]["selected_profile"] == "review"
    assert payload["config"]["discovered_config_files"] == [
        str(config_file.resolve()),
        str((tmp_path / "profiles" / "review.toml").resolve()),
    ]


def test_provider_run_dry_run_human_summarizes_effective_environment() -> None:
    previous = os.environ.get("BASE_ENV")
    os.environ["BASE_ENV"] = "base"
    try:
        result = runner.invoke(
            app,
            [
                "opencode",
                "run",
                "--dry-run",
                "--env",
                "FROM_CLI=cli",
                "Fix tests",
            ],
        )
    finally:
        if previous is None:
            os.environ.pop("BASE_ENV", None)
        else:
            os.environ["BASE_ENV"] = previous

    assert result.exit_code == 0
    assert "environment overlay:\nFROM_CLI=cli" in result.stdout
    assert "effective environment:\n" in result.stdout
    assert "variables, " in result.stdout
    assert "BASE_ENV=base" not in result.stdout


def test_provider_run_dry_run_verbose_includes_effective_environment() -> None:
    previous = os.environ.get("BASE_ENV")
    os.environ["BASE_ENV"] = "base"
    try:
        result = runner.invoke(
            app,
            [
                "opencode",
                "run",
                "--verbosity",
                "verbose",
                "--dry-run",
                "Fix tests",
            ],
        )
    finally:
        if previous is None:
            os.environ.pop("BASE_ENV", None)
        else:
            os.environ["BASE_ENV"] = previous

    assert result.exit_code == 0
    assert "prompt:\nFix tests" in result.stdout
    assert "effective environment:" in result.stdout
    assert "BASE_ENV=base" in result.stdout


def test_pi_run_dry_run_includes_provider_flags() -> None:
    result = runner.invoke(
        app,
        [
            "--output",
            "json",
            "pi",
            "run",
            "--dry-run",
            "--provider",
            "openai",
            "--thinking",
            "high",
            "--tool",
            "bash",
            "Fix tests",
        ],
    )
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    argv = payload["command"]["argv"]
    assert payload["summary"]["harness"] == "pi"
    assert "--provider" in argv
    assert "openai" in argv
    assert "--thinking" in argv
    assert "high" in argv
    assert "--tools" in argv
    assert "bash" in argv


def test_pi_run_dry_run_with_configured_session_dir_does_not_require_session_flag(
    tmp_path,
) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="pi",
        profile="readonly",
        profile_body="""
        [harness.pi]
        session_dir = "/tmp/pi-sessions"
        """,
    )

    result = runner.invoke(
        app,
        [
            "--config-file",
            str(config_file),
            "--output",
            "json",
            "pi",
            "run",
            "--dry-run",
            "Fix tests",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    argv = payload["command"]["argv"]
    assert payload["summary"]["session_mode"] == "native"
    assert "--session-dir" in argv
    assert "/tmp/pi-sessions" in argv
    assert "--no-session" not in argv


def test_pi_interactive_help_has_pi_options() -> None:
    result = runner.invoke(app, ["pi", "interactive", "--help"])

    assert result.exit_code == 0
    assert "--provider" in result.output
    assert "--thinking" in result.output
    assert "--tool" in result.output
    assert "--session-dir" in result.output
    assert "--dry-run" in result.output


def test_codex_interactive_dry_run_builds_native_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "harnessbridge.runtime.native_launch.BaseHarness.is_available",
        lambda self: True,
    )
    result = runner.invoke(
        app,
        [
            "--output",
            "json",
            "codex",
            "interactive",
            "--dry-run",
            "--cwd",
            "/repo",
            "Inspect",
        ],
    )
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["kind"] == "native_utility_dry_run"
    assert payload["summary"]["harness"] == "codex"
    assert payload["command"]["argv"][0] == "codex"


def test_opencode_interactive_dry_run_builds_native_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "harnessbridge.runtime.native_launch.BaseHarness.is_available",
        lambda self: True,
    )
    result = runner.invoke(
        app,
        [
            "--output",
            "json",
            "opencode",
            "interactive",
            "--dry-run",
            "--cwd",
            "/repo",
            "Inspect",
        ],
    )
    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["kind"] == "native_utility_dry_run"
    assert payload["summary"]["harness"] == "opencode"
    assert payload["command"]["argv"][0] == "opencode"


def test_pi_list_models_help_has_search_and_provider_options() -> None:
    result = runner.invoke(app, ["pi", "list-models", "--help"])

    assert result.exit_code == 0
    assert "--provider" in result.output
    assert "--dry-run" in result.output


def test_pi_install_help_has_source_local_and_dry_run() -> None:
    result = runner.invoke(app, ["pi", "install", "--help"])

    assert result.exit_code == 0
    assert "SOURCE" in result.output or "source" in result.output.lower()
    assert "--local" in result.output
    assert "-l" in result.output
    assert "--dry-run" in result.output
    assert "--provider" not in result.output
    assert "--thinking" not in result.output
    assert "--tool" not in result.output
    assert "--session-dir" not in result.output
    assert "--model" not in result.output


def test_pi_interactive_dry_run_builds_native_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "harnessbridge_pi.harness.PiHarness.is_available",
        lambda self: True,
    )

    result = runner.invoke(
        app,
        [
            "--output",
            "json",
            "pi",
            "interactive",
            "--dry-run",
            "Read package.json",
            "What dependencies do we have?",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["kind"] == "pi_utility_dry_run"
    assert payload["command"]["argv"] == [
        "pi",
        "Read package.json",
        "What dependencies do we have?",
    ]
    assert "-p" not in payload["command"]["argv"]
    assert "--mode" not in payload["command"]["argv"]


def test_pi_interactive_default_does_not_emit_no_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "harnessbridge_pi.harness.PiHarness.is_available",
        lambda self: True,
    )

    result = runner.invoke(
        app,
        ["--output", "json", "pi", "interactive", "--dry-run", "/login"],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["command"]["argv"] == ["pi", "/login"]
    assert "--no-session" not in payload["command"]["argv"]


def test_pi_interactive_rejects_removed_no_session_option(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "harnessbridge_pi.harness.PiHarness.is_available",
        lambda self: True,
    )

    result = runner.invoke(
        app,
        [
            "pi",
            "interactive",
            "--no-session",
            "throwaway",
        ],
    )

    assert result.exit_code != 0
    assert "No such option" in result.output


def test_pi_list_models_dry_run_builds_search_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "harnessbridge_pi.harness.PiHarness.is_available",
        lambda self: True,
    )

    result = runner.invoke(
        app,
        ["--output", "json", "pi", "list-models", "--dry-run", "gpt"],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["command"]["argv"] == ["pi", "--list-models", "gpt"]


def test_pi_install_dry_run_builds_install_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "harnessbridge_pi.harness.PiHarness.is_available",
        lambda self: True,
    )

    result = runner.invoke(
        app,
        [
            "--output",
            "json",
            "pi",
            "install",
            "--dry-run",
            "npm:@thesethrose/pi-zai-provider",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["kind"] == "pi_utility_dry_run"
    assert payload["summary"] == {"harness": "pi", "utility": "install"}
    assert payload["command"]["argv"] == [
        "pi",
        "install",
        "npm:@thesethrose/pi-zai-provider",
    ]


def test_pi_install_local_dry_run_builds_project_local_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "harnessbridge_pi.harness.PiHarness.is_available",
        lambda self: True,
    )

    result = runner.invoke(
        app,
        [
            "--output",
            "json",
            "pi",
            "install",
            "--dry-run",
            "--local",
            "npm:@foo/bar",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["command"]["argv"] == [
        "pi",
        "install",
        "npm:@foo/bar",
        "-l",
    ]


def test_pi_interactive_runs_with_inherited_stdio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def fake_run(argv, *, cwd=None, env=None, check=False):
        del check
        captured["argv"] = argv
        captured["cwd"] = cwd
        captured["env"] = env
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(
        "harnessbridge_pi.harness.PiHarness.is_available",
        lambda self: True,
    )
    monkeypatch.setattr("harnessbridge_pi.utility.subprocess.run", fake_run)

    result = runner.invoke(app, ["pi", "interactive", "/login"])

    assert result.exit_code == 0
    assert captured["argv"] == ["pi", "/login"]


def test_pi_install_runs_with_inherited_stdio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def fake_run(argv, *, cwd=None, env=None, check=False):
        del check
        captured["argv"] = argv
        captured["cwd"] = cwd
        captured["env"] = env
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setattr(
        "harnessbridge_pi.harness.PiHarness.is_available",
        lambda self: True,
    )
    monkeypatch.setattr("harnessbridge_pi.utility.subprocess.run", fake_run)

    result = runner.invoke(app, ["pi", "install", "npm:@foo/bar"])

    assert result.exit_code == 0
    assert captured["argv"] == ["pi", "install", "npm:@foo/bar"]


def test_pi_install_dry_run_targets_active_harness_config_dir(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(
        "harnessbridge_pi.harness.PiHarness.is_available",
        lambda self: True,
    )
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="pi",
        profile="readonly",
        profile_body="""
        [harness.pi]
        timeout = 300
        """,
    )

    result = runner.invoke(
        app,
        [
            "--config-file",
            str(config_file),
            "--output",
            "json",
            "pi",
            "install",
            "--dry-run",
            "npm:@foo/bar",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["environment"]["overlay"]["PI_CODING_AGENT_DIR"] == str(
        tmp_path / "harnesses" / "pi"
    )


def test_pi_install_env_can_override_target_dir(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(
        "harnessbridge_pi.harness.PiHarness.is_available",
        lambda self: True,
    )
    custom_dir = tmp_path / "custom-pi-agent"

    result = runner.invoke(
        app,
        [
            "--output",
            "json",
            "pi",
            "install",
            "--dry-run",
            "--env",
            f"PI_CODING_AGENT_DIR={custom_dir}",
            "npm:@foo/bar",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["environment"]["overlay"]["PI_CODING_AGENT_DIR"] == str(custom_dir)
    assert payload["environment"]["effective"]["PI_CODING_AGENT_DIR"] == str(custom_dir)


def test_build_dry_run_payload_environment_precedence(monkeypatch) -> None:
    class EnvHarness(FakeCLIAdapter):
        def __init__(self) -> None:
            super().__init__("envtest")
            self.executable = "envtest"

        def config_env(self, *, primary_config_root: Path | None) -> dict[str, str]:
            del primary_config_root
            return {"SHARED": "harness", "HARNESS_ONLY": "1"}

        def runtime_env(self, *, extensions=None) -> dict[str, str]:
            del extensions
            return {"SHARED": "provider", "PROVIDER_ONLY": "1"}

        def build_command(self, prompt: str, **kwargs) -> list[str]:
            del kwargs
            return ["envtest", prompt]

    env_harness = EnvHarness()
    from harnessbridge.plugins.contracts import PLUGIN_API_VERSION, ProviderPlugin

    plugin = ProviderPlugin(PLUGIN_API_VERSION, "envtest", lambda: env_harness)
    monkeypatch.setattr("harnessbridge.config.resolver.get_plugin", lambda name: plugin)
    get_harness_path = "harnessbridge.runtime._internal_supervisor.get_harness"
    monkeypatch.setattr(get_harness_path, lambda name: env_harness)
    prepared = prepare_run(
        prompt="x",
        harness="envtest",
        env={"SHARED": "runtime", "RUNTIME_ONLY": "1"},
    )
    payload = build_dry_run_payload(
        prepared,
        original_prompt="x",
        inherited_env={"SHARED": "inherited", "INHERITED_ONLY": "1"},
    )
    assert payload["environment"]["overlay"]["SHARED"] == "runtime"
    assert payload["environment"]["effective"]["SHARED"] == "runtime"
    assert payload["environment"]["effective"]["INHERITED_ONLY"] == "1"


def test_dry_run_rejects_jsonl_output() -> None:
    result = runner.invoke(
        app,
        ["--output", "jsonl", "opencode", "run", "--dry-run", "Fix tests"],
    )
    assert result.exit_code != 0
    combined = f"{result.stdout}\n{result.stderr}"
    assert "--dry-run cannot be combined" in combined


def test_dry_run_json_defaults_to_structured_transport_for_builtins(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class AvailableCodexHarness(CodexHarness):
        def is_available(self) -> bool:
            return True

    class AvailableCodeHarness(CodeHarness):
        def is_available(self) -> bool:
            return True

    class AvailablePiHarness(PiHarness):
        def is_available(self) -> bool:
            return True

    class AvailableOpenCodeHarness(OpenCodeHarness):
        def is_available(self) -> bool:
            return True

    class AvailableCopilotHarness(CopilotHarness):
        def is_available(self) -> bool:
            return True

    harnesses = {
        "pi": AvailablePiHarness(),
        "code": AvailableCodeHarness(),
        "codex": AvailableCodexHarness(),
        "opencode": AvailableOpenCodeHarness(),
        "copilot": AvailableCopilotHarness(),
    }
    monkeypatch.setattr(
        "harnessbridge.runtime._internal_supervisor.get_harness",
        lambda name: harnesses[name],
    )

    pi_result = runner.invoke(
        app,
        ["--output", "json", "pi", "run", "--dry-run", "Fix tests"],
    )
    code_result = runner.invoke(
        app,
        ["--output", "json", "code", "run", "--dry-run", "Fix tests"],
    )
    codex_result = runner.invoke(
        app,
        ["--output", "json", "codex", "run", "--dry-run", "Fix tests"],
    )
    opencode_result = runner.invoke(
        app,
        ["--output", "json", "opencode", "run", "--dry-run", "Fix tests"],
    )
    copilot_result = runner.invoke(
        app,
        ["--output", "json", "copilot", "run", "--dry-run", "Fix tests"],
    )

    assert pi_result.exit_code == 0, pi_result.output
    assert code_result.exit_code == 0, code_result.output
    assert codex_result.exit_code == 0, codex_result.output
    assert opencode_result.exit_code == 0, opencode_result.output
    assert copilot_result.exit_code == 0, copilot_result.output

    assert "--mode json" in json.loads(pi_result.output)["command"]["display"]
    assert "--json" in json.loads(code_result.output)["command"]["display"]
    assert "--json" in json.loads(codex_result.output)["command"]["display"]
    assert "--format json" in json.loads(opencode_result.output)["command"]["display"]
    assert (
        "--output-format json"
        in json.loads(copilot_result.output)["command"]["display"]
    )


def test_pi_dry_run_json_includes_thread_metadata_without_creating_file(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        "harnessbridge.runtime._internal_supervisor.get_harness",
        lambda name: FakeCLIAdapter("pi"),
    )
    thread_file = tmp_path / "work.md"

    result = runner.invoke(
        app,
        [
            "--output",
            "json",
            "pi",
            "run",
            "--dry-run",
            "--thread",
            str(thread_file),
            "hi",
        ],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["thread"] == {
        "file": str(thread_file.resolve()),
        "exists": False,
        "original_chars": 0,
        "included_chars": 0,
        "truncated": False,
    }
    assert not thread_file.exists()


def test_dry_run_human_shows_thread_summary(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        "harnessbridge.runtime._internal_supervisor.get_harness",
        lambda name: FakeCLIAdapter("pi"),
    )
    thread_file = tmp_path / "work.md"
    thread_file.write_text("abcdef", encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "pi",
            "run",
            "--dry-run",
            "--thread",
            str(thread_file),
            "--thread-max-chars",
            "4",
            "hi",
        ],
    )

    assert result.exit_code == 0, result.output
    assert (
        f"Thread: {thread_file.resolve()} (loaded 4 chars), truncated" in result.output
    )


def test_dry_run_rejects_shell_command_output() -> None:
    result = runner.invoke(
        app,
        ["--output", "shell-command", "opencode", "run", "--dry-run", "Fix tests"],
    )
    assert result.exit_code != 0
    combined = f"{result.stdout}\n{result.stderr}"
    assert "--dry-run cannot be combined" in combined


def test_dry_run_rejects_run_output_command() -> None:
    result = runner.invoke(
        app,
        ["opencode", "run", "--dry-run", "--run-output-command", "Fix tests"],
    )
    assert result.exit_code != 0
    combined = f"{result.stdout}\n{result.stderr}"
    assert "--dry-run cannot be combined with --run-output-command" in combined


def test_config_example_includes_provider_sections() -> None:
    result = runner.invoke(app, ["config", "example"])
    output = result.output

    assert 'default_harness = "pi"' in output
    assert "[default_profile]" in output
    assert 'codex = "review"' in output
    assert "[harness.opencode]" not in output


def test_sessions_path_reports_harnessbridge_paths_in_json(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "--json",
            "sessions",
            "path",
        ],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    home = (tmp_path / "global-config").resolve()
    assert payload["home"] == str(home)
    assert payload["sessions"] == str(home / "sessions")
    assert payload["runs"] == str(home / "sessions" / "runs")
    assert payload["index"] == str(home / "sessions" / "index.jsonl")


def test_config_show_json_includes_session_ledger_settings(tmp_path: Path) -> None:
    config_file = _write_cli_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        model = "gpt-5"
        """,
    )
    config_file.write_text(
        config_file.read_text(encoding="utf-8")
        + "\n[session_ledger]\nstore_prompts = false\n",
        encoding="utf-8",
    )

    result = runner.invoke(
        app,
        ["--json", "--config-file", str(config_file), "config", "show"],
    )

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["session_ledger"] == {
        "enabled": True,
        "store_prompts": False,
        "store_assistant_text": True,
    }
