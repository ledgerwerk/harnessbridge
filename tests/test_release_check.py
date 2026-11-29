from __future__ import annotations

import sys
from pathlib import Path

import pytest

from scripts.release_check import ReleaseGateFailure, run_gate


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
