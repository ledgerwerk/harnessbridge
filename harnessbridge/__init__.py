from __future__ import annotations

from harnessbridge.benchmark import BenchmarkMatrix, Scenario, SetupProfile
from harnessbridge.client import HarnessClient
from harnessbridge.errors import (
    HarnessError,
    HarnessNotInstalledError,
    InvalidPromptError,
    LaunchError,
    UnsupportedCapabilityError,
    UnsupportedHarnessError,
)
from harnessbridge.models import (
    AssistantFrame,
    CaptureStrategy,
    CompletionMode,
    HarnessbridgeSessionRef,
    HarnessCapabilities,
    PreviewResult,
    RunEvent,
    RunResult,
    RunStatus,
    RunStreamItem,
    SessionCleanup,
    SessionMode,
    StructuredOutputMode,
    TokenCost,
    TokenUsage,
)
from harnessbridge.requests import CapturePolicy, RunRequest, SessionPolicy
from harnessbridge.runtime.contracts import (
    build_preview,
    prepare_run,
    run_once,
    run_stream,
)
from harnessbridge.runtime.runner import Runner
from harnessbridge.utils import result_from_dict
from harnessbridge.versioning import get_version
from harnessbridge.windows import CodingWindow, WindowResult

__version__ = get_version()

__all__ = [
    "__version__",
    "BenchmarkMatrix",
    "CapturePolicy",
    "CodingWindow",
    "HarnessCapabilities",
    "CaptureStrategy",
    "HarnessClient",
    "HarnessbridgeSessionRef",
    "HarnessError",
    "HarnessNotInstalledError",
    "InvalidPromptError",
    "AssistantFrame",
    "CompletionMode",
    "LaunchError",
    "PreviewResult",
    "RunEvent",
    "RunRequest",
    "RunResult",
    "RunStatus",
    "RunStreamItem",
    "Runner",
    "Scenario",
    "SessionCleanup",
    "SessionMode",
    "SessionPolicy",
    "SetupProfile",
    "StructuredOutputMode",
    "TokenCost",
    "TokenUsage",
    "UnsupportedCapabilityError",
    "UnsupportedHarnessError",
    "WindowResult",
    "build_preview",
    "prepare_run",
    "result_from_dict",
    "run_once",
    "run_stream",
]
