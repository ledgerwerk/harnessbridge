from __future__ import annotations

import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from harnessbridge.adapters.base import BaseHarness
from harnessbridge.adapters.custom_support import CustomRuntimeConfig
from harnessbridge.errors import LaunchError
from harnessbridge.models import StructuredOutputMode

if TYPE_CHECKING:
    from harnessbridge.config import HarnessExtensions


class CustomHarness(BaseHarness):
    name = "custom"
    executable = "custom"

    def _config(self, extensions: HarnessExtensions | None) -> CustomRuntimeConfig:
        if extensions is None or extensions.custom is None:
            raise LaunchError(
                "Custom harness requires [harness.custom] config or --profile."
            )
        return extensions.custom

    def is_available(self) -> bool:
        return True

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
        del live_output, structured_output, final_message_path, session_title, cwd
        self.require_no_agent_name(agent_name)
        self.require_no_variant(variant)
        config = self._config(extensions)
        command = [config.command, *config.args]
        if model and config.model_arg:
            command.extend([config.model_arg, model])
        if config.prompt_mode == "arg":
            if not config.prompt_arg:
                raise LaunchError(
                    "Custom harness prompt_mode='arg' requires prompt_arg."
                )
            command.extend([config.prompt_arg, prompt])
        return command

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
        del agent_name, variant, cwd
        config = self._config(extensions)
        command = [config.command, *config.args]
        if model and config.model_arg:
            command.extend([config.model_arg, model])
        command.extend(str(message) for message in messages)
        return command

    def prompt_via_stdin(self) -> bool:
        return False

    def supports_structured_output(self) -> bool:
        return False

    def structured_output_mode(self) -> StructuredOutputMode:
        return "none"

    def provider_metadata(
        self, *, extensions: HarnessExtensions | None = None
    ) -> dict[str, object] | None:
        config = self._config(extensions)
        return {
            "profile": config.profile,
            "command_found": shutil.which(config.command) is not None,
            "availability_arg": config.availability_arg,
        }

    def config_env(self, *, primary_config_root: Path | None) -> dict[str, str]:
        del primary_config_root
        return {}
