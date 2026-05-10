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
    require_optional_string_table as _require_optional_string_table,
)
from harnessbridge.errors import LaunchError

_TOP_LEVEL_STRING_KEYS = (
    "harness",
    "model",
    "agent_name",
    "variant",
    "cwd",
    "done_file",
    "prompt_template_file",
)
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
_BOOL_KEYS = ("collect_events", "collect_usage", "json", "disable_extensions")
_SESSION_MODE_KEYS = ("session_mode",)


def _validate_runtime_keys(
    config: dict[str, Any],
    *,
    source: str,
    string_keys: tuple[str, ...],
) -> None:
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


def validate_config_data(data: dict[str, Any], config_path: Path) -> None:
    _validate_runtime_keys(
        data,
        source=str(config_path),
        string_keys=_TOP_LEVEL_STRING_KEYS,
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
    _validate_opencode_config_section(
        data.get("opencode"),
        source=f"{config_path} [opencode]",
        required=False,
    )
    _validate_copilot_config_section(
        data.get("copilot"),
        source=f"{config_path} [copilot]",
        required=False,
    )
    _validate_pi_config_section(
        data.get("pi"),
        source=f"{config_path} [pi]",
        required=False,
    )
    _validate_codex_config_section(
        data.get("codex"),
        source=f"{config_path} [codex]",
        required=False,
    )

    harnesses = data.get("harnesses")
    if harnesses is None:
        return
    if not isinstance(harnesses, dict):
        raise LaunchError(f"Config key 'harnesses' must be a table in {config_path}")
    for harness_name, harness_config in harnesses.items():
        if not isinstance(harness_name, str) or not isinstance(harness_config, dict):
            raise LaunchError(
                "Config section 'harnesses' must contain tables keyed by "
                f"harness name in {config_path}"
            )
        source = f"{config_path} [harnesses.{harness_name}]"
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
