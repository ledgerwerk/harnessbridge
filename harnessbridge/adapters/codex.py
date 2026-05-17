from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from harnessbridge.adapters.base import BaseHarness
from harnessbridge.config import HarnessExtensions
from harnessbridge.models import RunStatus, RuntimeEventPayload


class CodexHarness(BaseHarness):
    name = "codex"
    executable = "codex"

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
        del live_output, session_title
        self.require_no_agent_name(agent_name)
        command = [self.executable, "exec"]
        if cwd:
            command.extend(["-C", cwd])
        codex_config = extensions.codex if extensions is not None else None
        if extensions is not None and extensions.disable_extensions:
            command.extend(["--disable", "plugins"])
        if codex_config is not None and codex_config.sandbox:
            command.extend(["--sandbox", codex_config.sandbox])
        if codex_config is not None and codex_config.profile:
            command.extend(["--profile", codex_config.profile])
        if model:
            command.extend(["--model", model])
        if variant:
            command.extend(["-c", f"model_reasoning_effort={variant}"])
        if codex_config is not None:
            for directory in codex_config.add_dirs:
                command.extend(["--add-dir", directory])
            for key, value in (codex_config.config_overrides or {}).items():
                command.extend(["-c", f"{key}={value}"])
            if codex_config.ephemeral:
                command.append("--ephemeral")
            if codex_config.dangerously_bypass_approvals_and_sandbox:
                command.append("--dangerously-bypass-approvals-and-sandbox")
        if structured_output:
            command.append("--json")
        if final_message_path:
            command.extend(["--output-last-message", final_message_path])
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
        self.require_no_agent_name(agent_name)
        command = [self.executable]
        codex_config = extensions.codex if extensions is not None else None
        if cwd:
            command.extend(["-C", cwd])
        if extensions is not None and extensions.disable_extensions:
            command.extend(["--disable", "plugins"])
        if codex_config is not None and codex_config.sandbox:
            command.extend(["--sandbox", codex_config.sandbox])
        if codex_config is not None and codex_config.profile:
            command.extend(["--profile", codex_config.profile])
        if model:
            command.extend(["--model", model])
        if variant:
            command.extend(["-c", f"model_reasoning_effort={variant}"])
        if codex_config is not None:
            for directory in codex_config.add_dirs:
                command.extend(["--add-dir", directory])
            for key, value in (codex_config.config_overrides or {}).items():
                command.extend(["-c", f"{key}={value}"])
            if codex_config.ephemeral:
                command.append("--ephemeral")
            if codex_config.dangerously_bypass_approvals_and_sandbox:
                command.append("--dangerously-bypass-approvals-and-sandbox")
        command.extend(str(message) for message in messages)
        return command

    def default_structured_output(self) -> bool:
        return True

    def supports_usage(self) -> bool:
        return True

    def supports_final_message_file(self) -> bool:
        return True

    def completion_hint(self) -> str | None:
        return "codex exec exits after one-shot completion"

    def classify_terminal_event(self, event: RuntimeEventPayload) -> RunStatus | None:
        event_type = event.get("type")
        if event_type == "turn.completed":
            return RunStatus.SUCCEEDED
        if event_type in {"turn.failed", "error"}:
            return RunStatus.FAILED
        return None

    def config_env(self, *, primary_config_root: Path | None) -> dict[str, str]:
        if primary_config_root is None:
            return {}
        harness_root = primary_config_root / "harnesses" / self.name
        if not harness_root.exists() or not harness_root.is_dir():
            return {}
        return {"CODEX_HOME": str(harness_root)}
