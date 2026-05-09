"""Compatibility facade for CLI entrypoints.

Ownership lives in :mod:`harnessbridge.runtime._internal_cli_root`.
"""

# ruff: noqa: F401,F403
from harnessbridge.runtime._internal_cli_root import *
from harnessbridge.runtime._internal_cli_root import cli_main

if __name__ == "__main__":
    cli_main()
