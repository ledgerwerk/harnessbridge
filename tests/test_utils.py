from __future__ import annotations

from datetime import datetime, timezone

import pytest

from harnessbridge import __version__, build_preview, prepare_run
from harnessbridge.errors import LaunchError
from harnessbridge.models import (
    AssistantFrame,
    RunEvent,
    RunResult,
    RunStatus,
    TokenCost,
    TokenUsage,
)
from harnessbridge.utils import (
    apply_prompt_template,
    read_prompt_source,
    read_prompt_sources,
    read_prompt_template_file,
    result_from_dict,
    result_to_dict,
)


def test_read_prompt_source_reads_file(tmp_path) -> None:
    prompt_file = tmp_path / "prompt.txt"
    prompt_file.write_text("fix tests", encoding="utf-8")

    assert read_prompt_source(str(prompt_file)) == "fix tests"


def test_read_prompt_sources_joins_with_blank_lines(tmp_path) -> None:
    first = tmp_path / "first.txt"
    second = tmp_path / "second.txt"
    first.write_text("one", encoding="utf-8")
    second.write_text("two", encoding="utf-8")

    assert read_prompt_sources([str(first), str(second)]) == "one\n\ntwo"


def test_read_prompt_template_file_reads_utf8_text(tmp_path) -> None:
    template_file = tmp_path / "prompt_template.md"
    template_file.write_text("Task: {{prompt}}\n", encoding="utf-8")

    assert read_prompt_template_file(str(template_file)) == "Task: {{prompt}}\n"


def test_read_prompt_template_file_wraps_io_errors(tmp_path) -> None:
    missing_path = tmp_path / "missing.md"

    with pytest.raises(LaunchError, match="Failed to read prompt template file"):
        read_prompt_template_file(str(missing_path))


def test_apply_prompt_template_replaces_all_supported_placeholders() -> None:
    prompt = apply_prompt_template(
        "fix tests",
        "Task:\n{{prompt}}\n\nRepeat:\n%PROMPT%\n",
    )

    assert prompt == "Task:\nfix tests\n\nRepeat:\nfix tests\n"


def test_apply_prompt_template_treats_prompt_text_literally() -> None:
    prompt = apply_prompt_template(r"check C:\repo\file.txt and \\1", "{{prompt}}")

    assert prompt == r"check C:\repo\file.txt and \\1"


def test_apply_prompt_template_requires_prompt_placeholder() -> None:
    with pytest.raises(LaunchError, match=r"must contain \{\{prompt\}\} or %PROMPT%"):
        apply_prompt_template("fix tests", "Task only")


def test_result_to_dict_serializes_nested_run_events() -> None:
    timestamp = datetime(2026, 4, 16, tzinfo=timezone.utc)
    result = RunResult(
        harness="codex",
        status=RunStatus.SUCCEEDED,
        prompt="fix tests",
        cwd="/tmp/project",
        command=["codex", "exec", "fix tests"],
        returncode=0,
        pid=123,
        started_at=timestamp,
        finished_at=timestamp,
        duration_seconds=1.0,
        completion_method="process_exit",
        stdout="done\n",
        stderr=None,
        done_file=None,
        events=[
            RunEvent(
                timestamp=timestamp,
                source="event",
                raw_line='{"type":"turn.completed"}\n',
                event={"type": "turn.completed"},
            )
        ],
        assistant_frames=[
            AssistantFrame(
                source_event_type="message_end",
                text="done",
                is_partial=False,
                is_final=True,
            )
        ],
        usage=TokenUsage(
            input_tokens=10,
            output_tokens=3,
            reasoning_tokens=1,
            total_tokens=14,
            cost=TokenCost(total=0.25),
        ),
        usage_raw={"provider": "codex", "total_tokens": 14},
        usage_source="message_end",
        output_preview="done",
    )

    payload = result_to_dict(result)

    assert payload["status"] == "succeeded"
    assert payload["started_at"] == timestamp.isoformat()
    assert payload["events"] == [
        {
            "timestamp": timestamp.isoformat(),
            "source": "event",
            "raw_line": '{"type":"turn.completed"}\n',
            "event": {"type": "turn.completed"},
        }
    ]
    assert payload["assistant_frames"][0]["source_event_type"] == "message_end"
    assert payload["usage"]["reasoning_tokens"] == 1
    assert payload["usage"]["total_tokens"] == 14
    assert payload["usage"]["cost"]["total"] == 0.25
    assert payload["usage_raw"] == {"provider": "codex", "total_tokens": 14}
    assert payload["usage_source"] == "message_end"
    assert payload["output_preview"] == "done"


def test_result_from_dict_restores_serialized_run_result() -> None:
    timestamp = datetime(2026, 4, 16, tzinfo=timezone.utc)
    payload = {
        "harness": "codex",
        "status": "succeeded",
        "prompt": "fix tests",
        "cwd": "/tmp/project",
        "command": ["codex", "exec", "fix tests"],
        "returncode": 0,
        "pid": 123,
        "started_at": timestamp.isoformat(),
        "finished_at": timestamp.isoformat(),
        "duration_seconds": 1.0,
        "completion_method": "process_exit",
        "stdout": "done\n",
        "stderr": None,
        "done_file": None,
        "output_preview": "done",
        "assistant_frames": [
            {
                "source_event_type": "message_end",
                "text": "done",
                "is_partial": False,
                "is_final": True,
                "timestamp": None,
            }
        ],
        "usage": {
            "input_tokens": 10,
            "output_tokens": 3,
            "reasoning_tokens": 1,
            "cache_read_tokens": None,
            "cache_write_tokens": None,
            "total_tokens": 14,
            "cost": {"total": 0.25},
        },
        "usage_raw": {"provider": "codex", "total_tokens": 14},
        "usage_source": "message_end",
        "events": [
            {
                "timestamp": timestamp.isoformat(),
                "source": "event",
                "raw_line": '{"type":"turn.completed"}\n',
                "event": {"type": "turn.completed"},
            }
        ],
    }

    result = result_from_dict(payload)

    assert result.status == RunStatus.SUCCEEDED
    assert result.started_at == timestamp
    assert result.events is not None
    assert result.events[0].event == {"type": "turn.completed"}
    assert result.assistant_frames is not None
    assert result.assistant_frames[0].is_final is True
    assert result.usage is not None
    assert result.usage.reasoning_tokens == 1
    assert result.usage.total_tokens == 14
    assert result.usage.cost is not None
    assert result.usage.cost.total == 0.25
    assert result.usage_raw == {"provider": "codex", "total_tokens": 14}
    assert result.usage_source == "message_end"
    assert result.output_preview == "done"


def test_package_exports_version() -> None:
    assert isinstance(__version__, str)
    assert __version__


def test_package_exports_prepare_run() -> None:
    assert callable(prepare_run)


def test_package_exports_build_preview() -> None:
    assert callable(build_preview)
