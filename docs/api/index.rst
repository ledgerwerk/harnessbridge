Public API reference
====================

This page classifies every non-version name exported by ``harnessbridge``.
``__version__`` is generated from package metadata and is intentionally omitted.
The ``API.md`` file contains the corresponding machine-checked contract and
additional behavioral detail.

.. list-table:: Stable top-level core exports
   :header-rows: 1
   :widths: 24 22 54

   * - Symbol
     - Classification
     - Purpose
   * - ``BenchmarkMatrix``
     - Orchestration helper
     - Runs scenario, harness, and setup combinations and collects normalized results.
   * - ``AccessPolicy``
     - Runtime policy
     - Expresses generic sandbox, approval, network, path, and URL constraints.
   * - ``CapturePolicy``
     - Request policy
     - Selects the high-level output capture policy for a request.
   * - ``CodingWindow``
     - Orchestration helper
     - Bounds a sequence of runs by duration and records its summary.
   * - ``ExtensionPolicy``
     - Runtime policy
     - Controls whether the selected provider's extensions are enabled.
   * - ``HarnessCapabilities``
     - Result metadata
     - Describes the selected harness's declared runtime capabilities.
   * - ``HarnessRunSpec``
     - Runtime request
     - Carries stable harness and execution settings into runtime entry points.
   * - ``OrchestrationCategory``
     - Event contract
     - Literal category values for provider-neutral orchestration events.
   * - ``OrchestrationEvent``
     - Event contract
     - Represents stream output in a provider-neutral typed shape.
   * - ``OrchestratorContext``
     - Metadata helper
     - Derives caller metadata and default title/session context for a run.
   * - ``CaptureStrategy``
     - Runtime result
     - Literal values describing how captured output is retained.
   * - ``HarnessClient``
     - Runtime facade
     - Primary object-oriented interface for running, streaming, previewing, and sessions.
   * - ``NativeLaunchRequest``
     - Native launch request
     - Supplies messages, title, metadata, arguments, and terminal options for an interactive launch.
   * - ``HarnessbridgeSessionRef``
     - Session reference
     - Identifies a harnessbridge-owned session record and its index.
   * - ``HarnessError``
     - Exception
     - Base exception for public runtime failures.
   * - ``HarnessNotInstalledError``
     - Exception
     - Reports a required harness executable that is not installed or available.
   * - ``InvalidPromptError``
     - Exception
     - Reports an invalid or empty prompt payload.
   * - ``LaunchError``
     - Exception
     - Reports a run preparation or launch failure.
   * - ``AssistantFrame``
     - Result model
     - Represents normalized assistant text extracted from structured output.
   * - ``CompletionMode``
     - Runtime capability
     - Literal completion-detection modes supported by a harness.
   * - ``PreviewResult``
     - Result model
     - Describes a prepared run without starting a child process.
   * - ``RunEvent``
     - Result model
     - Stores one captured runtime event with timestamp and source.
   * - ``RunRequest``
     - Runtime request
     - Provides the optional typed prompt/request form accepted by client methods.
   * - ``RunResult``
     - Result model
     - Normalized outcome and metadata for one supervised run.
   * - ``RunStatus``
     - Result model
     - Literal terminal states for a normalized run.
   * - ``RunStreamItem``
     - Stream model
     - Represents stdout, stderr, event, state, or final-result stream output.
   * - ``Runner``
     - Runtime facade
     - Reusable wrapper around one harness and the direct runtime functions.
   * - ``Scenario``
     - Orchestration model
     - Defines one prompt and working directory for a benchmark matrix.
   * - ``SessionCleanup``
     - Result model
     - Reports whether requested session cleanup was performed and its outcome.
   * - ``SessionMode``
     - Runtime policy
     - Literal values selecting harnessbridge-owned or native session behavior.
   * - ``SessionPolicy``
     - Request policy
     - Selects whether a request keeps or discards its session.
   * - ``SetupProfile``
     - Orchestration model
     - Defines shared settings applied to benchmark matrix runs.
   * - ``StructuredOutputMode``
     - Runtime capability
     - Literal structured-output protocols declared by a harness.
   * - ``TokenCost``
     - Result model
     - Represents best-effort token cost components.
   * - ``TokenUsage``
     - Result model
     - Represents best-effort token usage reported by a harness.
   * - ``ToolPolicy``
     - Runtime policy
     - Expresses common enabled, allow, and deny tool preferences.
   * - ``UnsupportedCapabilityError``
     - Exception
     - Reports a requested feature that a harness does not support.
   * - ``UnsupportedHarnessError``
     - Exception
     - Reports an unsupported harness name.
   * - ``WindowResult``
     - Orchestration result
     - Summarizes the runs and duration recorded by a coding window.
   * - ``build_preview``
     - Runtime function
     - Resolves a preview result without launching the harness.
   * - ``prepare_run``
     - Runtime function
     - Resolves a prepared command and runtime context without launching.
   * - ``result_from_dict``
     - Serialization function
     - Reconstructs a ``RunResult`` from its serialized dictionary form.
   * - ``runtime_kwargs_from_spec``
     - Runtime function
     - Maps a ``HarnessRunSpec`` into arguments for runtime entry points.
   * - ``run_once``
     - Runtime function
     - Executes one prompt and returns a normalized ``RunResult``.
   * - ``run_stream``
     - Runtime function
     - Streams output items and finishes with a normalized result.
   * - ``validate_spec``
     - Validation function
     - Checks a run specification and attempts a non-launching preview.
   * - ``ValidationIssue``
     - Validation model
     - Describes one warning or error produced while checking a run specification.
   * - ``SpecValidationResult``
     - Validation model
     - Collects validation issues and an optional prepared preview.

Detailed reference pages cover the runtime facade, runner, functions, models,
requests, and errors: :doc:`client`, :doc:`runner`, :doc:`functions`,
:doc:`models`, :doc:`requests`, and :doc:`errors`.
