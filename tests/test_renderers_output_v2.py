from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

from harnessbridge.models import RunResult, RunStatus
from harnessbridge.rendering.output_v2 import (
    artifact_path_lines,
    bundle_artifact_summary_lines,
    change_digest_lines,
    compose_headline,
    result_artifact_commands,
    result_descriptor,
)


def test_headline_helpers_compose_descriptor() -> None:
    assert result_descriptor("codex", "gpt-5") == "codex/gpt-5"
    assert compose_headline("SUCCESS", "codex/gpt-5", "succeeded") == (
        "SUCCESS  codex/gpt-5  succeeded"
    )


def test_bundle_artifact_summary_lines_preserve_preferred_order() -> None:
    assert bundle_artifact_summary_lines(
        {
            "bundle_dir": ".taskledger/runs/run-123",
            "file_count": 3,
            "files": {
                "preview": "preview.json",
                "result": "result.json",
                "metadata": "metadata.json",
            },
        }
    ) == [
        "Bundle dir: .taskledger/runs/run-123",
        "File count: 3",
        "result: result.json",
        "metadata: metadata.json",
        "preview: preview.json",
    ]


def test_change_digest_lines_include_execution_repo_and_status() -> None:
    assert change_digest_lines(
        {
            "repo": "repo_b",
            "changed_files": 2,
            "by_type": {"modified": 1, "added": 1},
            "diffstat_path": "git.diffstat.txt",
            "status_lines": [" M tracked.py", "A  notes.txt"],
        },
        execution_repo="repo_b",
    ) == [
        "Execution repo: repo_b",
        "Changed files: 2",
        "By type: added=1, modified=1",
        "Diffstat: git.diffstat.txt",
        "Status:  M tracked.py",
        "Status: A  notes.txt",
    ]


def test_result_artifact_commands_include_replay_and_failure_logs() -> None:
    timestamp = datetime(2026, 4, 19, tzinfo=timezone.utc)
    result = RunResult(
        harness="codex",
        status=RunStatus.FAILED,
        prompt="fix tests",
        cwd="/repo",
        command=["codex", "exec", "fix tests"],
        returncode=1,
        pid=123,
        started_at=timestamp,
        finished_at=timestamp,
        duration_seconds=1.0,
        completion_method="process_exit",
        stdout="",
        stderr="boom",
        done_file=None,
        event_transcript_path="events.jsonl",
        stdout_transcript_path="stdout.log",
        stderr_transcript_path="stderr.log",
    )

    assert result_artifact_commands(result) == (
        "harnessbridge replay events.jsonl",
        "tail -n 40 stdout.log",
        "tail -n 40 stderr.log",
    )
    assert artifact_path_lines(
        [("stdout transcript", result.stdout_transcript_path)]
    ) == ["stdout transcript: stdout.log"]


def test_opencode_metadata_uses_generic_provider_rows() -> None:
    from harnessbridge.rendering.plain_helpers import _provider_rows

    result = SimpleNamespace(
        harness="opencode",
        provider_metadata={
            "disable_autocompact": True,
            "disable_prune": False,
            "permission_json_set": True,
        },
    )

    rows = _provider_rows(result)

    assert [(row.label, row.value) for row in rows if row is not None] == [
        ("Provider / disable_autocompact", "true"),
        ("Provider / disable_prune", "false"),
        ("Provider / permission_json_set", "true"),
    ]
