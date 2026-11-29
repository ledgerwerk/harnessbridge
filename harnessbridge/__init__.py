from __future__ import annotations

from harnessbridge.benchmark import BenchmarkMatrix, Scenario, SetupProfile
from harnessbridge.client import HarnessClient, NativeLaunchRequest
from harnessbridge.errors import (
    HarnessError,
    HarnessNotInstalledError,
    InvalidPromptError,
    LaunchError,
    UnsupportedCapabilityError,
    UnsupportedHarnessError,
)
from harnessbridge.events import OrchestrationCategory, OrchestrationEvent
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
from harnessbridge.requests import (
    AccessPolicy,
    CapturePolicy,
    ExtensionPolicy,
    HarnessRunSpec,
    OrchestratorContext,
    RunRequest,
    SessionPolicy,
    ToolPolicy,
    runtime_kwargs_from_spec,
)
from harnessbridge.runtime.contracts import (
    build_preview,
    prepare_run,
    run_once,
    run_stream,
)
from harnessbridge.runtime.runner import Runner
from harnessbridge.utils import result_from_dict
from harnessbridge.validation_api import (
    SpecValidationResult,
    ValidationIssue,
    validate_spec,
)
from harnessbridge.versioning import get_version
from harnessbridge.windows import CodingWindow, WindowResult

__version__ = get_version()

__all__ = [  # noqa: RUF022
    "__version__",
    "BenchmarkMatrix",
    "AccessPolicy",
    "CapturePolicy",
    "CodingWindow",
    "ExtensionPolicy",
    "HarnessCapabilities",
    "HarnessRunSpec",
    "OrchestrationCategory",
    "OrchestrationEvent",
    "OrchestratorContext",
    "CaptureStrategy",
    "HarnessClient",
    "NativeLaunchRequest",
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
    "ToolPolicy",
    "UnsupportedCapabilityError",
    "UnsupportedHarnessError",
    "WindowResult",
    "build_preview",
    "prepare_run",
    "result_from_dict",
    "runtime_kwargs_from_spec",
    "run_once",
    "run_stream",
    "validate_spec",
    "ValidationIssue",
    "SpecValidationResult",
]
