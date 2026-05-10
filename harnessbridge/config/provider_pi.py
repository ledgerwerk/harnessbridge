from __future__ import annotations

from harnessbridge.adapters.pi_support import (
    PiRuntimeConfig,
)
from harnessbridge.adapters.pi_support import (
    normalize_resume_target as _normalize_pi_resume_target,
)
from harnessbridge.adapters.pi_support import (
    normalize_thinking_level as _normalize_pi_thinking,
)
from harnessbridge.config.provider_shared import resolve_provider_value
from harnessbridge.config.validation import optional_bool as _optional_bool
from harnessbridge.config.validation import optional_string as _optional_string
from harnessbridge.config.validation import (
    optional_string_list as _optional_string_list,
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
from harnessbridge.errors import LaunchError
from harnessbridge.model_refs import resolve_model_ref as _resolve_model_ref

_PI_STRING_KEYS = ("provider", "variant", "thinking", "session_dir", "resume")
_PI_BOOL_KEYS = ("no_tools", "no_session", "continue_last", "offline")
_PI_STRING_LIST_KEYS = ("tools",)


def validate_pi_config_section(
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
    for key in _PI_STRING_KEYS:
        _require_optional_string(config, key, source=source)
    for key in _PI_BOOL_KEYS:
        _require_optional_bool(config, key, source=source)
    for key in _PI_STRING_LIST_KEYS:
        _require_optional_string_list(config, key, source=source)
    resolved_variant = _normalize_pi_thinking(_optional_string(config, "variant"))
    resolved_thinking = _normalize_pi_thinking(_optional_string(config, "thinking"))
    if (
        resolved_variant is not None
        and resolved_thinking is not None
        and resolved_variant != resolved_thinking
    ):
        raise LaunchError(
            "PI config keys 'variant' and 'thinking' conflict in "
            f"{source}: {resolved_variant!r} != {resolved_thinking!r}."
        )
    _normalize_pi_resume_target(_optional_string(config, "resume"))


def build_pi_runtime_config(
    *,
    model: str | None,
    variant: str | None,
    resolved_variant: str | None,
    provider: str | None,
    thinking: str | None,
    tools: tuple[str, ...] | None,
    no_tools: bool | None,
    no_session: bool | None,
    session_dir: str | None,
    continue_last: bool | None,
    resume: str | None,
    offline: bool | None,
    selected_harness_config: dict[str, object],
    provider_defaults: dict[str, object],
) -> PiRuntimeConfig:
    explicit_variant = _normalize_pi_thinking(variant)
    explicit_thinking = _normalize_pi_thinking(thinking)
    if (
        explicit_variant is not None
        and explicit_thinking is not None
        and explicit_variant != explicit_thinking
    ):
        raise LaunchError("PI options --variant and --pi-thinking conflict.")
    configured_provider = resolve_provider_value(
        explicit_value=provider,
        selected_harness_config=selected_harness_config,
        provider_defaults=provider_defaults,
        key="provider",
        getter=_optional_string,
        default=None,
    )
    resolved_model = _resolve_model_ref(
        model,
        explicit_provider=provider,
        fallback_provider=configured_provider,
    )
    if (
        resolved_model is not None
        and resolved_model.thinking is not None
        and explicit_variant is not None
        and resolved_model.thinking != explicit_variant
    ):
        raise LaunchError("PI model thinking suffix and --variant conflict.")
    if (
        resolved_model is not None
        and resolved_model.thinking is not None
        and explicit_thinking is not None
        and resolved_model.thinking != explicit_thinking
    ):
        raise LaunchError("PI model thinking suffix and --pi-thinking conflict.")
    configured_thinking = _normalize_pi_thinking(
        resolve_provider_value(
            explicit_value=thinking,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="thinking",
            getter=_optional_string,
            default=None,
        )
    )
    configured_variant = _normalize_pi_thinking(
        resolve_provider_value(
            explicit_value=None,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="variant",
            getter=_optional_string,
            default=resolved_variant,
        )
    )
    effective_variant = (
        explicit_thinking
        or explicit_variant
        or (resolved_model.thinking if resolved_model is not None else None)
        or configured_thinking
        or configured_variant
    )
    resolved_tools = resolve_provider_value(
        explicit_value=tools,
        selected_harness_config=selected_harness_config,
        provider_defaults=provider_defaults,
        key="tools",
        getter=_optional_string_list,
        default=(),
    )
    resolved_no_tools = resolve_provider_value(
        explicit_value=no_tools,
        selected_harness_config=selected_harness_config,
        provider_defaults=provider_defaults,
        key="no_tools",
        getter=_optional_bool,
        default=None,
    )
    resolved_continue_last = resolve_provider_value(
        explicit_value=continue_last,
        selected_harness_config=selected_harness_config,
        provider_defaults=provider_defaults,
        key="continue_last",
        getter=_optional_bool,
        default=None,
    )
    resolved_resume = _normalize_pi_resume_target(
        resolve_provider_value(
            explicit_value=resume,
            selected_harness_config=selected_harness_config,
            provider_defaults=provider_defaults,
            key="resume",
            getter=_optional_string,
            default=None,
        )
    )
    resolved_session_dir = resolve_provider_value(
        explicit_value=session_dir,
        selected_harness_config=selected_harness_config,
        provider_defaults=provider_defaults,
        key="session_dir",
        getter=_optional_string,
        default=None,
    )
    resolved_offline = resolve_provider_value(
        explicit_value=offline,
        selected_harness_config=selected_harness_config,
        provider_defaults=provider_defaults,
        key="offline",
        getter=_optional_bool,
        default=None,
    )
    resolved_no_session = resolve_provider_value(
        explicit_value=no_session,
        selected_harness_config=selected_harness_config,
        provider_defaults=provider_defaults,
        key="no_session",
        getter=_optional_bool,
        default=None,
    )
    session_requested = bool(
        resolved_continue_last
        or resolved_resume is not None
        or resolved_session_dir is not None
    )
    if resolved_no_session is None:
        resolved_no_session = not session_requested
    if resolved_continue_last and resolved_resume is not None:
        raise LaunchError("PI options --pi-continue and --pi-resume conflict.")
    if resolved_no_session and session_requested:
        raise LaunchError(
            "PI session options require --pi-session or no configured no_session=true."
        )
    if resolved_no_tools and resolved_tools:
        raise LaunchError("PI options --pi-no-tools and --pi-tool conflict.")
    return PiRuntimeConfig(
        provider=(
            resolved_model.provider
            if resolved_model is not None
            else configured_provider
        ),
        resolved_model=(
            resolved_model.canonical if resolved_model is not None else None
        ),
        model_name=resolved_model.model if resolved_model is not None else None,
        model_thinking=(
            resolved_model.thinking if resolved_model is not None else None
        ),
        variant=effective_variant,
        thinking=effective_variant,
        tools=resolved_tools,
        no_tools=resolved_no_tools,
        no_session=resolved_no_session,
        session_dir=resolved_session_dir,
        continue_last=resolved_continue_last,
        resume=resolved_resume,
        offline=resolved_offline,
    )


def pi_config_payload(
    config: PiRuntimeConfig | None,
) -> dict[str, object] | None:
    if config is None:
        return None
    return {
        "provider": config.provider,
        "variant": config.variant,
        "thinking": config.thinking,
        "tools": list(config.tools),
        "no_tools": config.no_tools,
        "no_session": config.no_session,
        "session_dir": config.session_dir,
        "continue_last": config.continue_last,
        "resume": config.resume,
        "offline": config.offline,
    }
