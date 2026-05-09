from __future__ import annotations

from dataclasses import dataclass

from harnessbridge.errors import LaunchError


@dataclass(slots=True, frozen=True)
class ResolvedModelRef:
    provider: str | None
    model: str
    thinking: str | None = None
    raw: str | None = None

    @property
    def canonical(self) -> str:
        value = self.model
        if self.provider is not None:
            value = f"{self.provider}/{value}"
        if self.thinking is not None:
            value = f"{value}:{self.thinking}"
        return value


def parse_model_ref(value: str) -> ResolvedModelRef:
    raw = value.strip()
    if not raw:
        raise LaunchError("Model reference must not be empty.")
    head = raw
    thinking: str | None = None
    if ":" in head:
        base, suffix = head.rsplit(":", 1)
        if not base.strip() or not suffix.strip():
            raise LaunchError(f"Invalid model reference {value!r}.")
        head = base.strip()
        thinking = suffix.strip()
    provider: str | None = None
    model = head
    if "/" in head:
        provider_part, model_part = head.split("/", 1)
        if not provider_part.strip() or not model_part.strip():
            raise LaunchError(f"Invalid model reference {value!r}.")
        provider = provider_part.strip()
        model = model_part.strip()
    elif not head.strip():
        raise LaunchError(f"Invalid model reference {value!r}.")
    return ResolvedModelRef(
        provider=provider,
        model=model.strip(),
        thinking=thinking,
        raw=raw,
    )


def resolve_model_ref(
    value: str | None,
    *,
    explicit_provider: str | None = None,
    fallback_provider: str | None = None,
) -> ResolvedModelRef | None:
    if value is None:
        return None
    parsed = parse_model_ref(value)
    normalized_explicit_provider = _normalize_optional(explicit_provider)
    normalized_fallback_provider = _normalize_optional(fallback_provider)
    if (
        parsed.provider is not None
        and normalized_explicit_provider is not None
        and parsed.provider != normalized_explicit_provider
    ):
        raise LaunchError(
            "Explicit provider conflicts with model reference: "
            f"{normalized_explicit_provider!r} != {parsed.provider!r}."
        )
    return ResolvedModelRef(
        provider=(
            parsed.provider
            or normalized_explicit_provider
            or normalized_fallback_provider
        ),
        model=parsed.model,
        thinking=parsed.thinking,
        raw=parsed.raw,
    )


def _normalize_optional(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None
