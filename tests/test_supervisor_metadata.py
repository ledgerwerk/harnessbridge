from __future__ import annotations

from harnessbridge.runtime.supervisor_metadata import estimate_prompt_tokens


def test_estimate_prompt_tokens_returns_none_for_blank_prompt() -> None:
    assert estimate_prompt_tokens("   \n\t") is None


def test_estimate_prompt_tokens_uses_stable_heuristic() -> None:
    assert estimate_prompt_tokens("fix tests") == 3
    assert estimate_prompt_tokens("run pytest and summarize result") == 8
