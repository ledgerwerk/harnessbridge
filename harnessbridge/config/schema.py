from __future__ import annotations

from pathlib import Path
from typing import Any

from harnessbridge.config.providers import (
    validate_codex_config_section as _validate_codex_config_section,
)
from harnessbridge.config.providers import (
    validate_copilot_config_section as _validate_copilot_config_section,
)
from harnessbridge.config.providers import (
    validate_custom_config_section as _validate_custom_config_section,
)
from harnessbridge.config.providers import (
    validate_opencode_config_section as _validate_opencode_config_section,
)
from harnessbridge.config.providers import (
    validate_pi_config_section as _validate_pi_config_section,
)
from harnessbridge.config.validation import (
    require_optional_bool as _require_optional_bool,
)
from harnessbridge.config.validation import (
    require_optional_capture_strategy as _require_optional_capture_strategy,
)
from harnessbridge.config.validation import (
    require_optional_env_policy as _require_optional_env_policy,
)
from harnessbridge.config.validation import (
    require_optional_int as _require_optional_int,
)
from harnessbridge.config.validation import (
    require_optional_number as _require_optional_number,
)
from harnessbridge.config.validation import (
    require_optional_session_mode as _require_optional_session_mode,
)
from harnessbridge.config.validation import (
    require_optional_string as _require_optional_string,
)
from harnessbridge.config.validation import (
    require_optional_string_list as _require_optional_string_list,
)
from harnessbridge.config.validation import (
    require_optional_string_table as _require_optional_string_table,
)
from harnessbridge.errors import LaunchError

_PROVIDER_TABLE_KEY = "harness"
_REMOVED_PROVIDER_TABLE_KEY = "harnesses"
_HARNESSED_STRING_KEYS = (
    "model",
    "agent_name",
    "variant",
    "cwd",
    "done_file",
    "prompt_template_file",
)
_NUMBER_KEYS = (
    "timeout",
    "poll_interval_seconds",
    "terminate_grace_seconds",
    "kill_grace_seconds",
    "thread_join_timeout_seconds",
)
_INT_KEYS = (
    "max_stdout_bytes",
    "max_stderr_bytes",
    "max_combined_output_bytes",
)
_BOOL_KEYS = ("collect_events", "json", "disable_extensions")
_SESSION_MODE_KEYS = ("session_mode",)
_DEFAULT_PROFILE_KEY = "default_profile"
_SESSION_LEDGER_KEY = "session_ledger"
_SESSION_LEDGER_SCOPE_VALUES = frozenset({"transient", "all", "off"})
_FORBIDDEN_TOP_LEVEL_RUNTIME_KEYS = (
    "model",
    "agent_name",
    "variant",
    "session_mode",
    "cwd",
    "timeout",
    "done_file",
    "prompt_template_file",
    "poll_interval_seconds",
    "terminate_grace_seconds",
    "kill_grace_seconds",
    "thread_join_timeout_seconds",
    "capture_strategy",
    "max_stdout_bytes",
    "max_stderr_bytes",
    "max_combined_output_bytes",
    "collect_events",
    "collect_usage",
    "disable_extensions",
    "json",
    "env",
)
_FORBIDDEN_TOP_LEVEL_PROVIDER_SECTIONS = (
    "opencode",
    "copilot",
    "pi",
    "codex",
    "custom",
)
_ROOT_HARNESS_SECTION_ERROR = (
    "Config section [harness.<name>] is no longer supported in "
    "{config_path}. Move run settings to profiles/<profile>.toml."
)


def _validate_runtime_keys(
    config: dict[str, Any],
    *,
    source: str,
    string_keys: tuple[str, ...],
) -> None:
    if "collect_usage" in config:
        raise LaunchError(
            f"Config key 'collect_usage' is no longer supported in {source}."
        )
    for key in string_keys:
        _require_optional_string(config, key, source=source)
    for key in _NUMBER_KEYS:
        _require_optional_number(config, key, source=source)
    for key in _INT_KEYS:
        _require_optional_int(config, key, source=source)
    for key in _BOOL_KEYS:
        _require_optional_bool(config, key, source=source)
    for key in _SESSION_MODE_KEYS:
        _require_optional_session_mode(config, key, source=source)
    _require_optional_capture_strategy(
        config,
        "capture_strategy",
        source=source,
    )
    _require_optional_string_table(config, "env", source=source)
    _require_optional_env_policy(config, "env_policy", source=source)
    _require_optional_string_list(config, "pass_env", source=source)
    _require_optional_string_list(config, "unset_env", source=source)


def _validate_removed_sections(data: dict[str, Any], config_path: Path) -> None:
    if _REMOVED_PROVIDER_TABLE_KEY in data:
        raise LaunchError(
            f"Config section [harnesses] is no longer supported in {config_path}. "
            "Move provider tables to [harness.<name>]."
        )
    for key in _FORBIDDEN_TOP_LEVEL_RUNTIME_KEYS:
        if key in data:
            if key == "env":
                target = "[harness.<name>.env]"
            else:
                target = f"[harness.<name>].{key}"
            raise LaunchError(
                f"Config key '{key}' is no longer supported at top level in "
                f"{config_path}. Move it to {target}."
            )
    for section in _FORBIDDEN_TOP_LEVEL_PROVIDER_SECTIONS:
        if section in data:
            raise LaunchError(
                f"Config section [{section}] is no longer supported in {config_path}. "
                f"Move its keys to [harness.{section}]."
            )
    if "project" in data:
        raise LaunchError(
            "Config section [project] is no longer supported in harnessbridge."
        )
    if "ingest" in data:
        raise LaunchError(
            "Config section [ingest] is no longer supported in harnessbridge. "
            "Use taskingest configuration instead."
        )


def _validate_harness_table(data: dict[str, Any], config_path: Path) -> None:
    harnesses = data.get(_PROVIDER_TABLE_KEY)
    if harnesses is None:
        return
    if not isinstance(harnesses, dict):
        raise LaunchError(f"Config key 'harness' must be a table in {config_path}")
    for harness_name, harness_config in harnesses.items():
        if not isinstance(harness_name, str) or not isinstance(harness_config, dict):
            raise LaunchError(
                "Config section 'harness' must contain tables keyed by "
                f"harness name in {config_path}"
            )
        source = f"{config_path} [harness.{harness_name}]"
        _validate_runtime_keys(
            harness_config,
            source=source,
            string_keys=_HARNESSED_STRING_KEYS,
        )
        if harness_name == "opencode":
            _validate_opencode_config_section(
                harness_config,
                source=source,
                required=True,
            )
        if harness_name == "copilot":
            _validate_copilot_config_section(
                harness_config,
                source=source,
                required=True,
            )
        if harness_name == "pi":
            _validate_pi_config_section(
                harness_config,
                source=source,
                required=True,
            )
        if harness_name == "codex":
            _validate_codex_config_section(
                harness_config,
                source=source,
                required=True,
            )
        if harness_name == "custom":
            _validate_custom_config_section(
                harness_config,
                source=source,
                required=True,
            )


def _validate_session_ledger_table(data: dict[str, Any], config_path: Path) -> None:
    section = data.get(_SESSION_LEDGER_KEY)
    if section is None:
        return
    if not isinstance(section, dict):
        raise LaunchError(
            f"Config section [{_SESSION_LEDGER_KEY}] must be a table in {config_path}."
        )
    source = f"{config_path} [session_ledger]"
    for key in (
        "enabled",
        "store_prompts",
        "store_assistant_text",
        "export_for_toktrail",
    ):
        _require_optional_bool(section, key, source=source)
    _require_optional_string(section, "toktrail_scope", source=source)
    toktrail_scope = section.get("toktrail_scope")
    if (
        isinstance(toktrail_scope, str)
        and toktrail_scope not in _SESSION_LEDGER_SCOPE_VALUES
    ):
        allowed = ", ".join(sorted(_SESSION_LEDGER_SCOPE_VALUES))
        raise LaunchError(
            f"Config key 'toktrail_scope' in {source} must be one of: {allowed}."
        )


def validate_base_config_data(data: dict[str, Any], config_path: Path) -> None:
    _require_optional_string(data, "default_harness", source=str(config_path))
    _require_optional_string_table(data, _DEFAULT_PROFILE_KEY, source=str(config_path))
    harnesses = data.get(_PROVIDER_TABLE_KEY)
    if harnesses is not None:
        if not isinstance(harnesses, dict):
            raise LaunchError(
                f"Config key 'harness' is no longer supported at top level in "
                f"{config_path}. Use 'default_harness' instead."
            )
        raise LaunchError(
            _ROOT_HARNESS_SECTION_ERROR.format(config_path=config_path)
        )
    _validate_removed_sections(data, config_path)
    _validate_session_ledger_table(data, config_path)


def validate_profile_config_data(data: dict[str, Any], config_path: Path) -> None:
    if "default_harness" in data:
        raise LaunchError(
            "Config key 'default_harness' is not supported in profile files: "
            f"{config_path}"
        )
    if _DEFAULT_PROFILE_KEY in data:
        raise LaunchError(
            "Config section [default_profile] is not supported in profile files: "
            f"{config_path}"
        )
    if _SESSION_LEDGER_KEY in data:
        raise LaunchError(
            "Config section [session_ledger] is not supported in profile files: "
            f"{config_path}"
        )
    _validate_removed_sections(data, config_path)
    _validate_harness_table(data, config_path)


def validate_config_data(data: dict[str, Any], config_path: Path) -> None:
    validate_base_config_data(data, config_path)
