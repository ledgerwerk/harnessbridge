from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True, frozen=True)
class CodexRuntimeConfig:
    ephemeral: bool | None = None
    sandbox: str | None = None
    profile: str | None = None
    add_dirs: tuple[str, ...] = ()
    config_overrides: dict[str, str] | None = None
    dangerously_bypass_approvals_and_sandbox: bool | None = None
