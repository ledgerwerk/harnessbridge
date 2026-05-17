from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from harnessbridge.adapters.base import BaseHarness
from harnessbridge.adapters.opencode_support import (
    provider_metadata as _provider_metadata,
)
from harnessbridge.adapters.opencode_support import (
    resolve_session_title as _resolve_session_title,
)
from harnessbridge.adapters.opencode_support import runtime_env as _runtime_env
from harnessbridge.adapters.opencode_support import (
    session_update_from_event as _session_update_from_event,
)
from harnessbridge.config import HarnessExtensions
from harnessbridge.models import RunStatus, RuntimeEventPayload


class OpenCodeHarness(BaseHarness):
    name = "opencode"
    executable = "opencode"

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
        del live_output, final_message_path
        command = [self.executable, "run"]
        if cwd:
            command.extend(["--dir", cwd])
        if extensions is not None and extensions.disable_extensions:
            command.append("--pure")
        if model:
            command.extend(["--model", model])
        if agent_name:
            command.extend(["--agent", agent_name])
        if variant:
            command.extend(["--variant", variant])
        if session_title:
            command.extend(["--title", session_title])
        if structured_output:
            command.extend(["--format", "json"])
        command.append(prompt)
        return command

    def supports_structured_output(self) -> bool:
        return True

    def supports_interactive(self) -> bool:
        return True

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
        command = [self.executable]
        if cwd:
            command.extend(["--dir", cwd])
        if extensions is not None and extensions.disable_extensions:
            command.append("--pure")
        if model:
            command.extend(["--model", model])
        if agent_name:
            command.extend(["--agent", agent_name])
        if variant:
            command.extend(["--variant", variant])
        command.extend(str(message) for message in messages)
        return command

    def default_structured_output(self) -> bool:
        return True

    def supports_usage(self) -> bool:
        return True

    def supports_sessions(self) -> bool:
        return True

    def completion_hint(self) -> str | None:
        return "opencode run should exit when one-shot execution completes"

    def classify_terminal_event(self, event: RuntimeEventPayload) -> RunStatus | None:
        event_name = event.get("type") or event.get("event")
        if event_name == "session.completed":
            return RunStatus.SUCCEEDED
        return None

    def config_env(self, *, primary_config_root: Path | None) -> dict[str, str]:
        if primary_config_root is None:
            return {}
        harness_root = primary_config_root / "harnesses" / self.name
        config_file = harness_root / "config.json"
        if config_file.exists() and config_file.is_file():
            return {"OPENCODE_CONFIG": str(config_file)}
        if not harness_root.exists() or not harness_root.is_dir():
            return {}
        return {"OPENCODE_CONFIG_DIR": str(harness_root)}

    def runtime_env(
        self, *, extensions: HarnessExtensions | None = None
    ) -> dict[str, str]:
        if extensions is None:
            return {}
        return _runtime_env(extensions.opencode)

    def resolve_session_title(
        self,
        *,
        prompt: str,
        prompt_hash: str,
        extensions: HarnessExtensions | None = None,
    ) -> str | None:
        if extensions is None or extensions.opencode is None:
            return None
        return _resolve_session_title(
            prompt=prompt,
            prompt_hash=prompt_hash,
            config=extensions.opencode,
        )

    def provider_metadata(
        self, *, extensions: HarnessExtensions | None = None
    ) -> dict[str, object] | None:
        if extensions is None:
            return None
        return _provider_metadata(extensions.opencode)

    def session_update_from_event(self, event: RuntimeEventPayload) -> dict[str, str]:
        return _session_update_from_event(event)
