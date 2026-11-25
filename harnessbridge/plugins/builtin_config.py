from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, cast

from harnessbridge.config.models import ResolvedProvider, RuntimeConfig
from harnessbridge.config.provider_shared import provider_option_is_explicit
from harnessbridge.config.providers import custom_config_payload, validate_custom_config_section
from harnessbridge.errors import LaunchError
from harnessbridge.plugins.contracts import ProviderConfigHooks


@dataclass(frozen=True)
class _BuiltinConfigHooks(ProviderConfigHooks):
    name: str
    validator: Callable[..., None]
    payload_builder: Callable[[Any], Mapping[str, object] | None]
    runtime_resolver: Callable[..., Any] | None = None
    option_names: tuple[str, ...] = ()
    supported_harnesses: tuple[str, ...] = ()
    provider_label: str = ""

    def validate(self, section: Mapping[str, object], *, source: str) -> None:
        self.validator(dict(section), source=source, required=True)

    def validate_options(
        self,
        explicit: Mapping[str, object],
        *,
        selected_harness: str | None,
    ) -> None:
        if selected_harness in self.supported_harnesses:
            return
        if not any(
            provider_option_is_explicit(explicit.get(name))
            for name in self.option_names
        ):
            return
        target = " or ".join(f"--harness {name}" for name in self.supported_harnesses)
        raise LaunchError(f"{self.provider_label}-specific options require {target}.")

    def resolve(
        self,
        *,
        section: Mapping[str, object],
        explicit: Mapping[str, object],
        runtime_config: RuntimeConfig,
        context: Mapping[str, object],
    ) -> tuple[ResolvedProvider, RuntimeConfig] | None:
        if self.runtime_resolver is None:
            return None
        return cast(
            tuple[ResolvedProvider, RuntimeConfig] | None,
            self.runtime_resolver(
                selected_harness_config=dict(section),
                runtime_config=runtime_config,
                **dict(context),
            ),
        )

    def payload(self, resolved: object | None) -> Mapping[str, object] | None:
        return self.payload_builder(cast(Any, resolved))

    def apply_spec(
        self,
        spec: object,
        common_kwargs: dict[str, object],
    ) -> None:
        profile = getattr(spec, "provider_profile", None) or getattr(spec, "profile", None)
        if profile:
            common_kwargs["custom_profile"] = profile


def builtin_config_hooks() -> dict[str, ProviderConfigHooks]:
    from harnessbridge.config.resolver import _resolve_custom_extensions

    return {
        "custom": _BuiltinConfigHooks(
            "custom",
            validate_custom_config_section,
            custom_config_payload,
            _resolve_custom_extensions,
            option_names=("custom_profile",),
            supported_harnesses=("custom",),
            provider_label="Custom",
        ),
    }
