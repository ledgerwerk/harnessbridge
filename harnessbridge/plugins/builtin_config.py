from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from harnessbridge.config.provider_shared import provider_option_is_explicit
from harnessbridge.config.providers import (
    codex_config_payload,
    copilot_config_payload,
    custom_config_payload,
    opencode_config_payload,
    pi_config_payload,
    validate_codex_config_section,
    validate_copilot_config_section,
    validate_custom_config_section,
    validate_opencode_config_section,
    validate_pi_config_section,
)
from harnessbridge.errors import LaunchError
from harnessbridge.plugins.contracts import ProviderConfigHooks


@dataclass(frozen=True)
class _BuiltinConfigHooks(ProviderConfigHooks):
    name: str
    validator: Callable[..., None]
    payload_builder: Callable[[object | None], Mapping[str, object] | None]
    runtime_resolver: Callable[..., object] | None = None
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
        runtime_config: object,
        context: object,
    ) -> object | None:
        if self.runtime_resolver is None:
            return None
        return self.runtime_resolver(
            selected_harness_config=dict(section),
            runtime_config=runtime_config,
            **dict(context),
        )

    def payload(self, resolved: object | None) -> Mapping[str, object] | None:
        return self.payload_builder(resolved)

    def apply_spec(
        self,
        spec: object,
        common_kwargs: dict[str, object],
    ) -> None:
        _apply_provider_profile(self.name, spec, common_kwargs)
        _apply_tool_policy(self.name, spec, common_kwargs)
        _apply_access_policy(self.name, spec, common_kwargs)


def _apply_provider_profile(
    name: str, spec: object, common_kwargs: dict[str, object]
) -> None:
    provider_profile = getattr(spec, "provider_profile", None)
    profile = getattr(spec, "profile", None)
    if (
        provider_profile is None
        and profile
        and name in {"codex", "code", "copilot", "custom"}
    ):
        provider_profile = profile
    if not provider_profile:
        return
    if name in {"codex", "code"}:
        common_kwargs["codex_profile"] = provider_profile
    elif name == "copilot":
        common_kwargs["copilot_permission_preset"] = provider_profile
    elif name == "custom":
        common_kwargs["custom_profile"] = provider_profile


def _apply_tool_policy(
    name: str, spec: object, common_kwargs: dict[str, object]
) -> None:
    provider = getattr(spec, "provider", None)
    thinking = getattr(spec, "thinking", None)
    if name == "pi":
        if provider:
            common_kwargs["pi_provider"] = provider
        if thinking:
            common_kwargs["pi_thinking"] = thinking

    tool_policy = getattr(spec, "tool_policy", None)
    allow_tools = getattr(spec, "allow_tools", None)
    if allow_tools is None and tool_policy is not None:
        allow_tools = tool_policy.enabled
    if name == "pi" and isinstance(allow_tools, bool):
        common_kwargs["pi_no_tools"] = not allow_tools
    if name == "copilot" and tool_policy is not None:
        if tool_policy.allow:
            common_kwargs["copilot_allow_tools"] = tuple(tool_policy.allow)
        if tool_policy.deny:
            common_kwargs["copilot_deny_tools"] = tuple(tool_policy.deny)


def _apply_access_policy(
    name: str, spec: object, common_kwargs: dict[str, object]
) -> None:
    access = getattr(spec, "access", None)
    if access is None:
        return
    if name in {"codex", "code"}:
        if access.sandbox is not None:
            common_kwargs["codex_sandbox"] = access.sandbox
        add_dirs = tuple(
            str(path) for path in (*access.write_roots, *access.extra_write_roots)
        )
        if add_dirs:
            common_kwargs["codex_add_dirs"] = add_dirs
        if access.danger_bypass:
            common_kwargs["codex_dangerously_bypass_approvals_and_sandbox"] = True
    elif name == "copilot":
        approval = access.approval or access.permissions_profile
        if approval is not None:
            common_kwargs["copilot_permission_preset"] = approval
        if access.allow_all_paths is not None:
            common_kwargs["copilot_allow_all_paths"] = access.allow_all_paths
        if access.allow_urls:
            common_kwargs["copilot_allow_urls"] = tuple(access.allow_urls)
        if access.deny_urls:
            common_kwargs["copilot_deny_urls"] = tuple(access.deny_urls)
    elif name == "opencode":
        permission_payload: dict[str, object] = {}
        if access.sandbox is not None:
            permission_payload["sandbox"] = access.sandbox
        if access.approval is not None:
            permission_payload["approval"] = access.approval
        if access.network is not None:
            permission_payload["network"] = access.network
        if access.permissions_profile is not None:
            permission_payload["profile"] = access.permissions_profile
        if permission_payload:
            common_kwargs["opencode_permission_json"] = json.dumps(
                permission_payload, separators=(",", ":"), sort_keys=True
            )


def builtin_config_hooks() -> dict[str, ProviderConfigHooks]:
    from harnessbridge.config.resolver import (
        _resolve_codex_extensions,
        _resolve_copilot_extensions,
        _resolve_custom_extensions,
        _resolve_opencode_extensions,
        _resolve_pi_extensions,
    )

    codex_options = (
        "codex_sandbox",
        "codex_profile",
        "codex_add_dirs",
        "codex_config_overrides",
        "codex_dangerously_bypass_approvals_and_sandbox",
    )
    copilot_options = (
        "copilot_permission_preset",
        "copilot_add_dirs",
        "copilot_allow_all_paths",
        "copilot_allow_tools",
        "copilot_deny_tools",
        "copilot_allow_urls",
        "copilot_deny_urls",
        "copilot_allow_all_urls",
        "copilot_continue",
        "copilot_resume",
    )
    opencode_options = (
        "opencode_auto_title",
        "opencode_title_prefix",
        "opencode_disable_prune",
        "opencode_disable_autocompact",
        "opencode_disable_claude_code_skills",
        "opencode_disable_default_plugins",
        "opencode_permission_json",
    )
    pi_options = (
        "pi_provider",
        "pi_thinking",
        "pi_tools",
        "pi_no_tools",
        "pi_session_dir",
        "pi_continue",
        "pi_resume",
        "pi_offline",
    )
    return {
        "code": _BuiltinConfigHooks(
            "code",
            validate_codex_config_section,
            codex_config_payload,
            _resolve_codex_extensions,
            option_names=codex_options,
            supported_harnesses=("codex", "code"),
            provider_label="Codex",
        ),
        "codex": _BuiltinConfigHooks(
            "codex",
            validate_codex_config_section,
            codex_config_payload,
            _resolve_codex_extensions,
            option_names=codex_options,
            supported_harnesses=("codex", "code"),
            provider_label="Codex",
        ),
        "copilot": _BuiltinConfigHooks(
            "copilot",
            validate_copilot_config_section,
            copilot_config_payload,
            _resolve_copilot_extensions,
            option_names=copilot_options,
            supported_harnesses=("copilot",),
            provider_label="Copilot",
        ),
        "custom": _BuiltinConfigHooks(
            "custom",
            validate_custom_config_section,
            custom_config_payload,
            _resolve_custom_extensions,
            option_names=("custom_profile",),
            supported_harnesses=("custom",),
            provider_label="Custom",
        ),
        "opencode": _BuiltinConfigHooks(
            "opencode",
            validate_opencode_config_section,
            opencode_config_payload,
            _resolve_opencode_extensions,
            option_names=opencode_options,
            supported_harnesses=("opencode",),
            provider_label="OpenCode",
        ),
        "pi": _BuiltinConfigHooks(
            "pi",
            validate_pi_config_section,
            pi_config_payload,
            _resolve_pi_extensions,
            option_names=pi_options,
            supported_harnesses=("pi",),
            provider_label="PI",
        ),
    }
