from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone

SCHEMA_VERSION = 1


def envelope(payload: Mapping[str, object]) -> dict[str, object]:
    data = dict(payload)
    if "kind" not in data:
        inferred_kind = _infer_kind(data)
        if inferred_kind is not None:
            data["kind"] = inferred_kind
    version = data.get("version")
    if not isinstance(version, int):
        version = SCHEMA_VERSION
    data.setdefault("version", version)
    data.setdefault("schema_version", version)
    data.setdefault("generated_at", _generated_at())
    return data


def _infer_kind(payload: Mapping[str, object]) -> str | None:
    kind = payload.get("kind")
    if isinstance(kind, str):
        return kind
    if "error" in payload:
        return "error"
    return None


def _generated_at() -> str:
    return datetime.now(timezone.utc).isoformat()
