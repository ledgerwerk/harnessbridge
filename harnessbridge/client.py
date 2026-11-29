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
from harnessbridge.requests import HarnessRunSpec, RunRequest, runtime_kwargs_from_spec
from harnessbridge.runtime._internal_supervisor import (
    build_preview,
    run_once,
    run_stream,
)
from harnessbridge.runtime.native_launch import (
    PreparedNativeCommand,
    prepare_native_interactive_command,
    run_native_command,
)
from harnessbridge.sessions import SessionManager


@dataclass(slots=True, frozen=True)
class NativeLaunchRequest:
    messages: tuple[str, ...] = ()
    title: str | None = None
    metadata: dict[str, object] = field(default_factory=dict)
    extra_args: tuple[str, ...] = ()
    command_override: tuple[str, ...] = ()
    alternate_screen: bool | None = None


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
    _spec_runtime_overrides: dict[str, Any] = field(
        default_factory=dict, init=False, repr=False
    )

    @classmethod
    def from_spec(cls, spec: HarnessRunSpec) -> HarnessClient:
        mapped = runtime_kwargs_from_spec(spec)
        init_kwargs: dict[str, Any] = {}
        for key in (
            "harness",
            "cwd",
            "session_mode",
            "model",
            "variant",
            "agent_name",
            "timeout",
            "config_profile",
            "env",
        ):
            if key in mapped:
                init_kwargs[key] = mapped.pop(key)
        client = cls(**init_kwargs)
        object.__setattr__(client, "_spec_runtime_overrides", mapped)
        return client

    @classmethod
    def run_spec(cls, spec: HarnessRunSpec, prompt: str | RunRequest) -> RunResult:
        return cls.from_spec(spec).run(prompt)

    @classmethod
    def stream_spec(
        cls, spec: HarnessRunSpec, prompt: str | RunRequest
    ) -> Iterator[RunStreamItem]:
        return cls.from_spec(spec).stream(prompt)

    @classmethod
    def preview_spec(
        cls, spec: HarnessRunSpec, prompt: str | RunRequest
    ) -> PreviewResult:
        return cls.from_spec(spec).preview(prompt)

    def prepare_interactive(
        self,
        request: NativeLaunchRequest | None = None,
        **overrides: Any,
    ) -> PreparedNativeCommand:
        prepared_request = request or NativeLaunchRequest()
        runtime_overrides = {**self._spec_runtime_overrides, **overrides}
        provider_options = dict(runtime_overrides.get("provider_options", {}))
        provider_options.update(
            {
                key: value
                for key, value in runtime_overrides.items()
                if key
                not in {
                    "config_profile",
                    "config_file",
                    "disable_extensions",
                    "read_roots",
                    "write_roots",
                    "metadata",
                    "env",
                    "cwd",
                    "model",
                    "agent_name",
                    "variant",
                    "session_mode",
                    "title",
                    "harness",
                    "timeout",
                    "provider_options",
                }
            }
        )
        title = (
            prepared_request.title
            if prepared_request.title is not None
            else runtime_overrides.get("title")
        )
        return prepare_native_interactive_command(
            harness=self.harness,
            messages=prepared_request.messages,
            config_file=runtime_overrides.get("config_file"),
            config_profile=runtime_overrides.get("config_profile", self.config_profile),
            cwd=runtime_overrides.get(
                "cwd",
                str(self.cwd) if self.cwd is not None else None,
            ),
            env=runtime_overrides.get("env", self.env),
            model=runtime_overrides.get("model", self.model),
            agent_name=runtime_overrides.get("agent_name", self.agent_name),
            variant=runtime_overrides.get("variant", self.variant),
            session_mode=runtime_overrides.get("session_mode", self.session_mode),
            disable_extensions=runtime_overrides.get("disable_extensions"),
            title=title,
            read_roots=runtime_overrides.get("read_roots"),
            write_roots=runtime_overrides.get("write_roots"),
            extra_args=prepared_request.extra_args,
            command_override=prepared_request.command_override,
            provider_options=provider_options,
        )

    def launch_interactive(
        self,
        request: NativeLaunchRequest | None = None,
        **overrides: Any,
    ) -> int:
        return run_native_command(self.prepare_interactive(request, **overrides))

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
        kwargs = self._build_kwargs(prompt, overrides, include_metadata=True)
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
        kwargs = self._build_kwargs(prompt, overrides, include_metadata=True)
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
        kwargs = self._build_kwargs(prompt, overrides, include_metadata=False)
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
        *,
        include_metadata: bool,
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
        kwargs.update(self._spec_runtime_overrides)
        if not include_metadata:
            kwargs.pop("metadata", None)

        if request is not None:
            if request.session is not None:
                raise LaunchError(
                    "RunRequest.session is reserved for a future generic request "
                    "protocol. For 0.1.x, use harness-specific resume options "
                    "(use provider-specific resume options instead)."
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
            if request.read_roots:
                kwargs["read_roots"] = tuple(str(path) for path in request.read_roots)
            if request.write_roots:
                kwargs["write_roots"] = tuple(str(path) for path in request.write_roots)
        if include_metadata:
            spec_metadata = kwargs.get("metadata")
            base_metadata = (
                dict(spec_metadata) if isinstance(spec_metadata, dict) else {}
            )
            request_metadata = (
                dict(request.metadata)
                if request is not None and isinstance(request.metadata, dict)
                else {}
            )
            if base_metadata or request_metadata:
                kwargs["metadata"] = {**base_metadata, **request_metadata}
            else:
                kwargs.pop("metadata", None)

        kwargs.update(overrides)
        if not include_metadata:
            kwargs.pop("metadata", None)
        return kwargs
