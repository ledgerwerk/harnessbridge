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
    monkeypatch.setattr(release_check, "DISTRIBUTIONS", (("harnessbridge", source),))

    def fake_run_gate(package, gate, command, *, cwd, capture_output=False):
        assert cwd == source
        assert command[-1] == "."
        output_dir = Path(command[command.index("--outdir") + 1])
        (output_dir / "harnessbridge-0.1.0-py3-none-any.whl").touch()
        (output_dir / "harnessbridge-0.1.0.tar.gz").touch()
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(release_check, "run_gate", fake_run_gate)

    artifacts = release_check._build_artifacts(tmp_path / "artifacts")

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
            f"Name: harnessbridge\nVersion: {metadata_version}\n",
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
