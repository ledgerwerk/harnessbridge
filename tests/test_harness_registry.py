from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from harnessbridge.adapters import get_harness, iter_harnesses, supported_harnesses
from harnessbridge.adapters.base import BaseHarness
from harnessbridge.errors import UnsupportedHarnessError
from harnessbridge.plugins.contracts import PLUGIN_API_VERSION, ProviderPlugin
from harnessbridge.plugins.registry import (
    get_plugin,
    iter_harness_registrations,
    load_failures,
)


class PluginHarness(BaseHarness):
    name = "plugin"
    executable = "plugin"

    def build_command(self, prompt: str, **kwargs: object) -> list[str]:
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
        "harnessbridge.plugins.registry._entry_points", lambda group: entries[group]
    )

    registrations = {
        registration.name: registration for registration in iter_harnesses()
    }

    assert "pi" not in registrations
    assert registrations["plugin"].source == "plugin"
    assert registrations["legacy"].source == "plugin"
    assert get_harness("plugin").name == "plugin"
    assert supported_harnesses() == tuple(sorted(registrations))


def test_registry_reports_broken_duplicate_and_incompatible_plugins(
    monkeypatch,
) -> None:
    duplicate = ProviderPlugin(PLUGIN_API_VERSION, "copilot", PluginHarness)
    incompatible = ProviderPlugin(
        PLUGIN_API_VERSION + 1, "wrong-version", PluginHarness
    )
    entries = {
        "harnessbridge.providers": [
            DummyEntryPoint("copilot", lambda: duplicate),
            DummyEntryPoint("copilot", lambda: duplicate),
            DummyEntryPoint("wrong-version", lambda: incompatible),
            DummyEntryPoint("broken", RuntimeError("broken import")),
        ],
        "harnessbridge.adapters": [],
    }
    monkeypatch.setattr(
        "harnessbridge.plugins.registry._entry_points", lambda group: entries[group]
    )

    failures = {failure.name: failure for failure in load_failures()}

    assert failures["copilot"].error_type == "ValueError"
    assert "Duplicate provider" in failures["copilot"].message
    assert failures["wrong-version"].error_type == "ValueError"
    assert "API version 2 is incompatible" in failures["wrong-version"].message
    assert failures["broken"].error_type == "RuntimeError"
    assert failures["broken"].message == "broken import"


def test_unknown_provider_reports_installed_provider_names() -> None:
    with pytest.raises(UnsupportedHarnessError, match="Unsupported harness 'missing'"):
        get_harness("missing")


def test_registry_preserves_entry_point_metadata_and_defers_factory(
    monkeypatch,
) -> None:
    factory_calls: list[str] = []

    def make_harness() -> PluginHarness:
        factory_calls.append("called")
        return PluginHarness()

    plugin = ProviderPlugin(PLUGIN_API_VERSION, "fixture", make_harness)
    entry_point = DummyEntryPoint("fixture", plugin, "fixture.plugin:get_plugin")
    entry_point.dist = SimpleNamespace(name="fixture-provider")
    entries = {
        "harnessbridge.providers": [entry_point],
        "harnessbridge.adapters": [],
    }
    monkeypatch.setattr(
        "harnessbridge.plugins.registry._entry_points", lambda group: entries[group]
    )

    registration = next(
        item for item in iter_harness_registrations() if item.name == "fixture"
    )
    assert registration.entry_point == "fixture.plugin:get_plugin"
    assert registration.distribution == "fixture-provider"
    assert factory_calls == []

    assert get_plugin("fixture").harness_factory().name == "plugin"
    assert factory_calls == ["called"]


def test_core_import_does_not_load_provider_entry_points_or_implementations() -> None:
    code = """
import importlib.metadata
import sys

calls = []
original_entry_points = importlib.metadata.entry_points

def tracked_entry_points(*args, **kwargs):
    calls.append(None)
    return original_entry_points(*args, **kwargs)

importlib.metadata.entry_points = tracked_entry_points
import harnessbridge

assert not calls
provider_prefixes = (
    'harnessbridge_pi', 'harnessbridge_codex', 'harnessbridge_opencode',
    'harnessbridge_copilot', 'harnessbridge_custom',
)
assert not any(name.startswith(provider_prefixes) for name in sys.modules)
"""
    subprocess.run(
        [sys.executable, "-c", code],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
    )
