from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any, Literal

CapturePolicy = Literal["standard", "minimal", "off"]
SessionPolicy = Literal["auto", "keep", "discard"]
AccessSandbox = Literal["read-only", "workspace-write", "danger-full-access"]
ApprovalPolicy = Literal["untrusted", "on-request", "never"]

_VALID_SESSION_MODES = frozenset({"harnessbridge", "native"})


@dataclass(slots=True, frozen=True)
class OrchestratorContext:
    """Identifies the orchestrator and current execution context.

    Use :py:meth:`spec_metadata` and :py:meth:`request_metadata` to attach
    structured metadata to a :class:`HarnessRunSpec` and :class:`RunRequest`.
    """

    name: str
    run_id: str | None = None
    room_id: str | None = None
    workflow: str | None = None
    participant_id: str | None = None
    turn_index: int | None = None
    turn_title: str | None = None
    run_dir: str | Path | None = None
    extra: dict[str, object] = field(default_factory=dict)

    def spec_metadata(self) -> dict[str, object]:
        """Return metadata suitable for ``HarnessRunSpec.metadata``."""
        meta: dict[str, object] = {"orchestrator": self.name}
        if self.run_id is not None:
            meta["run_id"] = self.run_id
        if self.room_id is not None:
            meta["room_id"] = self.room_id
        if self.workflow is not None:
            meta["workflow"] = self.workflow
        if self.participant_id is not None:
            meta["participant_id"] = self.participant_id
        meta.update(self.extra)
        return meta

    def request_metadata(self) -> dict[str, object]:
        """Return metadata suitable for ``RunRequest.metadata``."""
        meta: dict[str, object] = {}
        if self.turn_index is not None:
            meta["turn_index"] = self.turn_index
        if self.run_dir is not None:
            meta["run_dir"] = str(self.run_dir)
        return meta

    def default_title(self) -> str | None:
        """Return a default session title derived from context fields."""
        parts = [self.name]
        if self.room_id is not None:
            parts.append(self.room_id)
        if self.turn_title is not None:
            parts.append(self.turn_title)
        elif self.turn_index is not None:
            parts.append(f"turn-{self.turn_index}")
        if self.participant_id is not None:
            parts.append(self.participant_id)
        return ":".join(parts) if len(parts) > 1 else None

    def default_session_key(self) -> str | None:
        """Return a stable generic session key for this participant.

        Returns ``None`` when ``room_id`` or ``participant_id`` are not set.
        """
        if self.room_id is None or self.participant_id is None:
            return None
        parts = [self.name, self.room_id]
        if self.run_id is not None:
            parts.append(self.run_id)
        parts.append(self.participant_id)
        return ":".join(parts)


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
    permissions_profile: str | None = None
    danger_bypass: bool = False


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


def _apply_extension_policy(spec: HarnessRunSpec, *, kwargs: dict[str, Any]) -> None:
    if isinstance(spec.allow_extensions, bool):
        kwargs["disable_extensions"] = not spec.allow_extensions
    if spec.extension_policy is not None and isinstance(
        spec.extension_policy.enabled, bool
    ):
        kwargs["disable_extensions"] = not spec.extension_policy.enabled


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
        if spec.session_mode not in _VALID_SESSION_MODES:
            from harnessbridge.errors import LaunchError

            raise LaunchError(
                f"Invalid session_mode {spec.session_mode!r}. "
                f"Must be one of: {sorted(_VALID_SESSION_MODES)}."
            )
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

    _apply_extension_policy(spec, kwargs=kwargs)
    if spec.access is not None:
        if spec.access.read_roots and "read_roots" not in kwargs:
            kwargs["read_roots"] = tuple(str(path) for path in spec.access.read_roots)
        if spec.access.write_roots and "write_roots" not in kwargs:
            kwargs["write_roots"] = tuple(str(path) for path in spec.access.write_roots)

    from harnessbridge.plugins.registry import get_plugin

    plugin = get_plugin(harness)
    provider_options = dict(spec.provider_options)
    if plugin.config is not None:
        plugin.config.apply_spec(spec, provider_options)
    if provider_options:
        kwargs["provider_options"] = provider_options
    return kwargs
