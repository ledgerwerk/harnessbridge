from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from harnessbridge.adapters.codex_support import CodexRuntimeConfig
from harnessbridge.adapters.copilot_support import CopilotRuntimeConfig
from harnessbridge.adapters.custom_support import CustomRuntimeConfig
from harnessbridge.adapters.opencode_support import OpenCodeRuntimeConfig
from harnessbridge.adapters.pi_support import PiRuntimeConfig
from harnessbridge.config.resolution import ResolvedValueSource
from harnessbridge.models import CaptureStrategy, SessionMode

EnvPolicy = str


SessionLedgerScope = Literal["transient", "all", "off"]


@dataclass(slots=True, frozen=True)
class RuntimeConfig:
    harness: str | None
    model: str | None
    agent_name: str | None
    variant: str | None
    session_mode: SessionMode
    cwd: str | None
    timeout: float | None
    done_file: str | None
    prompt_template_file: str | None
    poll_interval_seconds: float | None
    terminate_grace_seconds: float | None
    kill_grace_seconds: float | None
    thread_join_timeout_seconds: float | None
    capture_strategy: CaptureStrategy | None
    max_stdout_bytes: int | None
    max_stderr_bytes: int | None
    max_combined_output_bytes: int | None
    collect_events: bool | None
    disable_extensions: bool | None
    env: dict[str, str] | None
    env_policy: EnvPolicy = "inherit"
    pass_env: tuple[str, ...] = ()
    unset_env: tuple[str, ...] = ()
    json_output: bool | None = None


@dataclass(slots=True, frozen=True)
class SessionLedgerConfig:
    enabled: bool = True
    store_prompts: bool = True
    store_assistant_text: bool = True
    export_for_toktrail: bool = True
    toktrail_scope: SessionLedgerScope = "transient"


@dataclass(slots=True, frozen=True)
class ConfigLayer:
    name: str
    root: Path
    config_file: Path
    data: dict[str, Any]


@dataclass(slots=True, frozen=True)
class ProfileInfo:
    name: str
    files: tuple[Path, ...]
    harnesses: tuple[str, ...]


@dataclass(slots=True, frozen=True)
class MergedConfig:
    data: dict[str, Any]
    layers: tuple[ConfigLayer, ...]
    primary_root: Path | None
    source_map: dict[tuple[str, ...], Path]
    selected_profile: str | None = None
    profile_layers: tuple[ConfigLayer, ...] = ()


@dataclass(slots=True, frozen=True)
class HarnessExtensions:
    disable_extensions: bool | None = None
    custom: CustomRuntimeConfig | None = None
    codex: CodexRuntimeConfig | None = None
    opencode: OpenCodeRuntimeConfig | None = None
    copilot: CopilotRuntimeConfig | None = None
    pi: PiRuntimeConfig | None = None


@dataclass(slots=True, frozen=True)
class ResolvedRuntimeContext:
    runtime_config: RuntimeConfig
    merged_config: MergedConfig
    resolved_value_sources: dict[str, ResolvedValueSource]
    extensions: HarnessExtensions
    session_ledger: SessionLedgerConfig

    def source_for(self, key: str) -> Path | None:
        source = self.resolved_value_sources.get(key)
        if source is None:
            return None
        return source.config_path

    def value_source_for(self, key: str) -> ResolvedValueSource | None:
        return self.resolved_value_sources.get(key)

    @property
    def discovered_config_files(self) -> tuple[Path, ...]:
        return tuple(layer.config_file for layer in self.merged_config.layers)

    @property
    def primary_config_root(self) -> Path | None:
        return self.merged_config.primary_root
