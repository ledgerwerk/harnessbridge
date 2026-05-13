from __future__ import annotations

from pathlib import Path

from harnessbridge.adapters.base import BaseHarness
from harnessbridge.adapters.copilot_support import CopilotRuntimeConfig
from harnessbridge.adapters.copilot_support import (
    build_command_flags as _build_command_flags,
)
from harnessbridge.adapters.copilot_support import (
    provider_metadata as _provider_metadata,
)
from harnessbridge.adapters.copilot_support import (
    resolve_session_title as _resolve_session_title,
)
from harnessbridge.adapters.copilot_support import (
    session_update_from_event as _session_update_from_event,
)
from harnessbridge.config import HarnessExtensions
from harnessbridge.models import RunStatus, RuntimeEventPayload


class CopilotHarness(BaseHarness):
    name = "copilot"
    executable = "copilot"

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
        del final_message_path, session_title, cwd
        command = [
            self.executable,
            "-p",
            prompt,
            "--no-ask-user",
            "--stream",
            "on" if live_output else "off",
        ]
        if model:
            command.extend(["--model", model])
        if agent_name:
            command.extend(["--agent", agent_name])
        if variant:
            command.extend(["--effort", variant])
        copilot_config = (
            extensions.copilot
            if extensions is not None and extensions.copilot is not None
            else CopilotRuntimeConfig()
        )
        command.extend(_build_command_flags(copilot_config))
        if structured_output:
            command.extend(["--output-format", "json"])
        else:
            command.append("-s")
        return command

    def supports_structured_output(self) -> bool:
        return True

    def default_structured_output(self) -> bool:
        return True

    def supports_usage(self) -> bool:
        return True

    def supports_sessions(self) -> bool:
        return True

    def completion_hint(self) -> str | None:
        return "copilot --prompt exits after one-shot completion"

    def classify_terminal_event(self, event: RuntimeEventPayload) -> RunStatus | None:
        event_name = (
            event.get("event") or event.get("type") or event.get("hookEventName")
        )
        if event_name == "sessionEnd":
            return RunStatus.SUCCEEDED
        return None

    def config_env(self, *, primary_config_root: Path | None) -> dict[str, str]:
        if primary_config_root is None:
            return {}
        harness_root = primary_config_root / "harnesses" / self.name
        if not harness_root.exists() or not harness_root.is_dir():
            return {}
        return {"COPILOT_HOME": str(harness_root)}

    def resolve_session_title(
        self,
        *,
        prompt: str,
        prompt_hash: str,
        extensions: HarnessExtensions | None = None,
    ) -> str | None:
        config = (
            extensions.copilot
            if extensions is not None and extensions.copilot is not None
            else CopilotRuntimeConfig()
        )
        return _resolve_session_title(
            prompt=prompt,
            prompt_hash=prompt_hash,
            config=config,
        )

    def provider_metadata(
        self, *, extensions: HarnessExtensions | None = None
    ) -> dict[str, object] | None:
        config = (
            extensions.copilot
            if extensions is not None and extensions.copilot is not None
            else CopilotRuntimeConfig()
        )
        return _provider_metadata(config)

    def session_update_from_event(self, event: RuntimeEventPayload) -> dict[str, str]:
        return _session_update_from_event(event)
