from __future__ import annotations

import importlib.abc
import sys
from pathlib import Path
from types import ModuleType

import pytest

_FIRST_PARTY_EXTENSION_ROOTS = {
    "harnessbridge_cli",
    "harnessbridge_pi",
    "harnessbridge_codex",
    "harnessbridge_opencode",
    "harnessbridge_copilot",
    "harnessbridge_custom",
}


class _CoreExtensionImportBlocker(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target: ModuleType | None = None):
        del path, target
        if fullname.partition(".")[0] in _FIRST_PARTY_EXTENSION_ROOTS:
            raise ModuleNotFoundError(
                f"First-party extension imports are blocked in core tests: {fullname}",
                name=fullname,
            )


def pytest_configure(config: pytest.Config) -> None:
    if config.getoption("markexpr") == "core":
        sys.meta_path.insert(0, _CoreExtensionImportBlocker())


def pytest_ignore_collect(collection_path: Path, config: pytest.Config) -> bool | None:
    if (
        config.getoption("markexpr") == "integration"
        and collection_path.is_file()
        and collection_path.parent.name == "tests"
        and collection_path.name in {"test_config.py", "test_supervisor.py"}
    ):
        return True
    if (
        config.getoption("markexpr") == "core"
        and collection_path.name == "integration"
        and collection_path.parent.name == "tests"
    ):
        return True
    if collection_path.is_file() and collection_path.parent.name == "tests":
        lines = collection_path.read_text(encoding="utf-8").splitlines()
        if lines and "moved to" in lines[0]:
            return True
    return None


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if "integration" in Path(str(item.path)).parts:
            item.add_marker(pytest.mark.integration)
        elif item.get_closest_marker("integration") is None:
            item.add_marker(pytest.mark.core)
