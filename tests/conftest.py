from __future__ import annotations

from pathlib import Path

import pytest


def pytest_ignore_collect(collection_path: Path, config: pytest.Config) -> bool | None:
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
