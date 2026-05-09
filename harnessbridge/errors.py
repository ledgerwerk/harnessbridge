class HarnessError(Exception):
    """Base error type for harnessbridge runtime and CLI failures."""


class LaunchError(HarnessError):
    """Raised when harnessbridge cannot prepare or launch a run."""


class InvalidPromptError(LaunchError):
    """Raised when a prompt payload is invalid."""


class HarnessNotInstalledError(LaunchError):
    """Raised when a requested harness executable is unavailable."""


class UnsupportedHarnessError(LaunchError):
    """Raised when a harness does not support a requested agent mode."""


class UnsupportedCapabilityError(LaunchError):
    """Raised when a harness lacks a requested runtime capability."""
