from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from scripts import release_check
from scripts.release_check import ReleaseGateFailure, run_gate
from scripts.verify_install_matrix import verify_core_wheel_contents


def test_missing_release_gate_reports_package_and_gate(tmp_path: Path) -> None:
    with pytest.raises(ReleaseGateFailure) as exc_info:
        run_gate(
            "harnessbridge-cli",
            "missing release tool",
            [str(tmp_path / "missing-tool")],
            cwd=tmp_path,
        )

    assert "harnessbridge-cli / missing release tool" in str(exc_info.value)
    assert "was not found" in str(exc_info.value)


def test_failing_release_gate_reports_package_and_exit_code(tmp_path: Path) -> None:
    with pytest.raises(ReleaseGateFailure) as exc_info:
        run_gate(
            "harnessbridge-pi",
            "provider tests",
            [sys.executable, "-c", "raise SystemExit(23)"],
            cwd=tmp_path,
        )

    assert "harnessbridge-pi / provider tests" in str(exc_info.value)
    assert "status 23" in str(exc_info.value)


def test_git_worktree_gate_requires_full_history_tags_and_clean_status(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    outputs = iter(("true", "false", "abc123", "v0.1.0", ""))
    commands: list[list[str]] = []

    def fake_run_gate(package, gate, command, *, cwd, capture_output=False):
        commands.append(list(command))
        return subprocess.CompletedProcess(command, 0, stdout=next(outputs), stderr="")

    monkeypatch.setattr(release_check, "run_gate", fake_run_gate)

    release_check._verify_git_worktree("harnessbridge", tmp_path)

    assert [command[1:] for command in commands] == [
        ["rev-parse", "--is-inside-work-tree"],
        ["rev-parse", "--is-shallow-repository"],
        ["rev-parse", "--verify", "HEAD"],
        ["tag", "--list"],
        ["status", "--porcelain", "--untracked-files=all"],
    ]


def test_git_worktree_gate_rejects_uncommitted_changes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    outputs = iter(("true", "false", "abc123", "v0.1.0", " M tracked.py"))

    def fake_run_gate(package, gate, command, *, cwd, capture_output=False):
        return subprocess.CompletedProcess(command, 0, stdout=next(outputs), stderr="")

    monkeypatch.setattr(release_check, "run_gate", fake_run_gate)

    with pytest.raises(ReleaseGateFailure, match="clean worktree"):
        release_check._verify_git_worktree("harnessbridge", tmp_path)


def test_build_artifacts_uses_each_real_repository_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    source = tmp_path / "harnessbridge"
    source.mkdir()

    def fake_run_gate(package, gate, command, *, cwd, capture_output=False):
        assert cwd == source
        assert command[-1] == "."
        output_dir = Path(command[command.index("--outdir") + 1])
        (output_dir / "harnessbridge-0.1.0-py3-none-any.whl").touch()
        (output_dir / "harnessbridge-0.1.0.tar.gz").touch()
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(release_check, "run_gate", fake_run_gate)

    artifacts = release_check._build_artifacts(
        tmp_path / "artifacts", (("harnessbridge", source),)
    )

    assert len(artifacts["harnessbridge"]) == 2


def _write_core_wheel(
    path: Path, generated_version: str, metadata_version: str
) -> None:
    with zipfile.ZipFile(path, "w") as wheel:
        wheel.writestr("harnessbridge/py.typed", "")
        wheel.writestr(
            "harnessbridge-1.2.3.dist-info/licenses/LICENSE",
            "Apache License, Version 2.0",
        )
        wheel.writestr(
            "harnessbridge/_version.py",
            f"__version__ = version = {generated_version!r}\n",
        )
        wheel.writestr(
            "harnessbridge-1.2.3.dist-info/METADATA",
            f"Name: harnessbridge\nVersion: {metadata_version}\n"
            "Requires-Python: >=3.10\n",
        )


def test_core_wheel_generated_version_matches_metadata(tmp_path: Path) -> None:
    wheel = tmp_path / "harnessbridge.whl"
    _write_core_wheel(wheel, "1.2.3", "1.2.3")

    verify_core_wheel_contents(wheel)


def test_core_wheel_rejects_generated_version_metadata_mismatch(tmp_path: Path) -> None:
    wheel = tmp_path / "harnessbridge.whl"
    _write_core_wheel(wheel, "1.2.3", "1.2.4")

    with pytest.raises(AssertionError, match="1.2.3.*1.2.4"):
        verify_core_wheel_contents(wheel)


def test_core_scope_does_not_resolve_sibling_paths(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class UnavailableWorkspace:
        def __truediv__(self, value: str) -> Path:
            raise AssertionError(f"core scope accessed workspace path {value}")

    monkeypatch.setattr(release_check, "WORKSPACE", UnavailableWorkspace())

    assert release_check._distributions_for_scope("core") == (
        ("harnessbridge", release_check.ROOT),
    )


def test_workspace_scope_resolves_all_distribution_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(release_check, "WORKSPACE", tmp_path)

    distributions = release_check._distributions_for_scope("workspace")

    assert tuple(package for package, _ in distributions) == (
        "harnessbridge",
        *release_check.WORKSPACE_PACKAGE_NAMES,
    )
    assert distributions[1][1] == tmp_path / "harnessbridge-cli"


def test_unknown_release_scope_fails_clearly() -> None:
    with pytest.raises(ValueError, match="expected 'core' or 'workspace'"):
        release_check._distributions_for_scope("provider")


def test_core_release_scope_requires_the_target_release_version() -> None:
    release_check._verify_release_versions({"harnessbridge": "0.1.0"}, scope="core")

    with pytest.raises(ReleaseGateFailure, match="expected 0.1.0, got 0.1.1"):
        release_check._verify_release_versions({"harnessbridge": "0.1.1"}, scope="core")


def test_workspace_scope_accepts_independent_compatible_versions() -> None:
    release_check._verify_release_versions(
        {
            "harnessbridge": "0.1.1",
            "harnessbridge-cli": "0.1.5",
            "harnessbridge-pi": "1.2.0",
        },
        scope="workspace",
    )


def test_workspace_scope_rejects_incompatible_core_version() -> None:
    with pytest.raises(ReleaseGateFailure, match="outside declared range"):
        release_check._verify_release_versions(
            {
                "harnessbridge": "0.2.0",
                "harnessbridge-cli": "0.1.5",
                "harnessbridge-pi": "1.2.0",
            },
            scope="workspace",
        )


def test_core_release_orchestration_uses_only_core_distribution(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    core_only = (("harnessbridge", release_check.ROOT),)
    observed: list[tuple[str, object]] = []

    class UnavailableWorkspace:
        def __truediv__(self, value: str) -> Path:
            raise AssertionError(f"core release scope accessed {value}")

    monkeypatch.setattr(release_check, "WORKSPACE", UnavailableWorkspace())
    monkeypatch.setattr(
        release_check,
        "_verify_worktrees",
        lambda distributions, *, expected_tag=None: observed.append(
            ("worktrees", (distributions, expected_tag))
        ),
    )
    monkeypatch.setattr(
        release_check,
        "_test_distributions",
        lambda distributions, *, scope: observed.append(
            ("tests", (distributions, scope))
        ),
    )
    monkeypatch.setattr(
        release_check,
        "_quality_gates",
        lambda build_root, distributions: observed.append(("quality", distributions)),
    )
    monkeypatch.setattr(
        release_check,
        "_build_artifacts",
        lambda output_root, distributions: {"harnessbridge": []},
    )
    monkeypatch.setattr(
        release_check,
        "_verify_artifacts",
        lambda artifacts, *, scope: {"harnessbridge": tmp_path / "core.whl"},
    )
    monkeypatch.setattr(
        release_check,
        "run_gate",
        lambda package, gate, command, **kwargs: observed.append(
            ("matrix", (package, command))
        ),
    )
    monkeypatch.setattr(release_check.shutil, "which", lambda name: "/python")
    monkeypatch.setattr(
        release_check,
        "_install_all_wheels",
        lambda *args, **kwargs: tmp_path / "venv",
    )
    monkeypatch.setattr(
        release_check,
        "_provider_dry_runs",
        lambda *args: pytest.fail("core scope must not run provider dry-runs"),
    )

    release_check.run_release_check("core")

    assert ("tests", (core_only, "core")) in observed
    assert ("quality", core_only) in observed
    assert all(
        value[0] == core_only for label, value in observed if label == "worktrees"
    )
    assert all(
        value[1] == release_check.CORE_RELEASE_TAG
        for label, value in observed
        if label == "worktrees"
    )
    assert all(
        value[1][-2:] == ["--scope", "core"]
        for label, value in observed
        if label == "matrix"
    )
