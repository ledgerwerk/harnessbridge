from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Protocol

if TYPE_CHECKING:
    from harnessbridge.adapters.base import Harness
    from harnessbridge.config.models import ResolvedProvider, RuntimeConfig
    from harnessbridge.requests import AccessPolicy
PLUGIN_API_VERSION = 1


class ProviderConfigHooks(Protocol):
    def validate(self, section: Mapping[str, object], *, source: str) -> None: ...

    def resolve(
        self,
        *,
        section: Mapping[str, object],
        explicit: Mapping[str, object],
        runtime_config: RuntimeConfig,
        context: Mapping[str, object],
    ) -> tuple[ResolvedProvider, RuntimeConfig] | None: ...

    def payload(self, resolved: object | None) -> Mapping[str, object] | None: ...

    def apply_spec(self, spec: object, provider_options: dict[str, object]) -> None: ...

    def validate_options(
        self,
        explicit: Mapping[str, object],
        *,
        selected_harness: str | None,
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class ProviderValidationIssue:
    level: Literal["warn", "error"]
    code: str
    message: str
    field: str | None = None


class ProviderAccessPolicyHooks(Protocol):
    def validate_access_policy(
        self,
        access: AccessPolicy,
        *,
        harness: str,
    ) -> tuple[ProviderValidationIssue, ...]: ...


class ProviderEventHooks(Protocol):
    def matches(self, payload: Mapping[str, object]) -> bool: ...

    def normalize_structured_event(
        self, payload: Mapping[str, object]
    ) -> Mapping[str, object] | None: ...

    def normalize_live_event(
        self, payload: Mapping[str, object]
    ) -> Mapping[str, object] | None: ...

    def extract_assistant_text(self, payload: Mapping[str, object]) -> str | None: ...

    def append_text_chunk(self, items: list[str], value: str) -> bool: ...


class ProviderSession(Protocol):
    @property
    def session_id(self) -> str: ...

    @property
    def title(self) -> str: ...


class ProviderSessionBackend(Protocol):
    def list_sessions(self) -> Sequence[ProviderSession]: ...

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
    events: ProviderEventHooks | None = None
    utilities: object | None = None
    launch_error_fallback: Callable[..., list[str] | None] | None = None
    doctor_checks: Callable[..., list[object]] | None = None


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
