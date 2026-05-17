from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from harnessbridge.adapters import get_harness
from harnessbridge.client import HarnessClient
from harnessbridge.errors import HarnessError
from harnessbridge.models import PreviewResult
from harnessbridge.requests import AccessPolicy, HarnessRunSpec

ValidationLevel = Literal["ok", "warn", "error"]


@dataclass(slots=True, frozen=True)
class ValidationIssue:
    level: ValidationLevel
    code: str
    message: str
    field: str | None = None


@dataclass(slots=True, frozen=True)
class SpecValidationResult:
    ok: bool
    issues: tuple[ValidationIssue, ...]
    preview: PreviewResult | None = None


def validate_spec(spec: HarnessRunSpec) -> SpecValidationResult:
    issues: list[ValidationIssue] = []
    preview: PreviewResult | None = None
    try:
        harness = get_harness(spec.harness)
    except Exception as exc:
        issues.append(
            ValidationIssue(
                level="error",
                code="harness.unsupported",
                message=str(exc),
                field="harness",
            )
        )
        return SpecValidationResult(ok=False, issues=tuple(issues), preview=None)

    if not harness.is_available():
        issues.append(
            ValidationIssue(
                level="warn",
                code="harness.unavailable",
                message=f"{spec.harness!r} executable is not available on PATH.",
                field="harness",
            )
        )
    issues.extend(_access_policy_issues(spec.harness, spec.access))
    try:
        preview = HarnessClient.from_spec(spec).preview(
            "harnessbridge validation preflight"
        )
    except HarnessError as exc:
        issues.append(
            ValidationIssue(
                level="error",
                code="spec.prepare_failed",
                message=str(exc),
            )
        )
    return SpecValidationResult(
        ok=not any(issue.level == "error" for issue in issues),
        issues=tuple(issues),
        preview=preview,
    )


def _access_policy_issues(
    harness: str,
    access: AccessPolicy | None,
) -> list[ValidationIssue]:
    if access is None:
        return []
    issues: list[ValidationIssue] = []
    if harness not in {"codex", "copilot", "opencode"} and (
        access.sandbox is not None
        or access.approval is not None
        or access.network is not None
        or access.allow_urls
        or access.deny_urls
    ):
        issues.append(
            ValidationIssue(
                level="warn",
                code="access.unsupported",
                message=(
                    f"Harness {harness!r} does not map generic access policy fields."
                ),
                field="access",
            )
        )
    if harness == "codex" and access.network is not None:
        issues.append(
            ValidationIssue(
                level="warn",
                code="access.network_unmapped",
                message=(
                    "Codex mapping does not currently support explicit network policy."
                ),
                field="access.network",
            )
        )
    return issues
