from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass, fields
from datetime import datetime, timezone
from pathlib import Path
from secrets import token_hex
from typing import Any

from harnessbridge.cli.cli_options import CLIOptions
from harnessbridge.errors import LaunchError
from harnessbridge.models import RunResult
from harnessbridge.paths import harnessbridge_home

_THREAD_ID_RE = re.compile(r"^thr-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{6}$")
_THREAD_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_TURN_HEADER_RE = re.compile(r"^## Turn ", re.MULTILINE)
_THREAD_STATE_SCHEMA = "harnessbridge.thread.state.v1"
_ACTIVE_THREAD_SCHEMA = "harnessbridge.thread.active.v1"
_CLI_OPTION_FIELD_NAMES = {field.name for field in fields(CLIOptions)}
_DEFAULT_OPTIONS = CLIOptions.empty()
_PERSISTED_SETTINGS = frozenset(
    {
        "harness",
        "model",
        "agent_name",
        "variant",
        "session_mode",
        "disable_extensions",
        "title",
        "custom_profile",
        "config_profile",
        "config_file",
        "cwd",
        "read_roots",
        "write_roots",
        "prompt_template_file",
        "thread_max_chars",
        "codex_sandbox",
        "codex_profile",
        "codex_add_dirs",
        "codex_config_overrides",
        "codex_dangerously_bypass_approvals_and_sandbox",
        "copilot_permission_preset",
        "copilot_add_dirs",
        "copilot_allow_all_paths",
        "copilot_allow_tools",
        "copilot_deny_tools",
        "copilot_allow_urls",
        "copilot_deny_urls",
        "copilot_allow_all_urls",
        "copilot_continue",
        "copilot_resume",
        "opencode_auto_title",
        "opencode_title_prefix",
        "opencode_disable_prune",
        "opencode_disable_autocompact",
        "opencode_disable_claude_code_skills",
        "opencode_disable_default_plugins",
        "opencode_permission_json",
        "pi_provider",
        "pi_thinking",
        "pi_tools",
        "pi_no_tools",
        "pi_session_dir",
        "pi_continue",
        "pi_resume",
        "pi_offline",
        "output_mode",
        "view_mode",
        "verbosity",
        "live_output",
    }
)
_PATH_OPTION_FIELDS = frozenset({"config_file", "cwd", "prompt_template_file"})
_SEQUENCE_OPTION_FIELDS = frozenset(
    {
        "read_roots",
        "write_roots",
        "codex_add_dirs",
        "copilot_add_dirs",
        "copilot_allow_tools",
        "copilot_deny_tools",
        "copilot_allow_urls",
        "copilot_deny_urls",
        "pi_tools",
    }
)
_DICT_OPTION_FIELDS = frozenset({"codex_config_overrides"})


@dataclass(slots=True, frozen=True)
class StoredThread:
    id: str
    name: str | None
    title: str | None
    thread_file: Path
    state_file: Path
    created_at: datetime
    updated_at: datetime
    settings: dict[str, object]
    turn_count: int | None = None
    last_result: dict[str, object] | None = None


def threads_root() -> Path:
    return harnessbridge_home() / "threads"


def active_thread_path() -> Path:
    return threads_root() / "active.json"


def thread_dir(thread_id: str) -> Path:
    return threads_root() / thread_id


def thread_ref_looks_like_path(ref: str) -> bool:
    return (
        "/" in ref
        or "\\" in ref
        or "." in ref
        or ref.endswith(".md")
        or ref.startswith("~")
    )


def stored_thread_settings_from_options(options: CLIOptions) -> dict[str, object]:
    settings: dict[str, object] = {}
    for field_name in _PERSISTED_SETTINGS:
        if field_name not in _CLI_OPTION_FIELD_NAMES:
            continue
        value = getattr(options, field_name)
        default_value = getattr(_DEFAULT_OPTIONS, field_name)
        if value == default_value:
            continue
        if value is None:
            continue
        settings[field_name] = _json_compatible_value(
            field_name,
            value,
            resolve_paths=field_name in _PATH_OPTION_FIELDS,
        )
    return settings


def cli_options_from_stored_thread(
    thread: StoredThread,
    *,
    base: CLIOptions | None = None,
) -> CLIOptions:
    options = CLIOptions.empty()
    for field_name, raw_value in thread.settings.items():
        if field_name not in _CLI_OPTION_FIELD_NAMES:
            continue
        setattr(options, field_name, _cli_option_value(field_name, raw_value))
    options.thread_file = thread.thread_file
    if base is not None:
        options = overlay_cli_options(options, base)
    return options


def overlay_cli_options(base: CLIOptions, overrides: CLIOptions) -> CLIOptions:
    merged = CLIOptions.empty()
    for field_name in _CLI_OPTION_FIELD_NAMES:
        setattr(merged, field_name, getattr(base, field_name))
    for field_name in _CLI_OPTION_FIELD_NAMES:
        override_value = getattr(overrides, field_name)
        default_value = getattr(_DEFAULT_OPTIONS, field_name)
        if override_value != default_value:
            setattr(merged, field_name, override_value)
    return merged


class ThreadStore:
    def __init__(self, root: Path | None = None) -> None:
        resolved_root = (root or threads_root()).expanduser()
        self._root = resolved_root.resolve()

    @property
    def root(self) -> Path:
        return self._root

    def create(
        self,
        *,
        name: str | None,
        initial_options: CLIOptions,
    ) -> StoredThread:
        if name is not None:
            _validate_thread_name(name)
        self._ensure_root()
        thread_id = _new_thread_id()
        directory = self._thread_dir(thread_id)
        directory.mkdir(parents=True, exist_ok=False)
        self._assert_within_root(directory)
        thread_file = directory / "thread.md"
        state_file = directory / "state.json"
        thread_file.write_text("", encoding="utf-8")
        now = _utcnow()
        settings = stored_thread_settings_from_options(initial_options)
        if initial_options.cwd is not None:
            settings["cwd"] = str(initial_options.cwd.expanduser().resolve())
        stored = StoredThread(
            id=thread_id,
            name=name,
            title=_thread_title(name=name, settings=settings),
            thread_file=thread_file,
            state_file=state_file,
            created_at=now,
            updated_at=now,
            settings=settings,
        )
        self._write_state(stored)
        self.set_active(thread_id)
        return stored

    def import_thread(
        self,
        path: Path | str,
        *,
        name: str | None,
        initial_options: CLIOptions,
    ) -> StoredThread:
        source = Path(path).expanduser().resolve()
        if source.is_dir():
            raise LaunchError(f"Thread import path is a directory: {source}")
        if not source.exists():
            raise LaunchError(f"Thread import path does not exist: {source}")
        stored = self.create(name=name, initial_options=initial_options)
        try:
            content = source.read_text(encoding="utf-8")
        except OSError as exc:
            raise LaunchError(
                f"Failed to read thread import path {source}: {exc}"
            ) from exc
        stored.thread_file.write_text(content, encoding="utf-8")
        updated = self._replace(
            stored,
            updated_at=_utcnow(),
            turn_count=_count_turns(stored.thread_file),
        )
        self._write_state(updated)
        self.set_active(updated.id)
        return updated

    def list(self) -> tuple[StoredThread, ...]:
        if not self._root.exists():
            return ()
        threads = [
            self._load_from_dir(path)
            for path in self._root.iterdir()
            if path.is_dir() and _THREAD_ID_RE.fullmatch(path.name)
        ]
        return tuple(
            sorted(
                threads,
                key=lambda item: (item.updated_at, item.id),
                reverse=True,
            )
        )

    def resolve(self, ref: str) -> StoredThread:
        resolved_ref = ref.strip()
        if not resolved_ref:
            raise LaunchError("Thread reference cannot be empty.")
        threads = self.list()
        exact_id = [thread for thread in threads if thread.id == resolved_ref]
        if exact_id:
            return exact_id[0]
        exact_name = [thread for thread in threads if thread.name == resolved_ref]
        if len(exact_name) == 1:
            return exact_name[0]
        if len(exact_name) > 1:
            raise _ambiguous_thread_ref(resolved_ref, exact_name)
        id_prefix = [thread for thread in threads if thread.id.startswith(resolved_ref)]
        if len(id_prefix) == 1:
            return id_prefix[0]
        if len(id_prefix) > 1:
            raise _ambiguous_thread_ref(resolved_ref, id_prefix)
        hex_suffix = [
            thread
            for thread in threads
            if len(resolved_ref) <= 6 and thread.id.endswith(f"-{resolved_ref}")
        ]
        if len(hex_suffix) == 1:
            return hex_suffix[0]
        if len(hex_suffix) > 1:
            raise _ambiguous_thread_ref(resolved_ref, hex_suffix)
        raise LaunchError(f"Unknown thread reference {resolved_ref!r}.")

    def get_active(self) -> StoredThread | None:
        path = self._active_path()
        if not path.exists():
            return None
        payload = self._read_json(path, file_kind="active thread")
        active_id = payload.get("id")
        if not isinstance(active_id, str) or not _THREAD_ID_RE.fullmatch(active_id):
            raise LaunchError(f"Invalid active thread record in {path}.")
        try:
            return self._load(active_id)
        except LaunchError as exc:
            raise LaunchError(
                f"Active thread {active_id!r} no longer exists. "
                "Run `hbridge thread clear` or `hbridge thread list`."
            ) from exc

    def get_active_required(self) -> StoredThread:
        active = self.get_active()
        if active is None:
            raise LaunchError(
                "No active thread. Run `hbridge thread new [NAME]` "
                "or pass `--thread <id>`."
            )
        return active

    def set_active(self, ref: str) -> StoredThread:
        stored = self.resolve(ref)
        self._ensure_root()
        self._write_json(
            self._active_path(),
            {"schema": _ACTIVE_THREAD_SCHEMA, "id": stored.id},
        )
        return stored

    def clear_active(self) -> None:
        path = self._active_path()
        if path.exists():
            path.unlink()

    def delete(self, ref: str) -> StoredThread:
        stored = self.resolve(ref)
        if (active := self.get_active()) is not None and active.id == stored.id:
            self.clear_active()
        shutil.rmtree(stored.thread_file.parent)
        return stored

    def update_settings(self, ref: str, settings: dict[str, object]) -> StoredThread:
        stored = self.resolve(ref)
        normalized_settings = _normalize_stored_settings(settings)
        updated = self._replace(
            stored,
            title=_thread_title(name=stored.name, settings=normalized_settings),
            updated_at=_utcnow(),
            settings=normalized_settings,
        )
        self._write_state(updated)
        return updated

    def update_after_result(self, ref: str, result: RunResult) -> StoredThread:
        stored = self.resolve(ref)
        turns = _count_turns(stored.thread_file)
        model = result.resolved_model
        if model is None:
            raw_model = stored.settings.get("model")
            model = raw_model if isinstance(raw_model, str) else None
        last_result = {
            "status": result.status.value,
            "harness": result.harness,
            "model": model,
            "turns": turns,
        }
        updated = self._replace(
            stored,
            updated_at=_utcnow(),
            turn_count=turns,
            last_result=last_result,
        )
        self._write_state(updated)
        return updated

    def find_by_thread_file(self, path: Path | None) -> StoredThread | None:
        if path is None:
            return None
        resolved_path = path.expanduser().resolve()
        for stored in self.list():
            if stored.thread_file.resolve() == resolved_path:
                return stored
        return None

    def _thread_dir(self, thread_id: str) -> Path:
        _validate_thread_id(thread_id)
        path = self._root / thread_id
        self._assert_within_root(path)
        return path

    def _state_path(self, thread_id: str) -> Path:
        return self._thread_dir(thread_id) / "state.json"

    def _active_path(self) -> Path:
        path = self._root / "active.json"
        self._assert_within_root(path)
        return path

    def _ensure_root(self) -> None:
        self._root.mkdir(parents=True, exist_ok=True)

    def _load(self, thread_id: str) -> StoredThread:
        return self._load_from_dir(self._thread_dir(thread_id))

    def _load_from_dir(self, directory: Path) -> StoredThread:
        self._assert_within_root(directory)
        state_file = directory / "state.json"
        payload = self._read_json(state_file, file_kind="thread state")
        if payload.get("schema") != _THREAD_STATE_SCHEMA:
            raise LaunchError(f"Unsupported thread state schema in {state_file}.")
        thread_id = payload.get("id")
        if not isinstance(thread_id, str):
            raise LaunchError(f"Missing thread id in {state_file}.")
        _validate_thread_id(thread_id)
        if directory.name != thread_id:
            raise LaunchError(
                f"Thread directory does not match thread id in {state_file}."
            )
        thread_file = directory / "thread.md"
        payload_thread_file = payload.get("thread_file")
        if not isinstance(payload_thread_file, str):
            raise LaunchError(f"Missing thread file path in {state_file}.")
        if Path(payload_thread_file).expanduser().resolve() != thread_file.resolve():
            raise LaunchError(
                f"Thread state points outside its directory in {state_file}."
            )
        raw_name = payload.get("name")
        name = raw_name if isinstance(raw_name, str) else None
        if name is not None:
            _validate_thread_name(name)
        raw_title = payload.get("title")
        title = raw_title if isinstance(raw_title, str) else None
        created_at = _parse_timestamp(payload.get("created_at"), file=state_file)
        updated_at = _parse_timestamp(payload.get("updated_at"), file=state_file)
        raw_settings = payload.get("settings")
        if not isinstance(raw_settings, dict):
            raise LaunchError(f"Invalid thread settings in {state_file}.")
        settings = _normalize_stored_settings(raw_settings)
        raw_last_result = payload.get("last_result")
        last_result = raw_last_result if isinstance(raw_last_result, dict) else None
        turn_count = None
        if last_result is not None and isinstance(last_result.get("turns"), int):
            turn_count = int(last_result["turns"])
        return StoredThread(
            id=thread_id,
            name=name,
            title=title,
            thread_file=thread_file,
            state_file=state_file,
            created_at=created_at,
            updated_at=updated_at,
            settings=settings,
            turn_count=turn_count,
            last_result=last_result,
        )

    def _write_state(self, stored: StoredThread) -> None:
        payload = {
            "schema": _THREAD_STATE_SCHEMA,
            "id": stored.id,
            "name": stored.name,
            "title": stored.title,
            "created_at": _iso_timestamp(stored.created_at),
            "updated_at": _iso_timestamp(stored.updated_at),
            "thread_file": str(stored.thread_file.resolve()),
            "settings": stored.settings,
            "last_result": stored.last_result,
        }
        self._write_json(stored.state_file, payload)

    def _write_json(self, path: Path, payload: dict[str, object]) -> None:
        self._assert_within_root(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = path.with_name(f"{path.name}.tmp")
        try:
            temp_path.write_text(
                json.dumps(payload, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            temp_path.replace(path)
        except OSError as exc:
            raise LaunchError(f"Failed to write {path}: {exc}") from exc

    def _read_json(self, path: Path, *, file_kind: str) -> dict[str, Any]:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise LaunchError(f"Missing {file_kind} file: {path}") from exc
        except OSError as exc:
            raise LaunchError(f"Failed to read {file_kind} file {path}: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise LaunchError(
                f"Invalid JSON in {file_kind} file {path}: {exc}"
            ) from exc
        if not isinstance(payload, dict):
            raise LaunchError(f"Invalid {file_kind} payload in {path}.")
        return payload

    def _assert_within_root(self, path: Path) -> None:
        try:
            path.resolve().relative_to(self._root)
        except ValueError as exc:
            raise LaunchError(
                f"Refusing to access path outside thread root: {path}"
            ) from exc

    @staticmethod
    def _replace(stored: StoredThread, **changes: object) -> StoredThread:
        data = {
            "id": stored.id,
            "name": stored.name,
            "title": stored.title,
            "thread_file": stored.thread_file,
            "state_file": stored.state_file,
            "created_at": stored.created_at,
            "updated_at": stored.updated_at,
            "settings": stored.settings,
            "turn_count": stored.turn_count,
            "last_result": stored.last_result,
        }
        data.update(changes)
        return StoredThread(**data)


def _normalize_stored_settings(settings: dict[str, object]) -> dict[str, object]:
    normalized: dict[str, object] = {}
    for field_name, value in settings.items():
        if (
            field_name not in _PERSISTED_SETTINGS
            or field_name not in _CLI_OPTION_FIELD_NAMES
        ):
            continue
        normalized[field_name] = _json_compatible_value(
            field_name,
            value,
            resolve_paths=field_name in _PATH_OPTION_FIELDS,
        )
    return normalized


def _json_compatible_value(
    field_name: str,
    value: object,
    *,
    resolve_paths: bool,
) -> object:
    if isinstance(value, Path):
        resolved = value.expanduser()
        if resolve_paths:
            resolved = resolved.resolve()
        return str(resolved)
    if isinstance(value, tuple):
        return [
            _json_compatible_value(field_name, item, resolve_paths=False)
            for item in value
        ]
    if isinstance(value, list):
        return [
            _json_compatible_value(field_name, item, resolve_paths=False)
            for item in value
        ]
    if isinstance(value, dict):
        return {
            str(key): _json_compatible_value(field_name, item, resolve_paths=False)
            for key, item in value.items()
        }
    return value


def _cli_option_value(field_name: str, value: object) -> object:
    if field_name in _PATH_OPTION_FIELDS:
        if value is None:
            return None
        if not isinstance(value, str):
            raise LaunchError(f"Invalid stored value for {field_name}.")
        return Path(value).expanduser()
    if field_name in _SEQUENCE_OPTION_FIELDS:
        if value is None:
            return None
        if not isinstance(value, list):
            raise LaunchError(f"Invalid stored value for {field_name}.")
        return tuple(str(item) for item in value)
    if field_name in _DICT_OPTION_FIELDS:
        if value is None:
            return None
        if not isinstance(value, dict):
            raise LaunchError(f"Invalid stored value for {field_name}.")
        return {str(key): str(item) for key, item in value.items()}
    return value


def _thread_title(*, name: str | None, settings: dict[str, object]) -> str | None:
    raw_title = settings.get("title")
    if isinstance(raw_title, str) and raw_title:
        return raw_title
    return name


def _validate_thread_id(thread_id: str) -> None:
    if not _THREAD_ID_RE.fullmatch(thread_id):
        raise LaunchError(f"Invalid thread id {thread_id!r}.")


def _validate_thread_name(name: str) -> None:
    if not _THREAD_NAME_RE.fullmatch(name):
        raise LaunchError(
            "Thread name must match [A-Za-z0-9][A-Za-z0-9._-]{0,63}."
        )


def _new_thread_id() -> str:
    timestamp = _utcnow().strftime("%Y%m%dT%H%M%SZ")
    return f"thr-{timestamp}-{_random_hex()}"


def _random_hex() -> str:
    return token_hex(3)


def _count_turns(path: Path) -> int:
    try:
        content = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return 0
    except OSError as exc:
        raise LaunchError(f"Failed to read thread file {path}: {exc}") from exc
    return len(_TURN_HEADER_RE.findall(content))


def _parse_timestamp(value: object, *, file: Path) -> datetime:
    if not isinstance(value, str):
        raise LaunchError(f"Invalid timestamp in {file}.")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise LaunchError(f"Invalid timestamp in {file}: {value!r}") from exc


def _iso_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ambiguous_thread_ref(ref: str, matches: list[StoredThread]) -> LaunchError:
    lines = [f"Thread reference {ref!r} is ambiguous:"]
    for thread in matches:
        label = thread.name or "-"
        lines.append(f"- {label} / {thread.id}")
    return LaunchError("\n".join(lines))


__all__ = [
    "StoredThread",
    "ThreadStore",
    "active_thread_path",
    "cli_options_from_stored_thread",
    "overlay_cli_options",
    "stored_thread_settings_from_options",
    "thread_dir",
    "thread_ref_looks_like_path",
    "threads_root",
]
