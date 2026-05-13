"""Stable runtime-facing contracts."""

from harnessbridge.commands import CommandInvocation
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
    RuntimeEventPayload,
    SessionCleanup,
    SessionMode,
    StructuredOutputMode,
    TokenCost,
    TokenUsage,
)
from harnessbridge.runtime.live import LiveRenderOptions, build_live_renderer
from harnessbridge.runtime.runner import (
    PreparedRun,
    build_preview,
    prepare_run,
    run_once,
    run_stream,
)

__all__ = [
    "AssistantFrame",
    "CaptureStrategy",
    "CommandInvocation",
    "CompletionMode",
    "HarnessbridgeSessionRef",
    "HarnessCapabilities",
    "LiveRenderOptions",
    "PreparedRun",
    "PreviewResult",
    "RunEvent",
    "RunResult",
    "RunStatus",
    "RunStreamItem",
    "RuntimeEventPayload",
    "SessionCleanup",
    "SessionMode",
    "StructuredOutputMode",
    "TokenCost",
    "TokenUsage",
    "build_live_renderer",
    "build_preview",
    "prepare_run",
    "run_once",
    "run_stream",
]
