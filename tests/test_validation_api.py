from __future__ import annotations

from types import SimpleNamespace

from harnessbridge.plugins.contracts import ProviderValidationIssue
from harnessbridge.requests import AccessPolicy
from harnessbridge.validation_api import ValidationIssue, _access_policy_issues


class FakeAccessPolicyHooks:
    def validate_access_policy(
        self, access: AccessPolicy, *, harness: str
    ) -> tuple[ProviderValidationIssue, ...]:
        assert access.network is True
        assert harness == "fake"
        return (
            ProviderValidationIssue(
                level="warn",
                code="fake.network_unmapped",
                message="Fake network policy is unsupported.",
                field="access.network",
            ),
        )


def test_access_policy_validation_uses_optional_provider_hook(monkeypatch) -> None:
    monkeypatch.setattr(
        "harnessbridge.validation_api.get_plugin",
        lambda name: SimpleNamespace(config=FakeAccessPolicyHooks()),
    )

    issues = _access_policy_issues("fake", AccessPolicy(network=True))

    assert issues == [
        ValidationIssue(
            level="warn",
            code="fake.network_unmapped",
            message="Fake network policy is unsupported.",
            field="access.network",
        )
    ]


def test_access_policy_validation_has_generic_fallback(monkeypatch) -> None:
    monkeypatch.setattr(
        "harnessbridge.validation_api.get_plugin",
        lambda name: SimpleNamespace(config=object()),
    )

    issues = _access_policy_issues("third-party", AccessPolicy(network=True))

    assert issues == [
        ValidationIssue(
            level="warn",
            code="access.unsupported",
            message="Harness 'third-party' does not map generic access policy fields.",
            field="access",
        )
    ]


def test_access_policy_validation_ignores_empty_policy(monkeypatch) -> None:
    monkeypatch.setattr(
        "harnessbridge.validation_api.get_plugin",
        lambda name: SimpleNamespace(config=object()),
    )

    assert _access_policy_issues("third-party", AccessPolicy()) == []
