from __future__ import annotations

import importlib

import pytest


def test_opencode_session_facade_fails_with_migration_hint() -> None:
    with pytest.raises(ImportError, match="harnessbridge_opencode.sessions"):
        importlib.import_module("harnessbridge.adapters.opencode_sessions")


@pytest.mark.parametrize(
    ("module", "migration_target"),
    [
        ("harnessbridge.adapters.codex", "harnessbridge_codex.harness"),
        ("harnessbridge.config.provider_pi", "harnessbridge_pi.config"),
        ("harnessbridge.cli", "harnessbridge-cli"),
        (
            "harnessbridge.runtime.provider_run_dispatch",
            "harnessbridge_cli.provider_run_dispatch",
        ),
        ("harnessbridge.shell", "harnessbridge-cli"),
        ("harnessbridge.thread_store", "harnessbridge_cli.thread_store"),
    ],
)
def test_retired_core_module_fails_with_migration_target(
    module: str, migration_target: str
) -> None:
    with pytest.raises(ImportError) as exc_info:
        importlib.import_module(module)
    assert migration_target in str(exc_info.value)
