from __future__ import annotations

import sys
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[1]


def test_build_and_optional_dependency_configuration() -> None:
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    assert metadata["build-system"]["build-backend"] == "hatchling.build"
    assert metadata["tool"]["hatch"]["version"]["source"] == "vcs"
    assert metadata["tool"]["hatch"]["build"]["hooks"]["vcs"]["version-file"] == (
        "harnessbridge/_version.py"
    )
    assert (
        metadata["tool"]["hatch"]["build"]["targets"]["sdist"]["core-metadata-version"]
        == "2.4"
    )
    assert (
        metadata["tool"]["hatch"]["build"]["targets"]["wheel"]["core-metadata-version"]
        == "2.4"
    )
    assert metadata["project"]["license-files"] == ["LICENSE"]
    assert set(metadata["project"]["optional-dependencies"]["dev"]) == {
        "build",
        "mypy",
        "pytest",
        "ruff",
        "twine",
    }
    assert set(metadata["project"]["optional-dependencies"]["docs"]) == {
        "sphinx",
        "sphinx-autodoc-typehints",
        "sphinx-rtd-theme",
    }


def test_repository_local_tooling_license_and_ignored_version_file() -> None:
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    ignored = set((ROOT / ".gitignore").read_text(encoding="utf-8").splitlines())
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")

    assert (ROOT / ".ruff.toml").is_file()
    assert "mypy" in metadata["tool"]
    assert "pytest" in metadata["tool"]
    assert "harnessbridge/_version.py" in ignored
    assert "__pycache__/" in ignored
    assert "build/" in ignored
    assert "dist/" in ignored
    assert ".pytest_cache/" in ignored
    assert ".ruff_cache/" in ignored
    assert ".mypy_cache/" in ignored
    assert "Apache License" in license_text
    assert (
        "TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION" in license_text
    )
    assert "limitations under the License." in license_text
