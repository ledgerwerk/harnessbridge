"""Compatibility facade for runtime CLI command helpers.

Terminal-facing commands live in the harnessbridge-cli distribution.
"""

from harnessbridge.runtime._internal_cli import run_once

__all__ = ["run_once"]
