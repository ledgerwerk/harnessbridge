from __future__ import annotations

from collections.abc import Callable, Iterable
from importlib.metadata import EntryPoint, entry_points
from typing import cast

from harnessbridge.adapters.base import Harness
from harnessbridge.errors import UnsupportedHarnessError
from harnessbridge.plugins.contracts import (
    PLUGIN_API_VERSION,
    PluginLoadFailure,
    PluginRegistration,
    ProviderPlugin,
)


def _builtin_plugins() -> tuple[ProviderPlugin, ...]:
    from harnessbridge.adapters.code import CodeHarness
    from harnessbridge.plugins.builtin_config import builtin_config_hooks

    config_hooks = builtin_config_hooks()
    from harnessbridge.adapters.codex import CodexHarness
    from harnessbridge.adapters.copilot import CopilotHarness
    from harnessbridge.adapters.custom import CustomHarness
    from harnessbridge.adapters.opencode import OpenCodeHarness

    return tuple(
        ProviderPlugin(
            PLUGIN_API_VERSION,
            name,
            factory,
            config=config_hooks.get(name),
        )
        for name, factory in (
            ("code", CodeHarness),
            ("codex", CodexHarness),
            ("custom", CustomHarness),
            ("copilot", CopilotHarness),
            ("opencode", OpenCodeHarness),
        )
    )


def _entry_points(group: str) -> Iterable[EntryPoint]:
    return entry_points(group=group)


def _distribution_name(entry_point: EntryPoint) -> str | None:
    distribution = getattr(entry_point, "dist", None)
    return getattr(distribution, "name", None)


def _failure(entry_point: EntryPoint, error: Exception) -> PluginLoadFailure:
    return PluginLoadFailure(
        name=entry_point.name,
        entry_point=entry_point.value,
        distribution=_distribution_name(entry_point),
        error_type=type(error).__name__,
        message=str(error),
    )


def _coerce_legacy_harness(loaded: object) -> Harness:
    harness: object = loaded
    if (
        isinstance(loaded, type)
        or callable(loaded)
        and not hasattr(loaded, "build_command")
    ):
        harness = loaded()
    if not hasattr(harness, "name") or not hasattr(harness, "build_command"):
        raise TypeError(
            "Legacy harness entry point must resolve to a harness instance."
        )
    return cast(Harness, harness)
def _fixed_harness_factory(harness: Harness) -> Callable[[], Harness]:
    return lambda: harness




def _load_registry() -> tuple[
    tuple[PluginRegistration, ...], tuple[PluginLoadFailure, ...]
]:
    registrations: dict[str, PluginRegistration] = {
        plugin.name: PluginRegistration(plugin=plugin, source="builtin")
        for plugin in _builtin_plugins()
    }
    failures: list[PluginLoadFailure] = []

    for group in ("harnessbridge.providers", "harnessbridge.adapters"):
        for entry_point in _entry_points(group):
            try:
                loaded = entry_point.load()
                if group == "harnessbridge.providers":
                    plugin = (
                        loaded()
                        if callable(loaded) and not isinstance(loaded, ProviderPlugin)
                        else loaded
                    )
                    if not isinstance(plugin, ProviderPlugin):
                        raise TypeError(
                            "Provider entry point must return ProviderPlugin."
                        )
                    if plugin.api_version != PLUGIN_API_VERSION:
                        raise ValueError(
                            f"Plugin API version {plugin.api_version} is incompatible; "
                            f"core requires {PLUGIN_API_VERSION}."
                        )
                else:
                    harness = _coerce_legacy_harness(loaded)
                    plugin = ProviderPlugin(
                        api_version=PLUGIN_API_VERSION,
                        name=entry_point.name,
                        harness_factory=_fixed_harness_factory(harness),
                    )
                if plugin.name in registrations:
                    existing = registrations[plugin.name]
                    if (
                        existing.source == "builtin"
                        and group == "harnessbridge.adapters"
                    ):
                        continue
                    raise ValueError(f"Duplicate provider name {plugin.name!r}.")
                registrations[plugin.name] = PluginRegistration(
                    plugin=plugin,
                    source="plugin",
                    entry_point=entry_point.value,
                    distribution=_distribution_name(entry_point),
                )
            except Exception as error:  # noqa: BLE001
                failures.append(_failure(entry_point, error))

    return (
        tuple(registrations[name] for name in sorted(registrations)),
        tuple(failures),
    )


def iter_plugins() -> tuple[ProviderPlugin, ...]:
    registrations, _ = _load_registry()
    return tuple(registration.plugin for registration in registrations)


def installed_harnesses() -> tuple[str, ...]:
    return tuple(plugin.name for plugin in iter_plugins())


def load_failures() -> tuple[PluginLoadFailure, ...]:
    return _load_registry()[1]


def get_plugin(name: str) -> ProviderPlugin:
    registrations, failures = _load_registry()
    for registration in registrations:
        if registration.name == name:
            return registration.plugin
    supported = ", ".join(registration.name for registration in registrations)
    detail = next((failure for failure in failures if failure.name == name), None)
    if detail is not None:
        message = (
            f"Provider plugin {name!r} failed to load from {detail.entry_point!r} "
            f"({detail.error_type}: {detail.message})."
        )
    else:
        message = (
            f"Unsupported harness {name!r}. Provider plugin is not installed. "
            f"Installed providers: {supported}."
        )
    raise UnsupportedHarnessError(message)


def get_harness(name: str) -> Harness:
    return get_plugin(name).harness_factory()


def iter_harness_registrations() -> tuple[PluginRegistration, ...]:
    return _load_registry()[0]
