from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from harnessbridge.adapters.base import BaseHarness
from harnessbridge.adapters.pi_support import PiRuntimeConfig
from harnessbridge.adapters.pi_support import (
    build_command_flags as _build_command_flags,
)
from harnessbridge.adapters.pi_support import (
    normalize_thinking_level as _normalize_thinking_level,
)
from harnessbridge.adapters.pi_support import provider_metadata as _provider_metadata
from harnessbridge.config import ResolvedProvider
from harnessbridge.errors import LaunchError
from harnessbridge.models import RunStatus, RuntimeEventPayload, StructuredOutputMode


class PiHarness(BaseHarness):
    name = "pi"
    executable = "pi"

    def _runtime_config_with_variant(
        self,
        variant: str | None,
        extensions: ResolvedProvider | None,
    ) -> PiRuntimeConfig | None:
        pi_config = extensions.config if extensions is not None else None
        if variant is None:
            return pi_config
        resolved_variant = _normalize_thinking_level(variant)
        if pi_config is None:
            return PiRuntimeConfig(
                variant=resolved_variant,
                thinking=resolved_variant,
            )
        if pi_config.variant not in {None, resolved_variant}:
            raise LaunchError("PI options --variant and --pi-thinking conflict.")
        return replace(
            pi_config,
            variant=resolved_variant,
            thinking=resolved_variant,
        )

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
        extensions: ResolvedProvider | None = None,
        cwd: str | None = None,
    ) -> list[str]:
        del live_output, final_message_path, session_title, cwd
        self.require_no_agent_name(agent_name)
        pi_config = self._runtime_config_with_variant(variant, extensions)
        command = [
            self.executable,
            "-p",
            "--mode",
            "json" if structured_output else "text",
        ]
        if extensions is not None and extensions.disable_extensions:
            command.append("--no-extensions")
        if model:
            command.extend(["--model", model])
        command.extend(_build_command_flags(pi_config, model=model))
        return command

    def build_interactive_command(
        self,
        messages: Sequence[str] = (),
        *,
        model: str | None = None,
        agent_name: str | None = None,
        variant: str | None = None,
        extensions: ResolvedProvider | None = None,
        cwd: str | None = None,
    ) -> list[str]:
        del cwd
        self.require_no_agent_name(agent_name)
        pi_config = self._runtime_config_with_variant(variant, extensions)
        if extensions is None or extensions.config is None:
            pi_config = (
                PiRuntimeConfig(no_session=False)
                if pi_config is None
                else replace(pi_config, no_session=False)
            )
        command = [self.executable]
        if extensions is not None and extensions.disable_extensions:
            command.append("--no-extensions")
        if model:
            command.extend(["--model", model])
        command.extend(_build_command_flags(pi_config, model=model))
        command.extend(str(message) for message in messages)
        return command

    def supports_interactive(self) -> bool:
        return True

    def build_list_models_command(
        self,
        search: str | None = None,
        *,
        model: str | None = None,
        agent_name: str | None = None,
        variant: str | None = None,
        extensions: ResolvedProvider | None = None,
    ) -> list[str]:
        del model
        self.require_no_agent_name(agent_name)
        pi_config = self._runtime_config_with_variant(variant, extensions)
        command = [self.executable]
        if extensions is not None and extensions.disable_extensions:
            command.append("--no-extensions")
        if pi_config is not None and pi_config.provider:
            command.extend(["--provider", pi_config.provider])
        if pi_config is not None and pi_config.offline:
            command.append("--offline")
        command.append("--list-models")
        if search:
            command.append(search)
        return command

    def build_install_command(
        self,
        source: str,
        *,
        local: bool = False,
        agent_name: str | None = None,
        extensions: ResolvedProvider | None = None,
    ) -> list[str]:
        del extensions
        self.require_no_agent_name(agent_name)
        normalized_source = str(source).strip()
        if not normalized_source:
            raise LaunchError("PI install source must not be empty.")
        command = [self.executable, "install", normalized_source]
        if local:
            command.append("-l")
        return command

    def supports_structured_output(self) -> bool:
        return True

    def default_structured_output(self) -> bool:
        return True

    def supports_usage(self) -> bool:
        return True

    def supports_sessions(self) -> bool:
        return True

    def structured_output_mode(self) -> StructuredOutputMode:
        return "event-stream"

    def completion_hint(self) -> str | None:
        return "pi --print exits after one-shot completion"

    def classify_terminal_event(
        self,
        event: RuntimeEventPayload,
    ) -> RunStatus | None:
        event_type = event.get("type")
        if event_type == "agent_end":
            return RunStatus.SUCCEEDED
        if event_type == "turn_end" and _pi_turn_end_is_terminal(event):
            return RunStatus.SUCCEEDED
        return None

    def config_env(self, *, primary_config_root: Path | None) -> dict[str, str]:
        if primary_config_root is None:
            return {}
        harness_root = primary_config_root / "harnesses" / self.name
        if not _has_effective_pi_config(harness_root):
            return {}
        return {"PI_CODING_AGENT_DIR": str(harness_root)}

    def provider_metadata(
        self, *, extensions: ResolvedProvider | None = None
    ) -> dict[str, object] | None:
        if extensions is None:
            return None
        return _provider_metadata(extensions.config)

    def prompt_via_stdin(self) -> bool:
        return True

    def sanitize_prompt(self, prompt: str) -> str:
        # Pi interprets lines starting with "/" as slash commands.
        # Escape them so that literal content is never misread as a command.
        return re.sub(r"(?m)^/", r"\\/", prompt)

    def session_update_from_event(
        self,
        event: RuntimeEventPayload,
    ) -> dict[str, str]:
        if event.get("type") != "session":
            return {}
        session_id = event.get("id")
        if not isinstance(session_id, str):
            return {}
        return {"session_id": session_id}


def _has_effective_pi_config(harness_root: Path) -> bool:
    if not harness_root.exists() or not harness_root.is_dir():
        return False
    for child in harness_root.iterdir():
        if child.is_dir():
            return True
        if child.name == "auth.json":
            if _json_file_has_content(child):
                return True
            continue
        if child.is_file():
            return True
    return False


def _json_file_has_content(path: Path) -> bool:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return True
    return bool(payload)


def _pi_turn_end_is_terminal(event: RuntimeEventPayload) -> bool:
    message = event.get("message")
    if isinstance(message, dict):
        stop_reason = message.get("stopReason")
        if isinstance(stop_reason, str):
            normalized_stop_reason = stop_reason.replace("_", "").lower()
            if normalized_stop_reason in {"tooluse", "toolcall"}:
                return False
        if _pi_message_contains_tool_call(message):
            return False
    return True


def _pi_message_contains_tool_call(message: dict[str, object]) -> bool:
    content = message.get("content")
    if not isinstance(content, list):
        return False
    for block in content:
        if not isinstance(block, dict):
            continue
        block_type = block.get("type")
        if (
            isinstance(block_type, str)
            and block_type.replace("_", "").lower() == "toolcall"
        ):
            return True
    return False
