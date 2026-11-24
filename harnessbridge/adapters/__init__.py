from __future__ import annotations

from dataclasses import dataclass

from harnessbridge.adapters.base import Harness
from harnessbridge.errors import UnsupportedHarnessError


@dataclass(slots=True, frozen=True)
class HarnessRegistration:
    name: str
    harness: Harness
    source: str


def get_harness(name: str) -> Harness:
    from harnessbridge.plugins.registry import get_harness as registry_get_harness

    return registry_get_harness(name)


def supported_harnesses() -> tuple[str, ...]:
    from harnessbridge.plugins.registry import installed_harnesses

    return installed_harnesses()


def iter_harnesses() -> tuple[HarnessRegistration, ...]:
    from harnessbridge.plugins.registry import iter_harness_registrations

    return tuple(
        HarnessRegistration(
            name=registration.name,
            harness=registration.harness_factory(),
            source=registration.source,
        )
        for registration in iter_harness_registrations()
    )


__all__ = [
    "HarnessRegistration",
    "UnsupportedHarnessError",
    "get_harness",
    "iter_harnesses",
    "supported_harnesses",
]
