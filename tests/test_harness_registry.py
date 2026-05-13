from __future__ import annotations

from harnessbridge.adapters import get_harness, iter_harnesses, supported_harnesses
from harnessbridge.adapters.base import BaseHarness


class PluginHarness(BaseHarness):
    name = "plugin"
    executable = "plugin"

    def build_command(self, prompt: str, **kwargs) -> list[str]:
        del kwargs
        return [self.executable, prompt]


class DummyEntryPoint:
    def __init__(self, name: str, loaded: object) -> None:
        self.name = name
        self._loaded = loaded

    def load(self) -> object:
        return self._loaded


def test_iter_harnesses_includes_plugins(monkeypatch) -> None:
    monkeypatch.setattr(
        "harnessbridge.adapters.entry_points",
        lambda group: [DummyEntryPoint("plugin", PluginHarness)],
    )

    registrations = {
        registration.name: registration for registration in iter_harnesses()
    }

    assert "code" in registrations
    assert "codex" in registrations
    assert "pi" in registrations
    assert registrations["plugin"].source == "plugin"
    assert supported_harnesses()[-1] == "plugin"
    assert get_harness("plugin").name == "plugin"


def test_builtin_harnesses_win_name_collisions(monkeypatch) -> None:
    monkeypatch.setattr(
        "harnessbridge.adapters.entry_points",
        lambda group: [
            DummyEntryPoint("code", PluginHarness),
            DummyEntryPoint("codex", PluginHarness),
        ],
    )

    registrations = {
        registration.name: registration for registration in iter_harnesses()
    }

    assert registrations["code"].source == "builtin"
    assert get_harness("code").name == "code"
    assert registrations["codex"].source == "builtin"
    assert get_harness("codex").name == "codex"
