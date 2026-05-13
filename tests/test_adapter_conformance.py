from __future__ import annotations

import pytest

from harnessbridge.adapters import get_harness, iter_harnesses
from harnessbridge.adapters.base import BaseHarness
from harnessbridge.config import HarnessExtensions
from harnessbridge.errors import LaunchError
from harnessbridge.models import HarnessCapabilities


def assert_harness_contract(harness) -> None:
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


@pytest.mark.parametrize("name", ["code", "codex", "copilot", "opencode", "pi"])
def test_builtin_adapter_conformance(name: str) -> None:
    assert_harness_contract(get_harness(name))


def test_plugin_discovery_keeps_builtin_sources() -> None:
    sources = {
        registration.name: registration.source for registration in iter_harnesses()
    }
    assert sources["code"] == "builtin"
    assert sources["codex"] == "builtin"
    assert sources["copilot"] == "builtin"
    assert sources["opencode"] == "builtin"
    assert sources["pi"] == "builtin"


class _UnsupportedAgentHarness(BaseHarness):
    name = "fake"
    executable = "fake"

    def build_command(self, prompt: str, **kwargs: object) -> list[str]:
        del prompt
        self.require_no_agent_name(kwargs.get("agent_name"))  # type: ignore[arg-type]
        return [self.executable]


def test_unsupported_option_failure_is_clear() -> None:
    with pytest.raises(LaunchError, match="does not support --agent"):
        _UnsupportedAgentHarness().build_command(
            "hello",
            agent_name="agent",
            extensions=HarnessExtensions(),
        )
