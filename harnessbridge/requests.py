from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any, Literal

CapturePolicy = Literal["standard", "minimal", "off"]
SessionPolicy = Literal["auto", "keep", "discard"]
AccessSandbox = Literal["read-only", "workspace-write", "danger-full-access"]
ApprovalPolicy = Literal["untrusted", "on-request", "never"]


@dataclass(slots=True, frozen=True)
class RunRequest:
    prompt: str
    timeout: float | timedelta | None = None
    session: str | None = None
    session_policy: SessionPolicy = "auto"
    capture: CapturePolicy = "standard"
    title: str | None = None
    workspace_roots: tuple[Path, ...] = ()
    read_roots: tuple[Path, ...] = ()
    write_roots: tuple[Path, ...] = ()
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass(slots=True, frozen=True)
class ToolPolicy:
    enabled: bool | None = None
    allow: tuple[str, ...] = ()
    deny: tuple[str, ...] = ()


@dataclass(slots=True, frozen=True)
class ExtensionPolicy:
    enabled: bool | None = None


@dataclass(slots=True, frozen=True)
class AccessPolicy:
    sandbox: AccessSandbox | None = None
    approval: ApprovalPolicy | None = None
    network: bool | None = None
    read_roots: tuple[Path, ...] = ()
    write_roots: tuple[Path, ...] = ()
    extra_write_roots: tuple[Path, ...] = ()
    allow_all_paths: bool | None = None
    allow_urls: tuple[str, ...] = ()
    deny_urls: tuple[str, ...] = ()


@dataclass(slots=True, frozen=True)
class HarnessRunSpec:
    harness: str
    profile: str | None = None
    provider_profile: str | None = None
    model: str | None = None
    provider: str | None = None
    thinking: str | None = None
    variant: str | None = None
    agent_name: str | None = None
    allow_tools: bool | None = None
    allow_extensions: bool | None = None
    tool_policy: ToolPolicy | None = None
    extension_policy: ExtensionPolicy | None = None
    cwd: str | Path | None = None
    timeout: float | None = None
    session_mode: str | None = None
    title: str | None = None
    env: dict[str, str] = field(default_factory=dict)
    config_file: str | Path | None = None
    access: AccessPolicy | None = None
    read_roots: tuple[Path, ...] = ()
    write_roots: tuple[Path, ...] = ()
    metadata: dict[str, object] = field(default_factory=dict)
    provider_options: dict[str, Any] = field(default_factory=dict)


def runtime_kwargs_from_spec(spec: HarnessRunSpec) -> dict[str, Any]:
    harness = spec.harness.strip()
    kwargs: dict[str, Any] = {"harness": harness}
    if spec.model is not None:
        kwargs["model"] = spec.model
    if spec.variant is not None:
        kwargs["variant"] = spec.variant
    if spec.agent_name is not None:
        kwargs["agent_name"] = spec.agent_name
    if spec.cwd is not None:
        kwargs["cwd"] = str(spec.cwd)
    if spec.timeout is not None:
        kwargs["timeout"] = spec.timeout
    if spec.session_mode is not None:
        kwargs["session_mode"] = spec.session_mode
    if spec.config_file is not None:
        kwargs["config_file"] = str(spec.config_file)
    if spec.title is not None:
        kwargs["title"] = spec.title
    if spec.env:
        kwargs["env"] = dict(spec.env)
    if spec.read_roots:
        kwargs["read_roots"] = tuple(str(path) for path in spec.read_roots)
    if spec.write_roots:
        kwargs["write_roots"] = tuple(str(path) for path in spec.write_roots)
    if spec.metadata:
        kwargs["metadata"] = dict(spec.metadata)

    if spec.profile:
        kwargs["config_profile"] = spec.profile
    _apply_provider_profile_mapping(spec, harness=harness, kwargs=kwargs)

    if spec.provider and harness == "pi":
        kwargs["pi_provider"] = spec.provider
    if spec.thinking and harness == "pi":
        kwargs["pi_thinking"] = spec.thinking

    _apply_extension_policy(spec, kwargs=kwargs)
    _apply_tool_policy(spec, harness=harness, kwargs=kwargs)
    _apply_access_policy(spec, harness=harness, kwargs=kwargs)

    if spec.provider_options:
        kwargs.update(spec.provider_options)
    return kwargs


def _apply_provider_profile_mapping(
    spec: HarnessRunSpec,
    *,
    harness: str,
    kwargs: dict[str, Any],
) -> None:
    provider_profile = spec.provider_profile
    if (
        provider_profile is None
        and spec.profile
        and harness
        in {
            "codex",
            "copilot",
            "custom",
        }
    ):
        provider_profile = spec.profile
    if not provider_profile:
        return
    if harness == "codex":
        kwargs["codex_profile"] = provider_profile
    elif harness == "copilot":
        kwargs["copilot_permission_preset"] = provider_profile
    elif harness == "custom":
        kwargs["custom_profile"] = provider_profile


def _apply_extension_policy(spec: HarnessRunSpec, *, kwargs: dict[str, Any]) -> None:
    if isinstance(spec.allow_extensions, bool):
        kwargs["disable_extensions"] = not spec.allow_extensions
    if spec.extension_policy is not None and isinstance(
        spec.extension_policy.enabled, bool
    ):
        kwargs["disable_extensions"] = not spec.extension_policy.enabled


def _apply_tool_policy(
    spec: HarnessRunSpec,
    *,
    harness: str,
    kwargs: dict[str, Any],
) -> None:
    allow_tools = spec.allow_tools
    if allow_tools is None and spec.tool_policy is not None:
        allow_tools = spec.tool_policy.enabled
    if isinstance(allow_tools, bool) and harness == "pi":
        kwargs["pi_no_tools"] = not allow_tools
    if spec.tool_policy is None:
        return
    if spec.tool_policy.allow and harness == "copilot":
        kwargs["copilot_allow_tools"] = tuple(spec.tool_policy.allow)
    if spec.tool_policy.deny and harness == "copilot":
        kwargs["copilot_deny_tools"] = tuple(spec.tool_policy.deny)


def _apply_access_policy(
    spec: HarnessRunSpec,
    *,
    harness: str,
    kwargs: dict[str, Any],
) -> None:
    access = spec.access
    if access is None:
        return
    if access.read_roots and "read_roots" not in kwargs:
        kwargs["read_roots"] = tuple(str(path) for path in access.read_roots)
    if access.write_roots and "write_roots" not in kwargs:
        kwargs["write_roots"] = tuple(str(path) for path in access.write_roots)
    if harness == "codex":
        if access.sandbox is not None:
            kwargs["codex_sandbox"] = access.sandbox
        add_dirs = tuple(
            str(path) for path in (*access.write_roots, *access.extra_write_roots)
        )
        if add_dirs:
            kwargs["codex_add_dirs"] = add_dirs
        return
    if harness == "copilot":
        if access.approval is not None:
            kwargs["copilot_permission_preset"] = access.approval
        if access.allow_all_paths is not None:
            kwargs["copilot_allow_all_paths"] = access.allow_all_paths
        if access.allow_urls:
            kwargs["copilot_allow_urls"] = tuple(access.allow_urls)
        if access.deny_urls:
            kwargs["copilot_deny_urls"] = tuple(access.deny_urls)
        return
    if harness == "opencode":
        permission_payload: dict[str, object] = {}
        if access.sandbox is not None:
            permission_payload["sandbox"] = access.sandbox
        if access.approval is not None:
            permission_payload["approval"] = access.approval
        if access.network is not None:
            permission_payload["network"] = access.network
        if permission_payload:
            kwargs["opencode_permission_json"] = json.dumps(
                permission_payload,
                separators=(",", ":"),
                sort_keys=True,
            )
