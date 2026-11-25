from __future__ import annotations

from harnessbridge.adapters import get_harness, iter_harnesses, supported_harnesses
from harnessbridge.adapters.base import BaseHarness
from harnessbridge.plugins.contracts import PLUGIN_API_VERSION, ProviderPlugin
from harnessbridge.plugins.registry import load_failures


class PluginHarness(BaseHarness):
    name = "plugin"
    executable = "plugin"

    def build_command(self, prompt: str, **kwargs) -> list[str]:
        del kwargs
        return [self.executable, prompt]


class DummyEntryPoint:
    def __init__(
        self, name: str, loaded: object, value: str = "module:factory"
    ) -> None:
        self.name = name
        self.value = value
        self.dist = None
        self._loaded = loaded

    def load(self) -> object:
        if isinstance(self._loaded, Exception):
            raise self._loaded
        return self._loaded


def test_registry_discovers_provider_and_legacy_entry_points(monkeypatch) -> None:
    entries = {
        "harnessbridge.providers": [
            DummyEntryPoint(
                "plugin",
                lambda: ProviderPlugin(PLUGIN_API_VERSION, "plugin", PluginHarness),
            )
        ],
        "harnessbridge.adapters": [
            DummyEntryPoint("legacy", PluginHarness),
        ],
    }
    monkeypatch.setattr(
        "harnessbridge.plugins.registry._entry_points",
        lambda group: entries[group],
    )

    registrations = {
        registration.name: registration for registration in iter_harnesses()
    }

    assert "pi" not in registrations
    assert registrations["plugin"].source == "plugin"
    assert registrations["legacy"].source == "plugin"
    assert get_harness("plugin").name == "plugin"
    assert supported_harnesses() == tuple(sorted(registrations))


def test_registry_reports_plugin_load_and_duplicate_failures(monkeypatch) -> None:
    duplicate = ProviderPlugin(PLUGIN_API_VERSION, "copilot", PluginHarness)
    entries = {
        "harnessbridge.providers": [
            DummyEntryPoint("copilot", lambda: duplicate),
            DummyEntryPoint("copilot", lambda: duplicate),
            DummyEntryPoint("broken", RuntimeError("broken import")),
        ],
        "harnessbridge.adapters": [],
    }
    monkeypatch.setattr(
        "harnessbridge.plugins.registry._entry_points",
        lambda group: entries[group],
    )

    failures = {failure.name: failure for failure in load_failures()}

    assert failures["copilot"].error_type == "ValueError"
    assert "Duplicate provider" in failures["copilot"].message
    assert failures["broken"].error_type == "RuntimeError"
    assert failures["broken"].message == "broken import"
