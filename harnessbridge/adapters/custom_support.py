from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

CustomPromptMode = Literal["arg", "stdin"]
CustomStructuredOutput = Literal["none", "jsonl-events", "final-json"]


@dataclass(slots=True, frozen=True)
class CustomRuntimeConfig:
    profile: str | None
    command: str
    model: str | None
    args: tuple[str, ...]
    prompt_mode: CustomPromptMode
    prompt_arg: str | None
    model_arg: str | None
    structured_output: CustomStructuredOutput
    availability_arg: str | None
