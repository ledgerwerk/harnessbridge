from __future__ import annotations

import os
from pathlib import Path

HARNESSBRIDGE_HOME_ENV = "HARNESSBRIDGE_HOME"
HARNESSBRIDGE_SESSION_LEDGER_ENV = "HARNESSBRIDGE_SESSION_LEDGER"
_DEFAULT_HOME = Path("~/.harnessbridge").expanduser()


def harnessbridge_home() -> Path:
    configured = os.environ.get(HARNESSBRIDGE_HOME_ENV)
    if configured:
        return Path(configured).expanduser().resolve()
    return _DEFAULT_HOME


def config_file() -> Path:
    return harnessbridge_home() / "config.toml"


def profiles_dir() -> Path:
    return harnessbridge_home() / "profiles"


def commands_dir() -> Path:
    return harnessbridge_home() / "commands"


def sessions_dir() -> Path:
    return harnessbridge_home() / "sessions"


def session_runs_dir() -> Path:
    return sessions_dir() / "runs"


def session_index_path() -> Path:
    return sessions_dir() / "index.jsonl"


def toktrail_export_dir() -> Path:
    return harnessbridge_home() / "toktrail" / "harnessbridge"


def display_path(path: str | Path) -> str:
    resolved = Path(path).expanduser()
    home = Path.home()
    try:
        relative = resolved.relative_to(home)
    except ValueError:
        return str(resolved)
    if not relative.parts:
        return "~"
    return f"~/{relative.as_posix()}"
