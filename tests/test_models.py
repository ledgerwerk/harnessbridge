from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

import harnessbridge
from harnessbridge import HarnessClient, Runner
from harnessbridge.errors import HarnessError, LaunchError
from harnessbridge.models import (
    AssistantFrame,
    HarnessbridgeSessionRef,
    HarnessCapabilities,
    PreviewResult,
    RunEvent,
    RunResult,
    RunStatus,
    RunStreamItem,
    SessionCleanup,
    TokenCost,
    TokenUsage,
)
from harnessbridge.requests import (
    ExtensionPolicy,
    HarnessRunSpec,
    RunRequest,
    runtime_kwargs_from_spec,
)
from harnessbridge.slash_prompts import SlashPromptInvocation


def _install_fake_provider(monkeypatch, apply_spec=None) -> None:
    def fake_apply_spec(spec, provider_options) -> None:
        if apply_spec is not None:
            apply_spec(spec, provider_options)

    plugin = SimpleNamespace(config=SimpleNamespace(apply_spec=fake_apply_spec))
    monkeypatch.setattr(
        "harnessbridge.plugins.registry.get_plugin",
        lambda name: plugin,
    )


EXPECTED_RUN_RESULT_KEYS = [
    "harness",
    "status",
    "prompt",
    "cwd",
    "command",
    "returncode",
    "pid",
    "started_at",
    "finished_at",
    "duration_seconds",
    "completion_method",
    "stdout",
    "stderr",
    "done_file",
    "final_message",
    "session_id",
    "session_title",
    "session_cleanup",
    "provider_metadata",
    "metadata",
    "terminal_event",
    "assistant_frames",
    "usage",
    "usage_raw",
    "usage_source",
    "events",
    "event_count",
    "stdout_bytes",
    "stderr_bytes",
    "runtime_warnings",
    "stdout_truncated",
    "stderr_truncated",
    "capture_strategy",
    "structured_output",
    "resolved_model",
    "resolved_agent_name",
    "resolved_variant",
    "resolved_session_mode",
    "resolved_prompt_template_file",
    "resolved_config_files",
    "resolved_primary_config_root",
    "resolved_value_sources",
    "prompt_hash",
    "prompt_preview",
    "output_preview",
    "prompt_after_template",
    "prompt_after_slash_prompt_expansion",
    "slash_prompt_invocations",
    "command_display",
    "env_keys_applied",
    "final_message_path_used",
    "stdout_transcript_path",
    "stderr_transcript_path",
    "event_transcript_path",
    "read_roots",
    "write_roots",
    "harnessbridge_session",
]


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
        duration_seconds=1.5,
        completion_method="process_exit",
        stdout="done\n",
        stderr="",
        done_file=None,
    )


def _fully_populated_result() -> RunResult:
    result = _sample_result()
    result.final_message = "done"
    result.session_id = "session-123"
    result.session_title = "Fix tests"
    result.session_cleanup = SessionCleanup(
        requested=True,
        mode="harnessbridge",
        performed=True,
        deleted=False,
        warning="cleanup warning",
    )
    result.provider_metadata = {"provider": "github-copilot", "temperature": 0.2}
    result.metadata = {
        "orchestrator": "agentroom",
        "room_id": "room-123",
        "participant_id": "reviewer",
    }
    result.terminal_event = {"type": "turn.completed", "message": "done"}
    result.assistant_frames = [
        AssistantFrame(
            source_event_type="message_end",
            text="done",
            is_partial=False,
            is_final=True,
            timestamp=result.finished_at,
        )
    ]
    result.usage = TokenUsage(
        input_tokens=10,
        output_tokens=3,
        reasoning_tokens=2,
        cache_read_tokens=None,
        cache_write_tokens=1,
        total_tokens=15,
        cost=TokenCost(total=0.125),
    )
    result.usage_raw = {"provider": "codex", "total_tokens": 15}
    result.usage_source = "message_end"
    result.events = [
        RunEvent(
            timestamp=result.finished_at,
            source="event",
            raw_line='{"type":"turn.completed"}\n',
            event={"type": "turn.completed", "message": "done"},
        )
    ]
    result.event_count = 1
    result.stdout_bytes = 5
    result.stderr_bytes = 0
    result.runtime_warnings = ["tail capture"]
    result.stdout_truncated = True
    result.stderr_truncated = False
    result.capture_strategy = "tail"
    result.structured_output = True
    result.resolved_model = "gpt-5"
    result.resolved_agent_name = "review"
    result.resolved_variant = "high"
    result.resolved_session_mode = "native"
    result.resolved_prompt_template_file = "/tmp/project/prompt.md"
    result.resolved_config_files = ["/tmp/project/config.toml"]
    result.resolved_primary_config_root = "/tmp/project"
    result.resolved_value_sources = {"model": {"type": "argument", "value": "gpt-5"}}
    result.prompt_hash = "abc123"
    result.prompt_preview = "fix tests"
    result.output_preview = "done"
    result.prompt_after_template = "Review:\nfix tests"
    result.prompt_after_slash_prompt_expansion = "Review:\nharnessbridge/cli.py\n"
    result.slash_prompt_invocations = (
        SlashPromptInvocation(
            name="review",
            raw_line="/review harnessbridge/cli.py",
            args=("harnessbridge/cli.py",),
            source_path=Path("/tmp/project/.harnessbridge/prompts/review.toml"),
        ),
    )
    result.command_display = "codex exec --model gpt-5 'fix tests'"
    result.env_keys_applied = ["OPENAI_API_KEY"]
    result.final_message_path_used = True
    result.stdout_transcript_path = "/tmp/project/stdout.jsonl"
    result.stderr_transcript_path = "/tmp/project/stderr.jsonl"
    result.event_transcript_path = "/tmp/project/events.jsonl"
    result.read_roots = ["/tmp/project"]
    result.write_roots = ["/tmp/project"]
    result.harnessbridge_session = HarnessbridgeSessionRef(
        id="hb_20260416T000000Z_abc123",
        path="/tmp/project/.harnessbridge/sessions/runs/2026/04/16/hb_20260416T000000Z_abc123.jsonl",
        index_path="/tmp/project/.harnessbridge/sessions/index.jsonl",
    )
    return result


def _sample_preview(*, prompt: str, **kwargs: object) -> PreviewResult:
    harness_name = str(kwargs.get("harness") or "codex")
    resolved_model = kwargs.get("model")
    resolved_variant = kwargs.get("variant")
    resolved_session_mode = kwargs.get("session_mode")
    timeout = kwargs.get("timeout")
    final_prompt = f"{prompt}\n\ntimeout={timeout}"
    command_display = f"fake-agent --harness {harness_name} --prompt {prompt!r}"

    return PreviewResult(
        harness_name=harness_name,
        resolved_model=resolved_model if isinstance(resolved_model, str) else None,
        resolved_agent_name=None,
        resolved_variant=(
            resolved_variant if isinstance(resolved_variant, str) else None
        ),
        resolved_session_mode=(
            resolved_session_mode
            if resolved_session_mode in {"harnessbridge", "native"}
            else "harnessbridge"
        ),
        run_cwd=None,
        resolved_done_file=None,
        resolved_prompt_template_file=None,
        session_title=None,
        structured_output=False,
        final_message_path=None,
        command=["fake-agent", "--harness", harness_name, "--prompt", prompt],
        command_display=command_display,
        discovered_config_files=[],
        primary_config_root=None,
        value_sources={"harness": {"type": "argument", "value": harness_name}},
        harness_config_env={},
        provider_env={},
        env_keys_applied=None,
        provider_settings=None,
        provider_metadata=None,
        harness_capabilities=HarnessCapabilities(
            supports_native_completion=False,
            supports_structured_output=False,
            default_structured_output=False,
            supports_final_message_file=False,
            completion_mode="process_exit",
        ),
        original_prompt=prompt,
        final_prompt=final_prompt,
        prompt_hash="hash",
        prompt_preview=final_prompt,
        original_chars=len(prompt),
        final_chars=len(final_prompt),
        templated=False,
        done_file_suffix_injected=False,
    )


def test_run_result_convenience_properties() -> None:
    result = _sample_result()
    result.status = RunStatus.INTERRUPTED
    result.final_message = None
    result.stdout = None
    result.stderr = "boom\n"
    result.terminal_event = {"type": "turn.failed", "message": "step failed"}

    assert result.ok is False
    assert result.best_text == "step failed"
    assert result.summary_line == "codex  interrupted  1.5s  via process_exit"
    assert result.normalized_terminal_event is not None
    assert result.normalized_terminal_event.name == "turn.failed"
    assert result.normalized_terminal_event.severity == "error"


def test_run_result_serialization_helpers() -> None:
    result = _sample_result()
    result.output_preview = "done"
    result.session_cleanup = SessionCleanup(
        requested=True,
        mode="harnessbridge",
        performed=True,
        deleted=True,
    )

    payload = result.to_dict()
    assert payload["status"] == "succeeded"
    assert payload["output_preview"] == "done"
    assert payload["session_cleanup"] == {
        "requested": True,
        "mode": "harnessbridge",
        "performed": True,
        "deleted": True,
        "warning": None,
    }

    json_payload = json.loads(result.to_json(sort_keys=True))
    assert json_payload["harness"] == "codex"
    assert json_payload["output_preview"] == "done"
    assert json_payload["session_cleanup"]["mode"] == "harnessbridge"


def test_run_result_to_dict_keys_are_stable() -> None:
    payload = _fully_populated_result().to_dict()

    assert list(payload) == EXPECTED_RUN_RESULT_KEYS


def test_public_result_from_dict_round_trip_contract() -> None:
    result = _fully_populated_result()
    payload = result.to_dict()
    restored = harnessbridge.result_from_dict(payload)

    assert restored.to_dict() == payload
    assert restored.status == RunStatus.SUCCEEDED
    assert restored.prompt_preview == result.prompt_preview
    assert restored.output_preview == result.output_preview
    assert restored.resolved_session_mode == "native"
    assert restored.session_cleanup is not None
    assert restored.session_cleanup.warning == "cleanup warning"
    assert restored.usage is not None
    assert restored.usage.total_tokens == 15
    assert restored.usage.cache_read_tokens is None
    assert restored.assistant_frames is not None
    assert isinstance(restored.assistant_frames[0], AssistantFrame)
    assert restored.events is not None
    assert isinstance(restored.events[0], RunEvent)
    assert restored.slash_prompt_invocations[0].name == "review"
    assert isinstance(restored.slash_prompt_invocations[0], SlashPromptInvocation)
    assert restored.harnessbridge_session is not None
    assert restored.harnessbridge_session.id == "hb_20260416T000000Z_abc123"


def test_result_from_dict_reads_payload_with_missing_optional_fields() -> None:
    payload = _fully_populated_result().to_dict()
    for key in [
        "final_message",
        "session_id",
        "session_title",
        "session_cleanup",
        "provider_metadata",
        "metadata",
        "terminal_event",
        "assistant_frames",
        "usage",
        "usage_source",
        "events",
        "event_count",
        "stdout_bytes",
        "stderr_bytes",
        "runtime_warnings",
        "capture_strategy",
        "resolved_model",
        "resolved_agent_name",
        "resolved_variant",
        "resolved_session_mode",
        "resolved_prompt_template_file",
        "resolved_config_files",
        "resolved_primary_config_root",
        "resolved_value_sources",
        "prompt_hash",
        "prompt_preview",
        "output_preview",
        "prompt_after_template",
        "prompt_after_slash_prompt_expansion",
        "slash_prompt_invocations",
        "command_display",
        "env_keys_applied",
        "stdout_transcript_path",
        "stderr_transcript_path",
        "event_transcript_path",
        "read_roots",
        "write_roots",
        "harnessbridge_session",
    ]:
        payload.pop(key, None)
    payload.pop("stdout_truncated", None)
    payload.pop("stderr_truncated", None)
    payload.pop("structured_output", None)
    payload.pop("final_message_path_used", None)

    restored = harnessbridge.result_from_dict(payload)

    assert restored.final_message is None
    assert restored.session_cleanup is None
    assert restored.usage is None
    assert restored.assistant_frames is None
    assert restored.events is None
    assert restored.slash_prompt_invocations == ()
    assert restored.stdout_truncated is False
    assert restored.stderr_truncated is False
    assert restored.structured_output is False
    assert restored.final_message_path_used is False
    assert restored.harnessbridge_session is None


def test_result_from_dict_preserves_unknown_token_values_as_none() -> None:
    result = _fully_populated_result()
    result.usage = TokenUsage(
        input_tokens=None,
        output_tokens=3,
        reasoning_tokens=None,
        cache_read_tokens=None,
        cache_write_tokens=None,
        total_tokens=None,
        cost=None,
    )

    restored = harnessbridge.result_from_dict(result.to_dict())

    assert restored.usage is not None
    assert restored.usage.input_tokens is None
    assert restored.usage.cache_read_tokens is None
    assert restored.usage.cache_write_tokens is None
    assert restored.usage.total_tokens is None


def test_run_result_raise_for_status_raises_public_error() -> None:
    result = _sample_result()
    result.status = RunStatus.FAILED
    result.final_message = "bad run"

    with pytest.raises(HarnessError, match="bad run"):
        result.raise_for_status()


def test_run_result_failure_message_uses_summary_when_no_output() -> None:
    result = _sample_result()
    result.status = RunStatus.FAILED
    result.stdout = None
    result.stderr = None
    result.final_message = None

    assert result.failure_message == "codex  failed  1.5s  via process_exit"


def test_token_usage_compatibility_properties_and_export() -> None:
    usage = TokenUsage(
        input_tokens=11,
        output_tokens=5,
        reasoning_tokens=2,
        total_tokens=18,
        cost=TokenCost(total=0.42),
    )

    assert usage.prompt_tokens == 11
    assert usage.completion_tokens == 5
    assert usage.cost_usd == 0.42
    assert usage.to_prompt_completion_dict() == {
        "prompt_tokens": 11,
        "completion_tokens": 5,
        "reasoning_tokens": 2,
        "cache_read_tokens": None,
        "cache_write_tokens": None,
        "total_tokens": 18,
        "cost_usd": 0.42,
        "prompt_tokens_reported": True,
        "completion_tokens_reported": True,
    }


def test_run_result_normalized_events() -> None:
    result = _sample_result()
    timestamp = datetime(2026, 4, 16, tzinfo=timezone.utc)
    result.events = [
        RunEvent(
            timestamp=timestamp,
            source="event",
            raw_line='{"type":"turn.completed"}\n',
            event={"type": "turn.completed", "message": "done"},
        )
    ]

    normalized = result.normalized_events

    assert len(normalized) == 1
    assert normalized[0].name == "turn.completed"
    assert normalized[0].display_text == "done"


def test_run_stream_item_normalized_event_for_event_items() -> None:
    timestamp = datetime(2026, 4, 16, tzinfo=timezone.utc)
    item = RunStreamItem(
        timestamp=timestamp,
        kind="event",
        event={"type": "command_started", "command": "pytest -q"},
    )

    normalized = item.normalized_event

    assert normalized is not None
    assert normalized.name == "command_started"
    assert normalized.display_text == "$ pytest -q"
    assert normalized.timestamp == timestamp


def test_run_stream_item_normalized_event_is_none_for_non_event_items() -> None:
    item = RunStreamItem(
        timestamp=datetime(2026, 4, 16, tzinfo=timezone.utc),
        kind="stdout",
        text="hello",
    )

    assert item.normalized_event is None


def test_runner_wraps_reusable_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    def fake_run_once(*, prompt: str, **kwargs: object) -> RunResult:
        captured["prompt"] = prompt
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr("harnessbridge.runtime.runner.run_once", fake_run_once)

    runner = Runner(harness="codex", model="gpt-5", timeout=30)
    result = runner.run("fix tests", variant="high")

    assert result.status == RunStatus.SUCCEEDED
    assert captured["prompt"] == "fix tests"
    assert captured["harness"] == "codex"
    assert captured["model"] == "gpt-5"
    assert captured["timeout"] == 30
    assert captured["variant"] == "high"


def test_runner_preview_matches_top_level_build_preview(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_calls: list[dict[str, object]] = []

    def fake_build_preview(*, prompt: str, **kwargs: object) -> PreviewResult:
        captured_calls.append({"prompt": prompt, **kwargs})
        return _sample_preview(prompt=prompt, **kwargs)

    monkeypatch.setattr(
        "harnessbridge.runtime.runner.build_preview", fake_build_preview
    )
    monkeypatch.setattr(harnessbridge, "build_preview", fake_build_preview)

    runner = Runner(harness="codex", model="gpt-5", timeout=30, live_output=True)
    preview_from_runner = runner.preview("fix tests", variant="high", timeout=45)
    top_level_kwargs = runner._kwargs(variant="high", timeout=45)
    preview_top_level = harnessbridge.build_preview(
        prompt="fix tests",
        **top_level_kwargs,
    )

    assert preview_from_runner.to_dict() == preview_top_level.to_dict()
    assert len(captured_calls) == 2
    assert captured_calls[0] == captured_calls[1]


def test_harness_client_rejects_run_request_session_field() -> None:
    client = HarnessClient(harness="pi")

    with pytest.raises(LaunchError, match="RunRequest.session is reserved"):
        client.run(RunRequest(prompt="fix tests", session="session-123"))


def test_harness_client_run_request_metadata_propagates_to_run_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def fake_run_once(*, prompt: str, **kwargs: object) -> RunResult:
        captured["prompt"] = prompt
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr("harnessbridge.client.run_once", fake_run_once)

    client = HarnessClient(harness="pi")
    client.run(
        RunRequest(
            prompt="fix tests",
            metadata={"room_id": "room-123", "participant_id": "reviewer"},
        )
    )

    assert captured["metadata"] == {"room_id": "room-123", "participant_id": "reviewer"}


def test_harness_client_run_request_metadata_merges_with_spec_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}
    _install_fake_provider(monkeypatch)

    def fake_run_once(*, prompt: str, **kwargs: object) -> RunResult:
        captured["prompt"] = prompt
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr("harnessbridge.client.run_once", fake_run_once)

    spec = HarnessRunSpec(
        harness="fake",
        metadata={"orchestrator": "agentroom", "room_id": "room-123", "turn_index": 0},
    )
    request = RunRequest(
        prompt="fix tests",
        metadata={"turn_index": 2, "participant_id": "reviewer"},
    )

    HarnessClient.run_spec(spec, request)

    assert captured["metadata"] == {
        "orchestrator": "agentroom",
        "room_id": "room-123",
        "turn_index": 2,
        "participant_id": "reviewer",
    }


def test_runtime_kwargs_from_spec_maps_provider_neutral_fields(monkeypatch) -> None:
    _install_fake_provider(
        monkeypatch,
        lambda spec, provider_options: provider_options.update(
            {"plugin_option": "mapped"}
        ),
    )
    mapped = runtime_kwargs_from_spec(
        HarnessRunSpec(
            harness="fake",
            profile="review",
            model="gpt-5",
            variant="fast",
            allow_extensions=True,
            extension_policy=ExtensionPolicy(enabled=False),
            timeout=45,
            cwd=Path("/tmp/work"),
            session_mode="harnessbridge",
            metadata={"room_id": "room-123"},
            provider_options={"custom": "value"},
        )
    )

    assert mapped["harness"] == "fake"
    assert mapped["model"] == "gpt-5"
    assert mapped["variant"] == "fast"
    assert mapped["config_profile"] == "review"
    assert mapped["provider_options"] == {
        "custom": "value",
        "plugin_option": "mapped",
    }
    assert mapped["disable_extensions"] is True
    assert mapped["timeout"] == 45
    assert mapped["cwd"] == "/tmp/work"
    assert mapped["session_mode"] == "harnessbridge"
    assert mapped["metadata"] == {"room_id": "room-123"}


def test_harness_client_from_spec_applies_mapped_overrides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}
    _install_fake_provider(
        monkeypatch,
        lambda spec, provider_options: provider_options.update(
            {"plugin_option": "mapped"}
        ),
    )

    def fake_run_once(*, prompt: str, **kwargs: object) -> RunResult:
        captured["prompt"] = prompt
        captured.update(kwargs)
        return _sample_result()

    monkeypatch.setattr("harnessbridge.client.run_once", fake_run_once)

    client = HarnessClient.from_spec(
        HarnessRunSpec(
            harness="fake",
            profile="strict",
            model="gpt-5",
            allow_extensions=False,
            metadata={"room_id": "room-123"},
            provider_options={"mode": "strict"},
        )
    )
    client.run("fix tests")

    assert captured["harness"] == "fake"
    assert captured["config_profile"] == "strict"
    assert captured["provider_options"] == {
        "mode": "strict",
        "plugin_option": "mapped",
    }
    assert captured["disable_extensions"] is True
    assert captured["metadata"] == {"room_id": "room-123"}


def test_harness_client_run_spec_delegates_to_from_spec(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}
    expected = _sample_result()

    class FakeClient:
        def run(self, prompt: str | RunRequest) -> RunResult:
            captured["prompt"] = prompt
            return expected

    def fake_from_spec(cls, spec: HarnessRunSpec) -> FakeClient:
        _ = cls
        captured["spec"] = spec
        return FakeClient()

    monkeypatch.setattr(HarnessClient, "from_spec", classmethod(fake_from_spec))
    spec = HarnessRunSpec(harness="pi", profile="review")

    result = HarnessClient.run_spec(spec, "fix tests")

    assert captured["spec"] == spec
    assert captured["prompt"] == "fix tests"
    assert result is expected


def test_harness_client_stream_spec_delegates_to_from_spec(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}
    sentinel = object()

    class FakeClient:
        def stream(self, prompt: str | RunRequest) -> object:
            captured["prompt"] = prompt
            return iter((sentinel,))

    def fake_from_spec(cls, spec: HarnessRunSpec) -> FakeClient:
        _ = cls
        captured["spec"] = spec
        return FakeClient()

    monkeypatch.setattr(HarnessClient, "from_spec", classmethod(fake_from_spec))
    spec = HarnessRunSpec(harness="copilot")

    result = list(HarnessClient.stream_spec(spec, "fix tests"))

    assert captured["spec"] == spec
    assert captured["prompt"] == "fix tests"
    assert result == [sentinel]


def test_harness_client_preview_spec_delegates_to_from_spec(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}
    expected = _sample_preview(prompt="fix tests", harness="codex")

    class FakeClient:
        def preview(self, prompt: str | RunRequest) -> PreviewResult:
            captured["prompt"] = prompt
            return expected

    def fake_from_spec(cls, spec: HarnessRunSpec) -> FakeClient:
        _ = cls
        captured["spec"] = spec
        return FakeClient()

    monkeypatch.setattr(HarnessClient, "from_spec", classmethod(fake_from_spec))
    spec = HarnessRunSpec(harness="codex", model="gpt-5")

    result = HarnessClient.preview_spec(spec, "fix tests")

    assert captured["spec"] == spec
    assert captured["prompt"] == "fix tests"
    assert result is expected
