from __future__ import annotations

import sys
from pathlib import Path

import pytest

from scripts import verify_install_matrix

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
        "sphinx-rtd-theme",
    }
    assert "Environment :: Console" not in metadata["project"]["classifiers"]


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


def test_core_install_scope_does_not_resolve_sibling_paths(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class CoreOnlyRoot:
        @property
        def parent(self) -> Path:
            raise AssertionError("core install scope accessed sibling paths")

    monkeypatch.setattr(verify_install_matrix, "ROOT", CoreOnlyRoot())

    assert verify_install_matrix._distributions_for_scope("core") == {
        "core": verify_install_matrix.CORE_DISTRIBUTION
    }


def test_workspace_install_scope_resolves_distribution_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(verify_install_matrix, "ROOT", tmp_path)

    distributions = verify_install_matrix._distributions_for_scope("workspace")

    assert tuple(distributions) == (
        "core",
        "cli",
        "pi",
        "codex",
        "opencode",
        "copilot",
        "custom",
    )
    assert distributions["pi"][1] == tmp_path.parent / "harnessbridge-pi"


def test_core_install_matrix_builds_only_core_wheel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    build_commands: list[list[str]] = []

    def fake_build(command: list[str], *, check: bool) -> None:
        build_commands.append(command)
        output_dir = Path(command[command.index("--outdir") + 1])
        (output_dir / "harnessbridge-0.1.0-py3-none-any.whl").touch()

    def fail_broken_build(wheel_dir: Path) -> Path:
        raise AssertionError("core scope must not build the broken provider fixture")

    monkeypatch.setattr(verify_install_matrix.subprocess, "run", fake_build)
    monkeypatch.setattr(
        verify_install_matrix,
        "build_broken_provider_wheel",
        fail_broken_build,
    )

    wheels = verify_install_matrix.build_wheels(tmp_path, "core")

    assert tuple(wheels) == ("core",)
    assert len(build_commands) == 1
    assert build_commands[0][-1] == str(verify_install_matrix.ROOT)


def test_ci_runs_core_wheel_smoke_for_supported_python_versions() -> None:
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")

    assert 'python-version: ["3.10", "3.11", "3.12", "3.13"]' in workflow
    assert "python scripts/verify_install_matrix.py --scope core" in workflow


def test_release_workflows_keep_core_and_workspace_scopes_separate() -> None:
    release_workflow = (ROOT / ".github/workflows/release.yml").read_text(
        encoding="utf-8"
    )
    workspace_workflow = (
        ROOT / ".github/workflows/workspace-integration.yml"
    ).read_text(encoding="utf-8")

    assert '- "v0.1.0"' in release_workflow
    assert "python scripts/release_check.py --scope core" in release_workflow
    for version in ("3.10", "3.11", "3.12", "3.13"):
        assert f'python-version: "{version}"' in release_workflow
    assert "python scripts/release_check.py --scope workspace" in workspace_workflow
    assert "same release tag in all seven repositories" not in workspace_workflow
    assert "inputs.workspace_ref || 'main'" in workspace_workflow
