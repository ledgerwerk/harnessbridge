from __future__ import annotations

import pytest

from harnessbridge.errors import LaunchError
from harnessbridge.model_refs import parse_model_ref, resolve_model_ref


def test_parse_model_ref_supports_provider_and_thinking_suffix() -> None:
    parsed = parse_model_ref("anthropic/claude-sonnet-4:high")

    assert parsed.provider == "anthropic"
    assert parsed.model == "claude-sonnet-4"
    assert parsed.thinking == "high"
    assert parsed.canonical == "anthropic/claude-sonnet-4:high"


def test_resolve_model_ref_applies_fallback_provider() -> None:
    resolved = resolve_model_ref("gpt-5", fallback_provider="openai")

    assert resolved is not None
    assert resolved.provider == "openai"
    assert resolved.model == "gpt-5"
    assert resolved.canonical == "openai/gpt-5"


def test_resolve_model_ref_rejects_conflicting_explicit_provider() -> None:
    with pytest.raises(LaunchError, match="Explicit provider conflicts"):
        resolve_model_ref(
            "openai/gpt-5",
            explicit_provider="anthropic",
        )
