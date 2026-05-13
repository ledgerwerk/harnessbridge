from __future__ import annotations

from dataclasses import dataclass
from importlib.metadata import entry_points
from typing import cast

from harnessbridge.adapters.base import Harness
from harnessbridge.errors import UnsupportedHarnessError


def _builtin_harnesses() -> dict[str, Harness]:
    from harnessbridge.adapters.code import CodeHarness
    from harnessbridge.adapters.codex import CodexHarness
    from harnessbridge.adapters.custom import CustomHarness
    from harnessbridge.adapters.copilot import CopilotHarness
    from harnessbridge.adapters.opencode import OpenCodeHarness
    from harnessbridge.adapters.pi import PiHarness

    return {
        "code": CodeHarness(),
        "codex": CodexHarness(),
        "custom": CustomHarness(),
        "copilot": CopilotHarness(),
        "opencode": OpenCodeHarness(),
        "pi": PiHarness(),
    }


@dataclass(slots=True, frozen=True)
class HarnessRegistration:
    name: str
    harness: Harness
    source: str


def get_harness(name: str) -> Harness:
    try:
        harnesses_by_name = {
            registration.name: registration.harness for registration in iter_harnesses()
        }
        return harnesses_by_name[name]
    except KeyError as exc:
        supported = ", ".join(sorted(supported_harnesses()))
        raise UnsupportedHarnessError(
            f"Unsupported harness {name!r}. Supported harnesses: {supported}."
        ) from exc


def supported_harnesses() -> tuple[str, ...]:
    return tuple(registration.name for registration in iter_harnesses())


def iter_harnesses() -> tuple[HarnessRegistration, ...]:
    registrations: dict[str, HarnessRegistration] = {
        name: HarnessRegistration(name=name, harness=harness, source="builtin")
        for name, harness in _builtin_harnesses().items()
    }
    for registration in _plugin_registrations():
        registrations.setdefault(registration.name, registration)
    return tuple(registrations[name] for name in sorted(registrations))


def _plugin_registrations() -> tuple[HarnessRegistration, ...]:
    registrations: list[HarnessRegistration] = []
    for entry_point in entry_points(group="harnessbridge.adapters"):
        try:
            harness = _coerce_harness(entry_point.load())
        except Exception:
            continue
        registrations.append(
            HarnessRegistration(
                name=entry_point.name,
                harness=harness,
                source="plugin",
            )
        )
    return tuple(registrations)


def _coerce_harness(loaded: object) -> Harness:
    harness = loaded
    if isinstance(loaded, type):
        harness = loaded()
    elif callable(loaded) and not hasattr(loaded, "build_command"):
        harness = loaded()
    if not hasattr(harness, "name") or not hasattr(harness, "build_command"):
        raise TypeError("Harness entry point must resolve to a harness instance.")
    return cast(Harness, harness)
