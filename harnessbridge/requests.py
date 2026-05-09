from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Literal

CapturePolicy = Literal["standard", "minimal", "off"]
SessionPolicy = Literal["auto", "keep", "discard"]


@dataclass(slots=True, frozen=True)
class RunRequest:
    prompt: str
    timeout: float | timedelta | None = None
    session: str | None = None
    session_policy: SessionPolicy = "auto"
    capture: CapturePolicy = "standard"
    title: str | None = None
    workspace_roots: tuple[Path, ...] = ()
    metadata: dict[str, object] = field(default_factory=dict)
