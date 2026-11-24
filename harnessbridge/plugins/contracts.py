from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from harnessbridge.adapters.base import Harness

PLUGIN_API_VERSION = 1


class ProviderConfigHooks(Protocol):
    def validate(self, section: Mapping[str, object], *, source: str) -> None: ...

    def resolve(
        self,
        *,
        section: Mapping[str, object],
        explicit: Mapping[str, object],
        runtime_config: object,
        context: object,
    ) -> object | None: ...

    def payload(self, resolved: object | None) -> Mapping[str, object] | None: ...

    def apply_spec(self, spec: object, common_kwargs: dict[str, object]) -> None: ...

    def validate_options(
        self,
        explicit: Mapping[str, object],
        *,
        selected_harness: str | None,
    ) -> None: ...


class ProviderSessionBackend(Protocol):
    def list_sessions(self) -> list[object]: ...

    def delete_session(self, session_id: str) -> None: ...


class ProviderLifecycleHooks(Protocol):
    def cleanup_after_run(self, *, prepared: object, result: object) -> object: ...


@dataclass(frozen=True)
class ProviderPlugin:
    api_version: int
    name: str
    harness_factory: Callable[[], Harness]
    config: ProviderConfigHooks | None = None
    sessions_factory: Callable[[], ProviderSessionBackend] | None = None
    lifecycle: ProviderLifecycleHooks | None = None


@dataclass(frozen=True)
class PluginLoadFailure:
    name: str
    entry_point: str
    distribution: str | None
    error_type: str
    message: str


@dataclass(frozen=True)
class PluginRegistration:
    plugin: ProviderPlugin
    source: str
    entry_point: str | None = None
    distribution: str | None = None

    @property
    def name(self) -> str:
        return self.plugin.name

    @property
    def harness_factory(self) -> Callable[[], Harness]:
        return self.plugin.harness_factory
