from __future__ import annotations

import json
import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, cast

from harnessbridge.errors import LaunchError, UnsupportedCapabilityError
from harnessbridge.models import (
    HarnessCapabilities,
    RunStatus,
    RuntimeEventPayload,
    StructuredOutputMode,
)

if TYPE_CHECKING:
    from harnessbridge.config import HarnessExtensions


class Harness(Protocol):
    name: str
    executable: str

    def is_available(self) -> bool: ...

    def build_command(
        self,
        prompt: str,
        *,
        model: str | None = None,
        agent_name: str | None = None,
        variant: str | None = None,
        live_output: bool = False,
        structured_output: bool = False,
        final_message_path: str | None = None,
        session_title: str | None = None,
        extensions: HarnessExtensions | None = None,
        cwd: str | None = None,
    ) -> list[str]: ...

    def supports_interactive(self) -> bool: ...

    def build_interactive_command(
        self,
        messages: Sequence[str] = (),
        *,
        model: str | None = None,
        agent_name: str | None = None,
        variant: str | None = None,
        extensions: HarnessExtensions | None = None,
        cwd: str | None = None,
    ) -> list[str]: ...

    def supports_native_completion(self) -> bool: ...

    def supports_structured_output(self) -> bool: ...

    def default_structured_output(self) -> bool: ...

    def supports_final_message_file(self) -> bool: ...

    def supports_usage(self) -> bool: ...

    def completion_hint(self) -> str | None: ...

    def capabilities(self) -> HarnessCapabilities: ...

    def supports_sessions(self) -> bool: ...

    def structured_output_mode(self) -> StructuredOutputMode: ...

    def parse_event_line(self, line: str) -> RuntimeEventPayload | None: ...

    def classify_terminal_event(
        self, event: RuntimeEventPayload
    ) -> RunStatus | None: ...

    def sanitize_prompt(self, prompt: str) -> str: ...

    def inject_prompt_suffix(self, prompt: str, done_file: str | None) -> str: ...

    def config_env(self, *, primary_config_root: Path | None) -> dict[str, str]: ...

    def runtime_env(
        self, *, extensions: HarnessExtensions | None = None
    ) -> dict[str, str]: ...

    def resolve_session_title(
        self,
        *,
        prompt: str,
        prompt_hash: str,
        extensions: HarnessExtensions | None = None,
    ) -> str | None: ...

    def provider_metadata(
        self, *, extensions: HarnessExtensions | None = None
    ) -> dict[str, Any] | None: ...

    def prompt_via_stdin(self) -> bool: ...

    def session_update_from_event(
        self, event: RuntimeEventPayload
    ) -> dict[str, str]: ...


class BaseHarness:
    name = ""
    executable = ""

    def is_available(self) -> bool:
        return shutil.which(self.executable) is not None

    def build_command(
        self,
        prompt: str,
        *,
        model: str | None = None,
        agent_name: str | None = None,
        variant: str | None = None,
        live_output: bool = False,
        structured_output: bool = False,
        final_message_path: str | None = None,
        session_title: str | None = None,
        extensions: HarnessExtensions | None = None,
        cwd: str | None = None,
    ) -> list[str]:
        del (
            prompt,
            model,
            agent_name,
            variant,
            live_output,
            structured_output,
            final_message_path,
            session_title,
            extensions,
            cwd,
        )
        raise NotImplementedError

    def require_no_agent_name(self, agent_name: str | None) -> None:
        if agent_name:
            raise LaunchError(f"Harness {self.name!r} does not support --agent.")

    def require_no_variant(self, variant: str | None) -> None:
        if variant:
            raise LaunchError(f"Harness {self.name!r} does not support --variant.")

    def supports_interactive(self) -> bool:
        return False

    def build_interactive_command(
        self,
        messages: Sequence[str] = (),
        *,
        model: str | None = None,
        agent_name: str | None = None,
        variant: str | None = None,
        extensions: HarnessExtensions | None = None,
        cwd: str | None = None,
    ) -> list[str]:
        del messages, model, agent_name, variant, extensions, cwd
        raise UnsupportedCapabilityError(
            f"Harness {self.name!r} does not support interactive launch."
        )

    def supports_native_completion(self) -> bool:
        return True

    def supports_structured_output(self) -> bool:
        return False

    def default_structured_output(self) -> bool:
        return False

    def supports_final_message_file(self) -> bool:
        return False

    def supports_usage(self) -> bool:
        return False

    def completion_hint(self) -> str | None:
        return None

    def supports_sessions(self) -> bool:
        return False

    def structured_output_mode(self) -> StructuredOutputMode:
        if not self.supports_structured_output():
            return "none"
        return "json-lines"

    def capabilities(self) -> HarnessCapabilities:
        supports_structured_output = self.supports_structured_output()
        return HarnessCapabilities(
            supports_native_completion=self.supports_native_completion(),
            supports_structured_output=supports_structured_output,
            default_structured_output=self.default_structured_output(),
            supports_final_message_file=self.supports_final_message_file(),
            supports_usage=self.supports_usage(),
            completion_mode="hybrid" if supports_structured_output else "process_exit",
            supports_live_events=supports_structured_output,
            supports_sessions=self.supports_sessions(),
            structured_output_mode=self.structured_output_mode(),
        )

    def parse_event_line(self, line: str) -> RuntimeEventPayload | None:
        if not line.strip():
            return None
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            return None
        if isinstance(event, dict):
            return cast(RuntimeEventPayload, event)
        return None

    def classify_terminal_event(self, event: RuntimeEventPayload) -> RunStatus | None:
        del event
        return None

    def inject_prompt_suffix(self, prompt: str, done_file: str | None) -> str:
        if not done_file:
            return prompt
        suffix = (
            f'When you are completely finished, write the file "{done_file}" '
            'with a short status message such as {"status": "done"} and then stop.'
        )
        stripped_prompt = prompt.rstrip()
        if not stripped_prompt:
            return suffix
        return f"{stripped_prompt}\n\n{suffix}"

    def sanitize_prompt(self, prompt: str) -> str:
        return prompt

    def config_env(self, *, primary_config_root: Path | None) -> dict[str, str]:
        del primary_config_root
        return {}

    def runtime_env(
        self, *, extensions: HarnessExtensions | None = None
    ) -> dict[str, str]:
        del extensions
        return {}

    def resolve_session_title(
        self,
        *,
        prompt: str,
        prompt_hash: str,
        extensions: HarnessExtensions | None = None,
    ) -> str | None:
        del prompt, prompt_hash, extensions
        return None

    def provider_metadata(
        self, *, extensions: HarnessExtensions | None = None
    ) -> dict[str, Any] | None:
        del extensions
        return None

    def prompt_via_stdin(self) -> bool:
        return False

    def session_update_from_event(self, event: RuntimeEventPayload) -> dict[str, str]:
        del event
        return {}
