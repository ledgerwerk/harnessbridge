from __future__ import annotations

from dataclasses import dataclass, fields, replace
from datetime import datetime, timezone
from pathlib import Path

from harnessbridge.cli.cli_options import CLIOptions
from harnessbridge.models import PreviewResult, RunResult
from harnessbridge.paths import harnessbridge_home
from harnessbridge.thread_store import StoredThread, ThreadStore

_CLI_OPTION_FIELD_NAMES = {field.name for field in fields(CLIOptions)}


@dataclass(slots=True)
class ShellState:
    options: CLIOptions
    thread_auto: bool = True
    active_thread_id: str | None = None
    active_thread_name: str | None = None
    last_result: RunResult | None = None
    last_preview: PreviewResult | None = None

    @classmethod
    def from_cli_options(
        cls,
        initial_options: CLIOptions,
        *,
        thread_auto: bool | None = None,
    ) -> ShellState:
        options = replace(initial_options)
        options.harness = initial_options.harness or "pi"
        options.session_mode = initial_options.session_mode or "harnessbridge"
        if options.output_mode is None and not options.json_output:
            options.output_mode = "final-message"
        loaded_thread = _stored_thread_for_path(options.thread_file)
        return cls(
            options=options,
            thread_auto=initial_options.thread_file is None
            if thread_auto is None
            else thread_auto,
            active_thread_id=loaded_thread.id if loaded_thread is not None else None,
            active_thread_name=(
                loaded_thread.name if loaded_thread is not None else None
            ),
        )

    @property
    def active_harness(self) -> str:
        return self.options.harness or "pi"

    def set_active_harness(self, harness: str) -> None:
        self.options.harness = harness

    def update_option(self, field_name: str, value: object) -> None:
        if field_name not in _CLI_OPTION_FIELD_NAMES:
            raise AttributeError(field_name)
        setattr(self.options, field_name, value)
        if field_name == "thread_file":
            self._set_loaded_thread(_stored_thread_for_path(value))

    def cli_options(
        self,
        *,
        harness: str | None = None,
        prompt_overrides: dict[str, object] | None = None,
    ) -> CLIOptions:
        options = replace(self.options)
        options.harness = harness or self.active_harness
        for field_name, value in (prompt_overrides or {}).items():
            if field_name not in _CLI_OPTION_FIELD_NAMES:
                raise AttributeError(field_name)
            setattr(options, field_name, value)
        return options

    def record_result(self, result: RunResult, *, harness: str) -> None:
        self.last_result = result
        self.last_preview = None
        self.set_active_harness(harness)

    def record_preview(self, preview: PreviewResult, *, harness: str) -> None:
        self.last_preview = preview
        self.set_active_harness(harness)

    def clear_last_result(self) -> None:
        self.last_result = None
        self.last_preview = None

    def ensure_auto_thread_path(self) -> Path:
        if self.options.thread_file is not None:
            return self.options.thread_file
        target_root = harnessbridge_home() / "threads"
        target_root.mkdir(parents=True, exist_ok=True)
        thread_path = target_root / f"shell-{_timestamp_slug()}.md"
        self.options.thread_file = thread_path
        self._set_loaded_thread(None)
        return thread_path

    def _set_loaded_thread(self, stored_thread: StoredThread | None) -> None:
        if stored_thread is None:
            self.active_thread_id = None
            self.active_thread_name = None
            return
        self.active_thread_id = stored_thread.id
        self.active_thread_name = stored_thread.name


def _timestamp_slug() -> str:
    now = datetime.now(timezone.utc)
    return now.strftime("%Y%m%dT%H%M%SZ")


def cli_options_from_shell_state(
    state: ShellState,
    *,
    harness: str | None = None,
    prompt_overrides: dict[str, object] | None = None,
) -> CLIOptions:
    return state.cli_options(harness=harness, prompt_overrides=prompt_overrides)


def _stored_thread_for_path(path: object) -> StoredThread | None:
    if not isinstance(path, Path):
        return None
    return ThreadStore().find_by_thread_file(path)


__all__ = ["ShellState", "cli_options_from_shell_state"]
