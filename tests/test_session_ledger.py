from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from harnessbridge.models import RunResult, RunStatus, TokenUsage
from harnessbridge.paths import HARNESSBRIDGE_HOME_ENV
from harnessbridge.session_ledger import write_run_session_ledger


def _sample_result() -> RunResult:
    timestamp = datetime(2026, 5, 13, 16, 0, tzinfo=timezone.utc)
    return RunResult(
        harness="copilot",
        status=RunStatus.SUCCEEDED,
        prompt="fix tests",
        cwd="/tmp/project",
        command=["copilot", "-p", "fix tests"],
        returncode=0,
        pid=1234,
        started_at=timestamp,
        finished_at=timestamp,
        duration_seconds=2.5,
        completion_method="process_exit",
        stdout="",
        stderr="",
        done_file=None,
        final_message="done",
        session_id="native-session",
        session_title="Fix tests",
        resolved_model="gpt-5",
        resolved_agent_name="review",
        resolved_variant="high",
        resolved_session_mode="harnessbridge",
        metadata={"room_id": "room-123", "participant_id": "reviewer"},
        resolved_config_files=["/tmp/project/.harnessbridge/config.toml"],
        resolved_primary_config_root="/tmp/project/.harnessbridge",
        prompt_hash="abc12345deadbeef",
        usage=TokenUsage(
            input_tokens=10,
            output_tokens=4,
            reasoning_tokens=2,
            total_tokens=16,
        ),
        provider_metadata={"provider": "github-copilot"},
        structured_output=True,
        stdout_bytes=0,
        stderr_bytes=0,
    )


def test_write_run_session_ledger_writes_usage_for_harnessbridge_runs(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(HARNESSBRIDGE_HOME_ENV, str(tmp_path))

    ref = write_run_session_ledger(
        _sample_result(),
        store_prompts=True,
        store_assistant_text=True,
    )

    run_path = Path(ref.path)
    assert run_path.exists()
    assert run_path.relative_to(tmp_path / "sessions" / "runs")
    assert Path(ref.index_path or "").exists()

    rows = [
        json.loads(line)
        for line in run_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert [row["type"] for row in rows] == [
        "session",
        "user_message",
        "assistant_message",
        "usage",
        "result",
    ]
    assert rows[0]["schema"] == "harnessbridge.session.v1"
    assert rows[0]["id"] == ref.id
    assert rows[0]["metadata"] == {"room_id": "room-123", "participant_id": "reviewer"}
    assert rows[1]["content"] == "fix tests"
    assert rows[2]["content"] == "done"
    assert rows[3]["tokens"]["total"] == 16
    assert rows[3]["metadata"] == {"room_id": "room-123", "participant_id": "reviewer"}
    assert rows[4]["status"] == "succeeded"
    assert rows[4]["metadata"] == {"room_id": "room-123", "participant_id": "reviewer"}

    index_rows = [
        json.loads(line)
        for line in Path(ref.index_path or "").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert index_rows[-1]["id"] == ref.id
    assert index_rows[-1]["has_usage"] is True


def test_write_run_session_ledger_omits_usage_for_native_runs(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(HARNESSBRIDGE_HOME_ENV, str(tmp_path))

    ref = write_run_session_ledger(
        replace(_sample_result(), resolved_session_mode="native"),
        store_prompts=True,
        store_assistant_text=True,
    )

    rows = [
        json.loads(line)
        for line in Path(ref.path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert [row["type"] for row in rows] == [
        "session",
        "user_message",
        "assistant_message",
        "result",
    ]
    assert all(row["type"] != "usage" for row in rows)

    index_rows = [
        json.loads(line)
        for line in Path(ref.index_path or "").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert index_rows[-1]["has_usage"] is False


def test_write_run_session_ledger_can_skip_prompt_and_assistant_rows(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(HARNESSBRIDGE_HOME_ENV, str(tmp_path))

    ref = write_run_session_ledger(
        _sample_result(),
        store_prompts=False,
        store_assistant_text=False,
    )

    rows = [
        json.loads(line)
        for line in Path(ref.path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert [row["type"] for row in rows] == ["session", "usage", "result"]
