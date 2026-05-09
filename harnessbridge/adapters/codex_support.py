from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True, frozen=True)
class CodexRuntimeConfig:
    ephemeral: bool | None = None
