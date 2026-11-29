from __future__ import annotations

import importlib
import sys
from functools import lru_cache

EXPECTED_RUNTIME_EXPORTS = [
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

EXPECTED_RUNTIME_CONTRACT_EXPORTS = [
    "AssistantFrame",
    "CaptureStrategy",
    "SlashPromptInvocation",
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

EXPECTED_RUNTIME_EXPORT_MODULES = {
    "BenchmarkMatrix": "harnessbridge.benchmark",
    "AccessPolicy": "harnessbridge.requests",
    "CapturePolicy": "harnessbridge.requests",
    "CodingWindow": "harnessbridge.windows",
    "ExtensionPolicy": "harnessbridge.requests",
    "HarnessCapabilities": "harnessbridge.models",
    "HarnessRunSpec": "harnessbridge.requests",
    "OrchestrationCategory": "harnessbridge.events",
    "OrchestrationEvent": "harnessbridge.events",
    "OrchestratorContext": "harnessbridge.requests",
    "CaptureStrategy": "harnessbridge.models",
    "HarnessClient": "harnessbridge.client",
    "NativeLaunchRequest": "harnessbridge.client",
    "HarnessbridgeSessionRef": "harnessbridge.models",
    "HarnessError": "harnessbridge.errors",
    "HarnessNotInstalledError": "harnessbridge.errors",
    "InvalidPromptError": "harnessbridge.errors",
    "AssistantFrame": "harnessbridge.models",
    "CompletionMode": "harnessbridge.models",
    "LaunchError": "harnessbridge.errors",
    "PreviewResult": "harnessbridge.models",
    "RunEvent": "harnessbridge.models",
    "RunRequest": "harnessbridge.requests",
    "RunResult": "harnessbridge.models",
    "RunStatus": "harnessbridge.models",
    "RunStreamItem": "harnessbridge.models",
    "Runner": "harnessbridge.runtime.runner",
    "Scenario": "harnessbridge.benchmark",
    "SessionCleanup": "harnessbridge.models",
    "SessionMode": "harnessbridge.models",
    "SessionPolicy": "harnessbridge.requests",
    "SetupProfile": "harnessbridge.benchmark",
    "StructuredOutputMode": "harnessbridge.models",
    "TokenCost": "harnessbridge.models",
    "TokenUsage": "harnessbridge.models",
    "ToolPolicy": "harnessbridge.requests",
    "UnsupportedCapabilityError": "harnessbridge.errors",
    "UnsupportedHarnessError": "harnessbridge.errors",
    "WindowResult": "harnessbridge.windows",
    "build_preview": "harnessbridge.runtime.contracts",
    "prepare_run": "harnessbridge.runtime.contracts",
    "result_from_dict": "harnessbridge.utils",
    "runtime_kwargs_from_spec": "harnessbridge.requests",
    "run_once": "harnessbridge.runtime.contracts",
    "run_stream": "harnessbridge.runtime.contracts",
    "validate_spec": "harnessbridge.validation_api",
    "ValidationIssue": "harnessbridge.validation_api",
    "SpecValidationResult": "harnessbridge.validation_api",
}

EXPECTED_RUNTIME_CONTRACT_EXPORT_MODULES = {
    "AssistantFrame": "harnessbridge.models",
    "CaptureStrategy": "harnessbridge.models",
    "SlashPromptInvocation": "harnessbridge.slash_prompts",
    "CompletionMode": "harnessbridge.models",
    "HarnessbridgeSessionRef": "harnessbridge.models",
    "HarnessCapabilities": "harnessbridge.models",
    "LiveRenderOptions": "harnessbridge.runtime.live",
    "PreparedRun": "harnessbridge.runtime.runner",
    "PreviewResult": "harnessbridge.models",
    "RunEvent": "harnessbridge.models",
    "RunResult": "harnessbridge.models",
    "RunStatus": "harnessbridge.models",
    "RunStreamItem": "harnessbridge.models",
    "RuntimeEventPayload": "harnessbridge.models",
    "SessionCleanup": "harnessbridge.models",
    "SessionMode": "harnessbridge.models",
    "StructuredOutputMode": "harnessbridge.models",
    "TokenCost": "harnessbridge.models",
    "TokenUsage": "harnessbridge.models",
    "build_live_renderer": "harnessbridge.runtime.live",
    "build_preview": "harnessbridge.runtime.runner",
    "prepare_run": "harnessbridge.runtime.runner",
    "run_once": "harnessbridge.runtime.runner",
    "run_stream": "harnessbridge.runtime.runner",
}


@lru_cache(maxsize=1)
def _fresh_runtime_surface() -> dict[str, object]:
    saved_modules = {
        name: module
        for name, module in sys.modules.items()
        if name == "harnessbridge" or name.startswith("harnessbridge.")
    }
    for name in saved_modules:
        sys.modules.pop(name, None)

    try:
        importlib.invalidate_caches()
        harnessbridge = importlib.import_module("harnessbridge")
        owners = {
            "harnessbridge.errors": importlib.import_module("harnessbridge.errors"),
            "harnessbridge.events": importlib.import_module("harnessbridge.events"),
            "harnessbridge.slash_prompts": importlib.import_module(
                "harnessbridge.slash_prompts"
            ),
            "harnessbridge.models": importlib.import_module("harnessbridge.models"),
            "harnessbridge.requests": importlib.import_module("harnessbridge.requests"),
            "harnessbridge.runtime.contracts": importlib.import_module(
                "harnessbridge.runtime.contracts"
            ),
            "harnessbridge.runtime._internal_supervisor": importlib.import_module(
                "harnessbridge.runtime._internal_supervisor"
            ),
            "harnessbridge.runtime.runner": importlib.import_module(
                "harnessbridge.runtime.runner"
            ),
            "harnessbridge.utils": importlib.import_module("harnessbridge.utils"),
            "harnessbridge.client": importlib.import_module("harnessbridge.client"),
            "harnessbridge.validation_api": importlib.import_module(
                "harnessbridge.validation_api"
            ),
            "harnessbridge.benchmark": importlib.import_module(
                "harnessbridge.benchmark"
            ),
            "harnessbridge.windows": importlib.import_module("harnessbridge.windows"),
        }
        return {
            "all": harnessbridge.__all__,
            "export_modules": {
                name: next(
                    (
                        module_name
                        for module_name, module in owners.items()
                        if getattr(module, name, None) is getattr(harnessbridge, name)
                    ),
                    None,
                )
                for name in harnessbridge.__all__
                if name != "__version__"
            },
            "blocked_modules": sorted(
                name
                for name in sys.modules
                if name
                in {
                    "harnessbridge.workspace_services",
                    "harnessbridge.cli.cli_workspace",
                    "harnessbridge.loop_services",
                    "harnessbridge.ingest_runner",
                    "harnessbridge.ingest_materialize",
                }
                or name.startswith(("harnessbridge.cli.main", "harnessbridge.loops"))
            ),
        }
    finally:
        for name in list(sys.modules):
            if name == "harnessbridge" or name.startswith("harnessbridge."):
                sys.modules.pop(name, None)
        sys.modules.update(saved_modules)


@lru_cache(maxsize=1)
def _fresh_runtime_contract_surface() -> dict[str, object]:
    saved_modules = {
        name: module
        for name, module in sys.modules.items()
        if name == "harnessbridge" or name.startswith("harnessbridge.")
    }
    for name in saved_modules:
        sys.modules.pop(name, None)

    try:
        importlib.invalidate_caches()
        contracts = importlib.import_module("harnessbridge.runtime.contracts")
        owners = {
            "harnessbridge.slash_prompts": importlib.import_module(
                "harnessbridge.slash_prompts"
            ),
            "harnessbridge.models": importlib.import_module("harnessbridge.models"),
            "harnessbridge.runtime.runner": importlib.import_module(
                "harnessbridge.runtime.runner"
            ),
            "harnessbridge.runtime._internal_supervisor": importlib.import_module(
                "harnessbridge.runtime._internal_supervisor"
            ),
            "harnessbridge.runtime.live": importlib.import_module(
                "harnessbridge.runtime.live"
            ),
        }
        return {
            "all": contracts.__all__,
            "export_modules": {
                name: next(
                    (
                        module_name
                        for module_name, module in owners.items()
                        if getattr(module, name, None) is getattr(contracts, name)
                    ),
                    None,
                )
                for name in contracts.__all__
            },
        }
    finally:
        for name in list(sys.modules):
            if name == "harnessbridge" or name.startswith("harnessbridge."):
                sys.modules.pop(name, None)
        sys.modules.update(saved_modules)


def test_top_level_package_exports_runtime_contract() -> None:
    assert _fresh_runtime_surface()["all"] == EXPECTED_RUNTIME_EXPORTS


def test_top_level_runtime_exports_resolve_from_runtime_modules() -> None:
    assert _fresh_runtime_surface()["export_modules"] == EXPECTED_RUNTIME_EXPORT_MODULES


def test_importing_harnessbridge_does_not_pull_cli_or_workflow_modules() -> None:
    assert _fresh_runtime_surface()["blocked_modules"] == []


def test_runtime_contract_module_exports_narrow_runtime_surface() -> None:
    assert _fresh_runtime_contract_surface()["all"] == EXPECTED_RUNTIME_CONTRACT_EXPORTS


def test_runtime_contract_module_exports_resolve_from_runtime_owners() -> None:
    assert _fresh_runtime_contract_surface()["export_modules"] == (
        EXPECTED_RUNTIME_CONTRACT_EXPORT_MODULES
    )


def test_public_errors_are_importable_from_top_level_package() -> None:
    harnessbridge = importlib.import_module("harnessbridge")
    errors = importlib.import_module("harnessbridge.errors")

    assert harnessbridge.HarnessError is errors.HarnessError
    assert harnessbridge.LaunchError is errors.LaunchError
    assert harnessbridge.InvalidPromptError is errors.InvalidPromptError
    assert harnessbridge.HarnessNotInstalledError is errors.HarnessNotInstalledError
    assert harnessbridge.UnsupportedHarnessError is errors.UnsupportedHarnessError
    assert harnessbridge.UnsupportedCapabilityError is errors.UnsupportedCapabilityError


def test_recommended_downstream_import_block_is_valid() -> None:
    namespace: dict[str, object] = {}
    exec(  # noqa: S102
        (
            "from harnessbridge import (\n"
            "    HarnessClient,\n"
            "    Runner,\n"
            "    RunRequest,\n"
            "    RunResult,\n"
            "    PreviewResult,\n"
            "    RunStreamItem,\n"
            "    RunStatus,\n"
            "    RunEvent,\n"
            "    TokenUsage,\n"
            "    AssistantFrame,\n"
            "    SessionCleanup,\n"
            "    HarnessCapabilities,\n"
            "    CapturePolicy,\n"
            "    CaptureStrategy,\n"
            "    CompletionMode,\n"
            "    SessionMode,\n"
            "    SessionPolicy,\n"
            "    StructuredOutputMode,\n"
            "    HarnessError,\n"
            "    LaunchError,\n"
            "    InvalidPromptError,\n"
            "    HarnessNotInstalledError,\n"
            "    UnsupportedHarnessError,\n"
            "    UnsupportedCapabilityError,\n"
            "    run_once,\n"
            "    run_stream,\n"
            "    build_preview,\n"
            "    prepare_run,\n"
            "    result_from_dict,\n"
            ")\n"
        ),
        {},
        namespace,
    )
    assert "HarnessClient" in namespace
    assert "UnsupportedCapabilityError" in namespace


def test_run_status_values_are_stable() -> None:
    harnessbridge = importlib.import_module("harnessbridge")

    assert [status.value for status in harnessbridge.RunStatus] == [
        "succeeded",
        "failed",
        "timed_out",
        "interrupted",
        "terminated",
        "launch_error",
    ]


def test_run_stream_item_kind_contract_is_stable() -> None:
    models = importlib.import_module("harnessbridge.models")
    timestamp = importlib.import_module("datetime").datetime(2026, 4, 28)

    items = [
        models.RunStreamItem(timestamp=timestamp, kind="stdout", text="out"),
        models.RunStreamItem(timestamp=timestamp, kind="stderr", text="err"),
        models.RunStreamItem(timestamp=timestamp, kind="event", event={"type": "tick"}),
        models.RunStreamItem(timestamp=timestamp, kind="state", state="running"),
        models.RunStreamItem(timestamp=timestamp, kind="result", result=None),
    ]

    assert [item.kind for item in items] == [
        "stdout",
        "stderr",
        "event",
        "state",
        "result",
    ]


def test_compat_facades_reexport_without_module_aliasing() -> None:
    runner_facade = importlib.import_module("harnessbridge.runner")
    runner_owner = importlib.import_module("harnessbridge.runtime.runner")
    assert runner_facade is not runner_owner
    assert runner_facade.Runner is runner_owner.Runner
    assert runner_facade.run_once is runner_owner.run_once

    supervisor_facade = importlib.import_module("harnessbridge.supervisor")
    supervisor_owner = importlib.import_module(
        "harnessbridge.runtime._internal_supervisor"
    )
    assert supervisor_facade is not supervisor_owner
    assert supervisor_facade.prepare_run is supervisor_owner.prepare_run

    runtime_cli_facade = importlib.import_module("harnessbridge.runtime.cli")
    runtime_cli_owner = importlib.import_module("harnessbridge.runtime._internal_cli")
    assert runtime_cli_facade is not runtime_cli_owner
    assert runtime_cli_facade.run_once is runtime_cli_owner.run_once

    runtime_supervisor_facade = importlib.import_module(
        "harnessbridge.runtime.supervisor"
    )
    assert runtime_supervisor_facade is not supervisor_owner
    assert runtime_supervisor_facade.run_once is supervisor_owner.run_once


def test_core_runtime_apis_use_generic_provider_options() -> None:
    from inspect import signature

    from harnessbridge.config.resolver import resolve_runtime_context
    from harnessbridge.runtime._internal_supervisor import (
        build_preview,
        prepare_run,
        run_once,
        run_stream,
    )
    from harnessbridge.runtime.native_launch import prepare_native_interactive_command
    from harnessbridge.runtime.runner import Runner

    legacy_names = {
        "codex_sandbox",
        "codex_profile",
        "opencode_auto_title",
        "pi_provider",
        "copilot_permission_preset",
    }
    callables = (
        resolve_runtime_context,
        prepare_native_interactive_command,
        build_preview,
        prepare_run,
        run_once,
        run_stream,
    )
    for callable_ in callables:
        parameters = signature(callable_).parameters
        assert "provider_options" in parameters
        assert legacy_names.isdisjoint(parameters)

    assert "provider_options" in signature(Runner).parameters
