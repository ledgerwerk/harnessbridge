from __future__ import annotations

from typing import Any, cast

from harnessbridge.errors import LaunchError
from harnessbridge.models import CaptureStrategy, SessionMode


def optional_string(data: dict[str, Any], key: str) -> str | None:
    value = data.get(key)
    if value is None:
        return None
    if isinstance(value, str):
        return value
    raise LaunchError(f"Config key {key!r} must be a string.")


def optional_number(data: dict[str, Any], key: str) -> float | None:
    value = data.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise LaunchError(f"Config key {key!r} must be a number.")
    return float(value)


def optional_int(data: dict[str, Any], key: str) -> int | None:
    value = data.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise LaunchError(f"Config key {key!r} must be an integer.")
    return int(value)


def optional_bool(data: dict[str, Any], key: str) -> bool | None:
    value = data.get(key)
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    raise LaunchError(f"Config key {key!r} must be a boolean.")


def optional_string_list(data: dict[str, Any], key: str) -> tuple[str, ...] | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, list):
        raise LaunchError(f"Config key {key!r} must be a list of strings.")
    normalized: list[str] = []
    for entry in value:
        if not isinstance(entry, str):
            raise LaunchError(f"Config key {key!r} must be a list of strings.")
        normalized.append(entry)
    return tuple(normalized)




def optional_capture_strategy(
    data: dict[str, Any],
    key: str,
) -> CaptureStrategy | None:
    value = data.get(key)
    if value is None:
        return None
    if value in {"full", "tail", "off"}:
        return cast(CaptureStrategy, value)
    raise LaunchError(f"Config key {key!r} must be one of: full, tail, off.")


def optional_session_mode(
    data: dict[str, Any],
    key: str,
) -> SessionMode | None:
    value = data.get(key)
    if value is None:
        return None
    if value in {"harnessbridge", "native"}:
        return cast(SessionMode, value)
    raise LaunchError(
        f"Config key {key!r} must be one of: harnessbridge, native."
    )


def optional_string_table(data: dict[str, Any], key: str) -> dict[str, str] | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, dict):
        raise LaunchError(f"Config key {key!r} must be a table.")
    normalized: dict[str, str] = {}
    for entry_key, entry_value in value.items():
        if not isinstance(entry_key, str) or not isinstance(entry_value, str):
            raise LaunchError(f"Config key {key!r} must be a table of string values.")
        normalized[entry_key] = entry_value
    return normalized


def require_optional_string(data: dict[str, Any], key: str, *, source: str) -> None:
    value = data.get(key)
    if value is None or isinstance(value, str):
        return
    raise LaunchError(f"Config key {key!r} must be a string in {source}")


def require_optional_number(data: dict[str, Any], key: str, *, source: str) -> None:
    value = data.get(key)
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise LaunchError(f"Config key {key!r} must be a number in {source}")


def require_optional_int(data: dict[str, Any], key: str, *, source: str) -> None:
    value = data.get(key)
    if value is None or isinstance(value, int) and not isinstance(value, bool):
        return
    raise LaunchError(f"Config key {key!r} must be an integer in {source}")


def require_optional_bool(data: dict[str, Any], key: str, *, source: str) -> None:
    value = data.get(key)
    if value is None or isinstance(value, bool):
        return
    raise LaunchError(f"Config key {key!r} must be a boolean in {source}")


def require_optional_string_list(
    data: dict[str, Any],
    key: str,
    *,
    source: str,
) -> None:
    value = data.get(key)
    if value is None:
        return
    if not isinstance(value, list):
        raise LaunchError(f"Config key {key!r} must be a list of strings in {source}")
    for entry in value:
        if not isinstance(entry, str):
            raise LaunchError(
                f"Config key {key!r} must be a list of strings in {source}"
            )


def require_optional_env_policy(data: dict[str, Any], key: str, *, source: str) -> None:
    value = data.get(key)
    if value is None:
        return
    if value in {"inherit", "clean", "allowlist"}:
        return
    raise LaunchError(
        f"Config key {key!r} must be one of inherit, clean, allowlist in {source}"
    )

def require_optional_capture_strategy(
    data: dict[str, Any],
    key: str,
    *,
    source: str,
) -> None:
    value = data.get(key)
    if value is None:
        return
    if value in {"full", "tail", "off"}:
        return
    raise LaunchError(f"Config key {key!r} must be one of full, tail, off in {source}")


def require_optional_session_mode(
    data: dict[str, Any],
    key: str,
    *,
    source: str,
) -> None:
    value = data.get(key)
    if value is None:
        return
    if value in {"harnessbridge", "native"}:
        return
    raise LaunchError(
        f"Config key {key!r} must be one of harnessbridge, native in {source}"
    )


def require_optional_string_table(
    data: dict[str, Any],
    key: str,
    *,
    source: str,
) -> None:
    value = data.get(key)
    if value is None:
        return
    if not isinstance(value, dict):
        raise LaunchError(f"Config key {key!r} must be a table in {source}")
    for entry_key, entry_value in value.items():
        if not isinstance(entry_key, str) or not isinstance(entry_value, str):
            raise LaunchError(
                f"Config key {key!r} must be a table of string values in {source}"
            )
