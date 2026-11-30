from __future__ import annotations

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as pkg_version

try:
    from harnessbridge._version import __version__ as SOURCE_VERSION
except ModuleNotFoundError as exc:
    if exc.name != "harnessbridge._version":
        raise
    SOURCE_VERSION = "0.0.0+unknown"


def get_version() -> str:
    try:
        return pkg_version("harnessbridge")
    except PackageNotFoundError:
        return SOURCE_VERSION
