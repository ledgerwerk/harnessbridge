from __future__ import annotations

from harnessbridge.adapters.codex_support import CodexRuntimeConfig
from harnessbridge.config.provider_shared import resolve_provider_value
from harnessbridge.config.validation import optional_bool as _optional_bool
from harnessbridge.config.validation import optional_string as _optional_string
from harnessbridge.config.validation import (
    optional_string_list as _optional_string_list,
)
from harnessbridge.config.validation import (
    optional_string_table as _optional_string_table,
)
from harnessbridge.config.validation import (
    require_optional_bool as _require_optional_bool,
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

_CODEX_BOOL_KEYS = ("ephemeral", "dangerously_bypass_approvals_and_sandbox")
_CODEX_STRING_KEYS = ("sandbox", "profile")
_CODEX_STRING_LIST_KEYS = ("add_dirs",)
_CODEX_STRING_TABLE_KEYS = ("config_overrides",)


def validate_codex_config_section(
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
    if not config:
        return
    for key in _CODEX_BOOL_KEYS:
        _require_optional_bool(config, key, source=source)
    for key in _CODEX_STRING_KEYS:
        _require_optional_string(config, key, source=source)
    for key in _CODEX_STRING_LIST_KEYS:
        _require_optional_string_list(config, key, source=source)
    for key in _CODEX_STRING_TABLE_KEYS:
        _require_optional_string_table(config, key, source=source)
    _validate_codex_config_combinations(config, source=source)


def _validate_codex_config_combinations(
    config: dict[str, object],
    *,
    source: str,
) -> None:
    bypass = config.get("dangerously_bypass_approvals_and_sandbox")
    sandbox = config.get("sandbox")
    if bypass is True and sandbox:
        raise LaunchError(
            f"Config in {source}: cannot set both "
            "'dangerously_bypass_approvals_and_sandbox = true' and 'sandbox' — "
            "the bypass flag already disables sandboxing."
        )


def build_codex_runtime_config(
    *,
    ephemeral: bool | None,
    sandbox: str | None = None,
    profile: str | None = None,
    add_dirs: tuple[str, ...] | None = None,
    config_overrides: dict[str, str] | None = None,
    dangerously_bypass_approvals_and_sandbox: bool | None = None,
    selected_harness_config: dict[str, object],
) -> CodexRuntimeConfig:
    resolved_config_overrides = resolve_provider_value(
        explicit_value=config_overrides,
        selected_harness_config=selected_harness_config,
        key="config_overrides",
        getter=_optional_string_table,
        default=None,
    )
    if resolved_config_overrides is not None:
        for key in resolved_config_overrides:
            if not key.strip():
                raise LaunchError("Config override key must not be empty.")
    resolved_add_dirs_raw = resolve_provider_value(
        explicit_value=add_dirs,
        selected_harness_config=selected_harness_config,
        key="add_dirs",
        getter=_optional_string_list,
        default=None,
    )
    resolved_add_dirs: tuple[str, ...] = (
        tuple(resolved_add_dirs_raw) if resolved_add_dirs_raw is not None else ()
    )
    return CodexRuntimeConfig(
        ephemeral=resolve_provider_value(
            explicit_value=ephemeral,
            selected_harness_config=selected_harness_config,
            key="ephemeral",
            getter=_optional_bool,
            default=None,
        ),
        sandbox=resolve_provider_value(
            explicit_value=sandbox,
            selected_harness_config=selected_harness_config,
            key="sandbox",
            getter=_optional_string,
            default=None,
        ),
        profile=resolve_provider_value(
            explicit_value=profile,
            selected_harness_config=selected_harness_config,
            key="profile",
            getter=_optional_string,
            default=None,
        ),
        add_dirs=resolved_add_dirs,
        config_overrides=resolved_config_overrides,
        dangerously_bypass_approvals_and_sandbox=resolve_provider_value(
            explicit_value=dangerously_bypass_approvals_and_sandbox,
            selected_harness_config=selected_harness_config,
            key="dangerously_bypass_approvals_and_sandbox",
            getter=_optional_bool,
            default=None,
        ),
    )


def codex_config_payload(
    config: CodexRuntimeConfig | None,
) -> dict[str, object] | None:
    """Return provider settings payload for preview/dry-run.

    Note: config_overrides are included in full. Dry-run is a debugging tool
    and may expose sensitive values (consistent with existing README behaviour).
    """
    if config is None:
        return None
    payload: dict[str, object] = {}
    if config.ephemeral is not None:
        payload["ephemeral"] = config.ephemeral
    if config.sandbox is not None:
        payload["sandbox"] = config.sandbox
    if config.profile is not None:
        payload["profile"] = config.profile
    if config.add_dirs:
        payload["add_dirs"] = list(config.add_dirs)
    if config.config_overrides:
        payload["config_overrides"] = dict(config.config_overrides)
    if config.dangerously_bypass_approvals_and_sandbox is not None:
        payload["dangerously_bypass_approvals_and_sandbox"] = (
            config.dangerously_bypass_approvals_and_sandbox
        )
    return payload or None
