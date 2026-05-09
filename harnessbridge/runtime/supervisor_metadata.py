from __future__ import annotations

import hashlib

from harnessbridge.config import RuntimeConfig


def runtime_warnings(
    *,
    stdout_truncated: bool,
    stderr_truncated: bool,
    stdout_bytes: int,
    stderr_bytes: int,
    final_message_path_used: bool,
    final_message: str | None,
) -> list[str] | None:
    warnings: list[str] = []
    if stdout_truncated:
        warnings.append(f"stdout truncated at {stdout_bytes} bytes by capture policy")
    if stderr_truncated:
        warnings.append(f"stderr truncated at {stderr_bytes} bytes by capture policy")
    if final_message_path_used and final_message is None:
        warnings.append("final message file enabled but no final message was produced")
    return warnings or None


def env_keys(
    runtime_config: RuntimeConfig | None,
    *,
    synthesized_env: dict[str, str] | None = None,
    provider_env: dict[str, str] | None = None,
) -> list[str] | None:
    keys: set[str] = set()
    if runtime_config is not None and runtime_config.env:
        keys.update(runtime_config.env)
    if synthesized_env:
        keys.update(synthesized_env)
    if provider_env:
        keys.update(provider_env)
    if not keys:
        return None
    return sorted(keys)


def runtime_setting(runtime_config: object, key: str, default: float) -> float:
    value = getattr(runtime_config, key, None)
    if value is None:
        return default
    assert isinstance(value, int | float)
    return value


def prompt_hash(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()


def prompt_preview(prompt: str, *, limit: int = 200) -> str | None:
    stripped = prompt.strip()
    if not stripped:
        return None
    if len(prompt) <= limit:
        return prompt
    return prompt[: limit - 3] + "..."


def estimate_prompt_tokens(prompt: str) -> int | None:
    stripped = prompt.strip()
    if not stripped:
        return None
    # Heuristic-only estimate: stable, dependency-free, and intentionally coarse.
    return max(1, (len(stripped) + 3) // 4)
