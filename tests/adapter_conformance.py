from __future__ import annotations

import pytest

from harnessbridge.adapters.base import Harness
from harnessbridge.config import HarnessExtensions
from harnessbridge.models import HarnessCapabilities


def assert_harness_contract(harness: Harness) -> None:
    assert isinstance(harness.name, str)
    assert harness.name
    assert isinstance(harness.executable, str)
    assert isinstance(harness.capabilities(), HarnessCapabilities)

    try:
        command = harness.build_command(
            "hello 'quoted' world",
            model="test-model",
            live_output=False,
            structured_output=False,
            final_message_path=None,
            extensions=HarnessExtensions(disable_extensions=True),
        )
    except Exception as exc:  # noqa: BLE001
        pytest.fail(f"{harness.name} failed conformance command construction: {exc}")

    assert command
    assert all(isinstance(part, str) for part in command)
