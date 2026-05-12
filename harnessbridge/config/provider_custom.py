from __future__ import annotations

from typing import Any, cast

from harnessbridge.adapters.custom_support import (
    CustomPromptMode,
    CustomRuntimeConfig,
    CustomStructuredOutput,
)
from harnessbridge.config.validation import optional_string as _optional_string
from harnessbridge.config.validation import (
    optional_string_list as _optional_string_list,
)
from harnessbridge.config.validation import (
    require_optional_string as _require_optional_string,
)
from harnessbridge.config.validation import (
    require_optional_string_list as _require_optional_string_list,
)
from harnessbridge.errors import LaunchError

_CUSTOM_STRING_KEYS = (
    "profile",
    "command",
    "model",
    "prompt_mode",
    "prompt_arg",
    "model_arg",
    "structured_output",
    "availability_arg",
)
_CUSTOM_LIST_KEYS = ("args",)
_CUSTOM_PROMPT_MODES = {"arg", "stdin"}
_CUSTOM_STRUCTURED_OUTPUT = {"none", "jsonl-events", "final-json"}


def validate_custom_config_section(
    config: object,
    *,
    source: str,
    required: bool,
) -> None:
    del required
    if config is None:
        return
    if not isinstance(config, dict):
        raise LaunchError(f"Config section must be a table in {source}")
    for key in _CUSTOM_STRING_KEYS:
        _require_optional_string(config, key, source=source)
    for key in _CUSTOM_LIST_KEYS:
        _require_optional_string_list(config, key, source=source)
    _validate_custom_values(config, source=source)
    profiles = config.get("profiles")
    if profiles is None:
        return
    if not isinstance(profiles, dict):
        raise LaunchError(f"Config key 'profiles' must be a table in {source}")
    for profile_name, profile_config in profiles.items():
        if not isinstance(profile_name, str) or not isinstance(profile_config, dict):
            raise LaunchError(f"Custom profiles must be tables in {source}")
        profile_source = f"{source}.profiles.{profile_name}"
        for key in _CUSTOM_STRING_KEYS:
            _require_optional_string(profile_config, key, source=profile_source)
        for key in _CUSTOM_LIST_KEYS:
            _require_optional_string_list(profile_config, key, source=profile_source)
        _validate_custom_values(profile_config, source=profile_source)


def build_custom_runtime_config(
    *,
    profile: str | None,
    selected_harness_config: dict[str, Any],
) -> CustomRuntimeConfig:
    config = _selected_profile_config(profile, selected_harness_config)
    resolved_profile = profile or _optional_string(selected_harness_config, "profile")
    command = _optional_string(config, "command")
    if command is None:
        raise LaunchError("Custom harness requires a command.")
    prompt_mode = _optional_string(config, "prompt_mode") or "arg"
    if prompt_mode not in _CUSTOM_PROMPT_MODES:
        raise LaunchError("Custom harness prompt_mode must be 'arg' or 'stdin'.")
    structured_output = _optional_string(config, "structured_output") or "none"
    if structured_output not in _CUSTOM_STRUCTURED_OUTPUT:
        raise LaunchError(
            "Custom harness structured_output must be none, jsonl-events, "
            "or final-json."
        )
    return CustomRuntimeConfig(
        profile=resolved_profile,
        command=command,
        model=_optional_string(config, "model"),
        args=_optional_string_list(config, "args") or (),
        prompt_mode=cast(CustomPromptMode, prompt_mode),
        prompt_arg=_optional_string(config, "prompt_arg"),
        model_arg=_optional_string(config, "model_arg"),
        structured_output=cast(CustomStructuredOutput, structured_output),
        availability_arg=_optional_string(config, "availability_arg"),
    )


def custom_config_payload(
    config: CustomRuntimeConfig | None,
) -> dict[str, object] | None:
    if config is None:
        return None
    return {
        "profile": config.profile,
        "command": config.command,
        "model": config.model,
        "args": list(config.args),
        "prompt_mode": config.prompt_mode,
        "prompt_arg": config.prompt_arg,
        "model_arg": config.model_arg,
        "structured_output": config.structured_output,
        "availability_arg": config.availability_arg,
    }


def _selected_profile_config(
    profile: str | None,
    selected_harness_config: dict[str, Any],
) -> dict[str, Any]:
    selected_profile = profile or _optional_string(selected_harness_config, "profile")
    if selected_profile is None:
        return selected_harness_config
    profiles = selected_harness_config.get("profiles")
    if not isinstance(profiles, dict):
        raise LaunchError(
            f"Custom harness profile {selected_profile!r} is not configured."
        )
    profile_config = profiles.get(selected_profile)
    if not isinstance(profile_config, dict):
        raise LaunchError(
            f"Custom harness profile {selected_profile!r} is not configured."
        )
    merged = dict(selected_harness_config)
    merged.pop("profiles", None)
    merged.update(profile_config)
    return merged


def _validate_custom_values(config: dict[str, Any], *, source: str) -> None:
    prompt_mode = _optional_string(config, "prompt_mode")
    if prompt_mode is not None and prompt_mode not in _CUSTOM_PROMPT_MODES:
        raise LaunchError(f"Config key 'prompt_mode' is invalid in {source}")
    structured_output = _optional_string(config, "structured_output")
    if (
        structured_output is not None
        and structured_output not in _CUSTOM_STRUCTURED_OUTPUT
    ):
        raise LaunchError(f"Config key 'structured_output' is invalid in {source}")
