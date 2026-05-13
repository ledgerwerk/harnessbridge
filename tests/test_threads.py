from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from harnessbridge.models import RunResult, RunStatus
from harnessbridge.threads import (
    ThreadContext,
    append_thread_turn,
    build_thread_prompt,
    load_thread_context,
    resolve_thread_path,
)


def test_resolve_thread_path_uses_effective_cwd(tmp_path: Path) -> None:
    resolved = resolve_thread_path(".hbridge/threads/demo.md", cwd=str(tmp_path))

    assert resolved == str((tmp_path / ".hbridge/threads/demo.md").resolve())


def test_load_thread_context_returns_empty_context_for_missing_file(
    tmp_path: Path,
) -> None:
    context = load_thread_context(str(tmp_path / "missing.md"), max_chars=10)

    assert context.exists is False
    assert context.original_chars == 0
    assert context.included_chars == 0
    assert context.was_truncated is False
    assert context.text == ""


def test_load_thread_context_tails_long_files(tmp_path: Path) -> None:
    thread_file = tmp_path / "thread.md"
    thread_file.write_text("abcdefghij", encoding="utf-8")

    context = load_thread_context(str(thread_file), max_chars=4)

    assert context.exists is True
    assert context.original_chars == 10
    assert context.included_chars == 4
    assert context.was_truncated is True
    assert context.text.startswith("[Earlier thread content omitted by harnessbridge")
    assert context.text.endswith("ghij")


def test_build_thread_prompt_leaves_prompt_unchanged_for_missing_or_empty_context() -> (
    None
):
    prompt = "fix it"

    assert build_thread_prompt(prompt, None) == prompt
    assert (
        build_thread_prompt(
            prompt,
            ThreadContext(
                path="thread.md",
                exists=True,
                original_chars=0,
                included_chars=0,
                was_truncated=False,
                text="",
            ),
        )
        == prompt
    )


def test_build_thread_prompt_wraps_previous_context_and_current_prompt() -> None:
    context = ThreadContext(
        path="thread.md",
        exists=True,
        original_chars=10,
        included_chars=10,
        was_truncated=False,
        text="## Turn 1\n\n### User\n\nhi\n\n### Assistant\n\nhello",
    )

    wrapped = build_thread_prompt("fix tests", context)

    assert "# Previous thread" in wrapped
    assert context.text in wrapped
    assert "# Current user request" in wrapped
    assert wrapped.endswith("fix tests")


def test_append_thread_turn_creates_parent_directories_and_markdown(
    tmp_path: Path,
) -> None:
    thread_file = tmp_path / ".hbridge" / "threads" / "demo.md"

    append_thread_turn(
        str(thread_file),
        result=_result(),
        user_prompt="hi",
        assistant_text="Hello. How can I help?",
    )

    content = thread_file.read_text(encoding="utf-8")
    assert content.startswith("# harnessbridge thread")
    assert "```hbridge-thread" in content
    assert "## Turn 1 -- 2026-05-13T10:00:03Z -- pi -- succeeded" in content
    assert "### User\n\nhi" in content
    assert "### Assistant\n\nHello. How can I help?" in content


def test_append_thread_turn_includes_metadata_fields_when_present(
    tmp_path: Path,
) -> None:
    thread_file = tmp_path / "thread.md"

    append_thread_turn(
        str(thread_file),
        result=_result(
            status=RunStatus.FAILED,
            resolved_model="openai/gpt-5.1",
            duration_seconds=3.42,
            prompt_hash="abc123",
            session_id="session-1",
        ),
        user_prompt="inspect failure",
        assistant_text=None,
    )

    content = thread_file.read_text(encoding="utf-8")
    match = re.search(r"```hbridge-turn\n(.*?)\n```", content, re.DOTALL)
    assert match is not None
    payload = json.loads(match.group(1))
    assert payload == {
        "turn": 1,
        "harness": "pi",
        "status": "failed",
        "model": "openai/gpt-5.1",
        "duration_seconds": 3.42,
        "prompt_hash": "abc123",
        "session_id": "session-1",
    }
    assert "Run ended with status failed via process_exit." in content


def _result(
    *,
    status: RunStatus = RunStatus.SUCCEEDED,
    resolved_model: str | None = None,
    duration_seconds: float = 3.0,
    prompt_hash: str | None = None,
    session_id: str | None = None,
) -> RunResult:
    started_at = datetime(2026, 5, 13, 10, 0, 0, tzinfo=timezone.utc)
    finished_at = datetime(2026, 5, 13, 10, 0, 3, tzinfo=timezone.utc)
    return RunResult(
        harness="pi",
        status=status,
        prompt="hi",
        cwd="/repo",
        command=["pi", "-p", "hi"],
        returncode=0 if status is RunStatus.SUCCEEDED else 1,
        pid=123,
        started_at=started_at,
        finished_at=finished_at,
        duration_seconds=duration_seconds,
        completion_method="process_exit",
        stdout=None,
        stderr="Traceback line\nRoot cause",
        done_file=None,
        resolved_model=resolved_model,
        prompt_hash=prompt_hash,
        session_id=session_id,
    )
