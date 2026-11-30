from __future__ import annotations

import importlib
import importlib.metadata
import subprocess
import sys
from pathlib import Path

import pytest
from packaging.version import Version

import harnessbridge


def test_package_exposes_non_empty_version() -> None:
    assert isinstance(harnessbridge.__version__, str)
    assert harnessbridge.__version__


def test_generated_version_matches_installed_package_when_present() -> None:
    checkout_package = Path(__file__).resolve().parents[1] / "harnessbridge"
    if Path(harnessbridge.__file__).resolve().parent == checkout_package:
        pytest.skip("built-wheel version parity is checked by the install matrix")

    try:
        generated = importlib.import_module("harnessbridge._version")
    except ModuleNotFoundError as exc:
        if exc.name == "harnessbridge._version":
            return
        raise

    assert generated.__version__ == harnessbridge.__version__


def test_source_checkout_without_generated_version_uses_unknown_fallback() -> None:
    checkout_root = Path(__file__).resolve().parents[1]
    code = """
import sys
from importlib.metadata import PackageNotFoundError

sys.modules['harnessbridge._version'] = None
from harnessbridge import versioning

def missing_distribution(_name):
    raise PackageNotFoundError('harnessbridge')

versioning.pkg_version = missing_distribution
assert versioning.SOURCE_VERSION == '0.0.0+unknown'
assert versioning.get_version() == '0.0.0+unknown'
"""
    subprocess.run([sys.executable, "-c", code], cwd=checkout_root, check=True)


def test_installed_metadata_is_authoritative() -> None:
    try:
        installed_version = importlib.metadata.version("harnessbridge")
    except importlib.metadata.PackageNotFoundError:
        pytest.skip("distribution metadata is unavailable in this source checkout")

    assert harnessbridge.__version__ == installed_version


def test_runtime_version_is_pep440_valid() -> None:
    assert str(Version(harnessbridge.__version__)) == harnessbridge.__version__


def test_generated_version_is_pep440_valid_when_present() -> None:
    try:
        generated = importlib.import_module("harnessbridge._version")
    except ModuleNotFoundError as exc:
        if exc.name == "harnessbridge._version":
            return
        raise

    assert str(Version(generated.__version__)) == generated.__version__
