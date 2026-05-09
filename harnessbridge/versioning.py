from __future__ import annotations

from importlib import import_module
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as pkg_version


def get_version() -> str:
    try:
        module = import_module("harnessbridge._version")
    except ImportError:
        pass
    else:
        version = getattr(module, "version", None)
        if isinstance(version, str) and version:
            return version

    try:
        return pkg_version("harnessbridge")
    except PackageNotFoundError:
        return "0+unknown"
