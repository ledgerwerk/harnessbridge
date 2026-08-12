from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest

from harnessbridge.cli.cli_options import CLIOptions
from harnessbridge.errors import LaunchError
from harnessbridge.models import RunResult, RunStatus
from harnessbridge.thread_store import ThreadStore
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


def test_thread_store_create_writes_thread_state_and_active_pointer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "threads"
    store = ThreadStore(root=root)
    monkeypatch.setattr("harnessbridge.thread_store._utcnow", _utc_factory())
    monkeypatch.setattr("harnessbridge.thread_store._random_hex", lambda: "a1b2c3")

    stored = store.create(name="test", initial_options=_thread_options(cwd=tmp_path))

    assert stored.id == "thr-20260513T100000Z-a1b2c3"
    assert stored.thread_file == root / stored.id / "thread.md"
    assert stored.thread_file.exists()
    assert stored.state_file.exists()
    assert store.get_active() is not None
    assert store.get_active() is not None and store.get_active().id == stored.id
    payload = json.loads(stored.state_file.read_text(encoding="utf-8"))
    assert payload["schema"] == "harnessbridge.thread.state.v1"
    assert payload["name"] == "test"
    assert payload["thread_file"] == str(stored.thread_file.resolve())
    assert payload["settings"]["harness"] == "opencode"
    assert payload["settings"]["cwd"] == str(tmp_path.resolve())


def test_thread_store_resolves_exact_id_prefix_name_and_suffix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = ThreadStore(root=tmp_path / "threads")
    monkeypatch.setattr("harnessbridge.thread_store._utcnow", _utc_factory())
    ids = iter(["a1b2c3", "cc901a"])
    monkeypatch.setattr("harnessbridge.thread_store._random_hex", lambda: next(ids))

    first = store.create(name="test", initial_options=_thread_options())
    second = store.create(name="review", initial_options=_thread_options())

    assert store.resolve(first.id).id == first.id
    assert store.resolve("thr-20260513T100000Z").id == first.id
    assert store.resolve("test").id == first.id
    assert store.resolve("cc901a").id == second.id


def test_thread_store_rejects_ambiguous_refs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = ThreadStore(root=tmp_path / "threads")
    monkeypatch.setattr("harnessbridge.thread_store._utcnow", _utc_factory())
    ids = iter(["a1b2c3", "a1d4e5"])
    monkeypatch.setattr("harnessbridge.thread_store._random_hex", lambda: next(ids))

    store.create(name="test", initial_options=_thread_options())
    store.create(name="test", initial_options=_thread_options())

    with pytest.raises(LaunchError, match="ambiguous"):
        store.resolve("test")
    with pytest.raises(LaunchError, match="ambiguous"):
        store.resolve("thr-20260513T10")


def test_thread_store_rejects_unsafe_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = ThreadStore(root=tmp_path / "threads")
    monkeypatch.setattr("harnessbridge.thread_store._utcnow", _utc_factory())
    monkeypatch.setattr("harnessbridge.thread_store._random_hex", lambda: "a1b2c3")

    with pytest.raises(LaunchError, match="Thread name must match"):
        store.create(name="../bad", initial_options=_thread_options())


def test_thread_store_lists_threads_sorted_by_updated_descending(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = ThreadStore(root=tmp_path / "threads")
    monkeypatch.setattr("harnessbridge.thread_store._utcnow", _utc_factory())
    ids = iter(["a1b2c3", "cc901a"])
    monkeypatch.setattr("harnessbridge.thread_store._random_hex", lambda: next(ids))

    first = store.create(name="first", initial_options=_thread_options())
    second = store.create(name="second", initial_options=_thread_options())

    store.update_settings(first.id, {"model": "openai/gpt-5.1"})

    listed = store.list()
    assert [thread.id for thread in listed] == [first.id, second.id]


def test_thread_store_delete_clears_active_pointer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = ThreadStore(root=tmp_path / "threads")
    monkeypatch.setattr("harnessbridge.thread_store._utcnow", _utc_factory())
    monkeypatch.setattr("harnessbridge.thread_store._random_hex", lambda: "a1b2c3")

    stored = store.create(name="test", initial_options=_thread_options())
    deleted = store.delete(stored.id)

    assert deleted.id == stored.id
    assert not stored.thread_file.parent.exists()
    assert store.get_active() is None


def test_thread_store_import_copies_existing_thread(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = ThreadStore(root=tmp_path / "threads")
    source = tmp_path / "import.md"
    source.write_text("# harnessbridge thread\n\nhello", encoding="utf-8")
    monkeypatch.setattr("harnessbridge.thread_store._utcnow", _utc_factory())
    monkeypatch.setattr("harnessbridge.thread_store._random_hex", lambda: "a1b2c3")

    stored = store.import_thread(
        source,
        name="imported",
        initial_options=_thread_options(),
    )

    assert stored.thread_file.read_text(encoding="utf-8") == source.read_text(
        encoding="utf-8"
    )
    assert store.get_active_required().id == stored.id


def test_thread_store_update_after_result_records_last_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = ThreadStore(root=tmp_path / "threads")
    monkeypatch.setattr("harnessbridge.thread_store._utcnow", _utc_factory())
    monkeypatch.setattr("harnessbridge.thread_store._random_hex", lambda: "a1b2c3")

    stored = store.create(name="test", initial_options=_thread_options())
    append_thread_turn(
        str(stored.thread_file),
        result=_result(resolved_model="opencode/deepseek-v4-flash"),
        user_prompt="hello",
        assistant_text="hi",
    )

    updated = store.update_after_result(
        stored.id,
        _result(resolved_model="opencode/deepseek-v4-flash"),
    )

    assert updated.turn_count == 1
    assert updated.last_result == {
        "status": "succeeded",
        "harness": "pi",
        "model": "opencode/deepseek-v4-flash",
        "turns": 1,
    }


def test_thread_store_active_missing_thread_raises_recovery_hint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = ThreadStore(root=tmp_path / "threads")
    monkeypatch.setattr("harnessbridge.thread_store._utcnow", _utc_factory())
    monkeypatch.setattr("harnessbridge.thread_store._random_hex", lambda: "a1b2c3")

    stored = store.create(name="test", initial_options=_thread_options())
    stored.thread_file.parent.rename(tmp_path / "gone")

    with pytest.raises(
        LaunchError,
        match="Run `hbridge thread clear` or `hbridge thread list`",
    ):
        store.get_active()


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


def _thread_options(*, cwd: Path | None = None) -> CLIOptions:
    options = CLIOptions.empty()
    options.harness = "opencode"
    options.model = "opencode-go/deepseek-v4-flash"
    options.output_mode = "final-message"
    options.cwd = cwd
    options.write_roots = (".",)
    return options


def _utc_factory() -> object:
    timestamps = iter(
        (
            datetime(2026, 5, 13, 10, 0, 0, tzinfo=timezone.utc),
            datetime(2026, 5, 13, 10, 0, 1, tzinfo=timezone.utc),
            datetime(2026, 5, 13, 10, 0, 2, tzinfo=timezone.utc),
            datetime(2026, 5, 13, 10, 0, 3, tzinfo=timezone.utc),
            datetime(2026, 5, 13, 10, 0, 4, tzinfo=timezone.utc),
            datetime(2026, 5, 13, 10, 0, 5, tzinfo=timezone.utc),
        )
    )
    return lambda: next(timestamps)
