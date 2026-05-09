from __future__ import annotations

from pathlib import Path

from harnessbridge.errors import HarnessError


def resolve_cli_env(
    *,
    env_file: Path | None,
    env_items: tuple[str, ...],
) -> dict[str, str] | None:
    resolved_env: dict[str, str] = {}
    if env_file is not None:
        resolved_env.update(read_env_file(env_file))
    resolved_env.update(parse_env_items(env_items))
    return resolved_env or None


def parse_env_items(items: tuple[str, ...]) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for item in items:
        key, value = parse_env_assignment(item, source="--env")
        parsed[key] = value
    return parsed


def read_env_file(path: Path) -> dict[str, str]:
    try:
        contents = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise HarnessError(f"Failed to read env file {path}: {exc}") from exc

    parsed: dict[str, str] = {}
    for line_number, line in enumerate(contents.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        key, value = parse_env_assignment(
            stripped,
            source=f"{path}:{line_number}",
        )
        parsed[key] = value
    return parsed


def parse_env_assignment(item: str, *, source: str) -> tuple[str, str]:
    key, separator, value = item.partition("=")
    if not separator or not key:
        raise HarnessError(f"Invalid environment assignment in {source}: {item!r}")
    return key, value
