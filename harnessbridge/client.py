from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any

from harnessbridge.errors import LaunchError
from harnessbridge.models import (
    PreviewResult,
    RunResult,
    RunStreamItem,
    SessionMode,
)
from harnessbridge.requests import RunRequest
from harnessbridge.runtime._internal_supervisor import (
    build_preview,
    run_once,
    run_stream,
)
from harnessbridge.sessions import SessionManager


@dataclass(slots=True)
class HarnessClient:
    harness: str
    cwd: str | Path | None = None
    session_mode: SessionMode = "harnessbridge"
    env: dict[str, str] | None = None
    config: Any = None
    config_profile: str | None = None
    model: str | None = None
    variant: str | None = None
    agent_name: str | None = None
    timeout: float | None = None
    thread_file: str | None = None
    thread_max_chars: int | None = None

    _session_manager: SessionManager | None = field(
        default=None, init=False, repr=False
    )

    def run(
        self,
        prompt: str | RunRequest,
        *,
        thread_file: str | None = None,
        thread_max_chars: int | None = None,
        **overrides: Any,
    ) -> RunResult:
        if thread_file is not None:
            overrides["thread_file"] = thread_file
        if thread_max_chars is not None:
            overrides["thread_max_chars"] = thread_max_chars
        kwargs = self._build_kwargs(prompt, overrides)
        return run_once(**kwargs)

    def stream(
        self,
        prompt: str | RunRequest,
        *,
        thread_file: str | None = None,
        thread_max_chars: int | None = None,
        **overrides: Any,
    ) -> Iterator[RunStreamItem]:
        if thread_file is not None:
            overrides["thread_file"] = thread_file
        if thread_max_chars is not None:
            overrides["thread_max_chars"] = thread_max_chars
        kwargs = self._build_kwargs(prompt, overrides)
        return run_stream(**kwargs)

    def preview(
        self,
        prompt: str | RunRequest,
        *,
        thread_file: str | None = None,
        thread_max_chars: int | None = None,
        **overrides: Any,
    ) -> PreviewResult:
        if thread_file is not None:
            overrides["thread_file"] = thread_file
        if thread_max_chars is not None:
            overrides["thread_max_chars"] = thread_max_chars
        kwargs = self._build_kwargs(prompt, overrides)
        return build_preview(**kwargs)

    @property
    def sessions(self) -> SessionManager:
        if self._session_manager is None:
            object.__setattr__(
                self,
                "_session_manager",
                SessionManager(harness=self.harness, session_mode=self.session_mode),
            )
        return self._session_manager  # type: ignore[return-value]

    def _build_kwargs(
        self,
        prompt: str | RunRequest,
        overrides: dict[str, Any],
    ) -> dict[str, Any]:
        if isinstance(prompt, RunRequest):
            request = prompt
            prompt_text: str | None = request.prompt
        else:
            request = None
            prompt_text = prompt

        kwargs: dict[str, Any] = {
            "prompt": prompt_text,
            "harness": self.harness,
            "cwd": str(self.cwd) if self.cwd is not None else None,
            "session_mode": self.session_mode,
            "model": self.model,
            "variant": self.variant,
            "agent_name": self.agent_name,
            "timeout": self.timeout,
            "thread_file": self.thread_file,
            "thread_max_chars": self.thread_max_chars,
            "env": self.env,
            "config_profile": self.config_profile,
        }

        if request is not None:
            if request.session is not None:
                raise LaunchError(
                    "RunRequest.session is reserved for a future generic request "
                    "protocol. For 0.1.x, use harness-specific resume options "
                    "(for example pi_resume or copilot_resume)."
                )
            if request.timeout is not None:
                if isinstance(request.timeout, timedelta):
                    kwargs["timeout"] = request.timeout.total_seconds()
                else:
                    kwargs["timeout"] = request.timeout
            if request.title is not None:
                kwargs["title"] = request.title
            if request.session_policy == "keep":
                kwargs["session_mode"] = "native"
            elif request.session_policy == "discard":
                kwargs["session_mode"] = "harnessbridge"
            if request.capture == "minimal":
                kwargs["capture_strategy"] = "tail"
            elif request.capture == "off":
                kwargs["capture_strategy"] = "off"
            if request.workspace_roots:
                roots = tuple(str(path) for path in request.workspace_roots)
                kwargs["read_roots"] = roots
                kwargs["write_roots"] = roots

        kwargs.update(overrides)
        return kwargs
