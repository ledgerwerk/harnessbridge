from __future__ import annotations

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as pkg_version

from harnessbridge._release_version import __version__ as SOURCE_VERSION


def get_version() -> str:
    try:
        return pkg_version("harnessbridge")
    except PackageNotFoundError:
        return SOURCE_VERSION
