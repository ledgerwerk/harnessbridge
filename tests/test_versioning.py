from __future__ import annotations

from importlib.metadata import PackageNotFoundError

from harnessbridge import versioning


def test_get_version_uses_installed_distribution_metadata(monkeypatch) -> None:
    monkeypatch.setattr(versioning, "pkg_version", lambda _name: "0.2.0")

    assert versioning.get_version() == "0.2.0"


def test_get_version_falls_back_to_source_version(monkeypatch) -> None:
    def missing_distribution(_name: str) -> str:
        raise PackageNotFoundError("harnessbridge")

    monkeypatch.setattr(versioning, "pkg_version", missing_distribution)

    assert versioning.get_version() == versioning.SOURCE_VERSION
