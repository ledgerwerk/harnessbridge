from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


_REAL_HARNESS_EXECUTABLES = {"codex", "copilot", "opencode"}
_SUP_MOD = "harnessbridge.runtime._internal_supervisor"
_CLI_ROOT_MOD = "harnessbridge.runtime._internal_cli_root"


@pytest.fixture(autouse=True)
def block_real_harness_launches(monkeypatch: pytest.MonkeyPatch) -> None:
    def guarded_popen(command, *args, **kwargs):
        executable = _command_executable_name(command)
        if executable in _REAL_HARNESS_EXECUTABLES:
            raise AssertionError(
                f"Tests must not launch the real {executable!r} harness executable."
            )
        raise AssertionError(
            "Tests must patch "
            "harnessbridge.runtime._internal_supervisor.subprocess.Popen "
            "before launching "
            f"processes. Unexpected command: {command!r}"
        )

    monkeypatch.setattr(f"{_SUP_MOD}.subprocess.Popen", guarded_popen)


@pytest.fixture(autouse=True)
def isolate_default_config(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    config_root = tmp_path / "hbridge-home"
    missing_config = config_root / "config.toml"
    monkeypatch.setenv("HARNESSBRIDGE_HOME", str(config_root))
    monkeypatch.setattr("harnessbridge.config.DEFAULT_CONFIG_ROOT", config_root)
    monkeypatch.setattr("harnessbridge.config.DEFAULT_CONFIG_FILE", missing_config)
    monkeypatch.setattr(
        f"{_CLI_ROOT_MOD}.DEFAULT_CONFIG_FILE",
        missing_config,
    )


def _command_executable_name(command: object) -> str | None:
    if isinstance(command, list | tuple) and command:
        first = command[0]
        return Path(first).name if isinstance(first, str) else None
    if isinstance(command, str):
        return Path(command.split()[0]).name if command.split() else None
    return None
