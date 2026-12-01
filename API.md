# harnessbridge API Contract

Status: **proposed stable runtime API contract for harnessbridge 0.x**
Contract version: **1**
Audience: downstream Python packages, benchmark harnesses, CI automation, and coding agents that need to run one prompt through an installed coding harness.

`harnessbridge` is a typed one-shot execution bridge for coding-harness CLIs. It resolves configuration, constructs provider commands, launches child processes, supervises timeouts and termination, captures stdout/stderr/events/usage where available, and returns normalized Python result objects.

It is not a project/task/loop/workspace orchestration framework. Downstream systems should own task IDs, retries, persistence, benchmark matrices, prompt libraries, and result analysis.

Out of scope: task decomposition, multi-agent scheduling, project workspaces, git worktree lifecycle, merge queues, PR automation, long-lived orchestration state, and audit or lineage systems beyond per-run result metadata. These belong in downstream orchestrators. `harnessbridge` guarantees the lower-level runtime contract: command resolution, process supervision, stream capture, event normalization where supported, previews/dry-runs, and typed result serialization.

## 1. Public Import Surface

Downstream packages should import stable runtime objects from the top-level package:

```python
from harnessbridge import (
    AssistantFrame,
    BenchmarkMatrix,
    CapturePolicy,
    CaptureStrategy,
    CodingWindow,
    CompletionMode,
    ExtensionPolicy,
    HarnessCapabilities,
    HarnessClient,
    HarnessError,
    HarnessRunSpec,
    HarnessbridgeSessionRef,
    HarnessNotInstalledError,
    InvalidPromptError,
    LaunchError,
    PreviewResult,
    RunEvent,
    RunRequest,
    RunResult,
    RunStatus,
    RunStreamItem,
    Runner,
    Scenario,
    SessionCleanup,
    SessionMode,
    SessionPolicy,
    SetupProfile,
    StructuredOutputMode,
    ToolPolicy,
    TokenCost,
    TokenUsage,
    UnsupportedCapabilityError,
    UnsupportedHarnessError,
    WindowResult,
    build_preview,
    prepare_run,
    result_from_dict,
    runtime_kwargs_from_spec,
    run_once,
    run_stream,
)
```

`__version__` is also exported.

Stable top-level symbols:

| Symbol                       | Kind             | Purpose                                                                               |
| ---------------------------- | ---------------- | ------------------------------------------------------------------------------------- |
| `HarnessClient`              | dataclass facade | Primary programmatic entry point for one harness with reusable defaults.              |
| `Runner`                     | dataclass facade | Reusable default configuration wrapper around direct runtime functions.               |
| `run_once`                   | function         | Execute one prompt and return a `RunResult`.                                          |
| `run_stream`                 | function         | Execute one prompt and yield `RunStreamItem` objects, ending with a `result` item.    |
| `prepare_run`                | function         | Resolve config, prompt transformations, command, and environment without launching.   |
| `build_preview`              | function         | Return a serializable `PreviewResult` for dry-run/audit/benchmark planning.           |
| `result_from_dict`           | function         | Rehydrate a `RunResult` from `RunResult.to_dict()` or JSON payloads.                  |
| `runtime_kwargs_from_spec`   | function         | Map `HarnessRunSpec` into runtime kwargs for `run_once`/`run_stream`/`build_preview`. |
| `HarnessRunSpec`             | dataclass        | Stable orchestration-facing runtime spec.                                             |
| `RunRequest`                 | dataclass        | Optional request object accepted by `HarnessClient.run`, `stream`, and `preview`.     |
| `RunResult`                  | dataclass        | Normalized execution result object.                                                   |
| `RunStatus`                  | enum             | Terminal status values.                                                               |
| `RunStreamItem`              | dataclass        | Stream item emitted by `run_stream`.                                                  |
| `RunEvent`                   | dataclass        | Captured normalized runtime event wrapper.                                            |
| `PreviewResult`              | dataclass        | Dry-run/preview object.                                                               |
| `HarnessCapabilities`        | dataclass        | Harness capability metadata.                                                          |
| `TokenUsage`                 | dataclass        | Best-effort token accounting.                                                         |
| `TokenCost`                  | dataclass        | Best-effort token cost accounting.                                                    |
| `AssistantFrame`             | dataclass        | Captured assistant text frame.                                                        |
| `SessionCleanup`             | dataclass        | Session cleanup outcome details.                                                      |
| `HarnessbridgeSessionRef`    | dataclass        | Harnessbridge-owned session ledger reference.                                         |
| `CapturePolicy`              | literal alias    | Request capture policy values: `standard`, `minimal`, `off`.                          |
| `ToolPolicy`                 | dataclass        | Provider-aware tool policy (`enabled`, `allow`, `deny`).                              |
| `ExtensionPolicy`            | dataclass        | Provider-aware extension policy (`enabled`).                                          |
| `CaptureStrategy`            | literal alias    | Runtime capture strategy values: `full`, `tail`, `off`.                               |
| `CompletionMode`             | literal alias    | Completion mode values.                                                               |
| `SessionMode`                | literal alias    | Session ownership values: `harnessbridge`, `native`.                                  |
| `SessionPolicy`              | literal alias    | Request session policy values: `auto`, `keep`, `discard`.                             |
| `StructuredOutputMode`       | literal alias    | Structured output mode values.                                                        |
| `HarnessError`               | exception        | Base public error type.                                                               |
| `LaunchError`                | exception        | Launch/preparation failure type.                                                      |
| `InvalidPromptError`         | exception        | Invalid prompt payload error.                                                         |
| `HarnessNotInstalledError`   | exception        | Missing harness executable error.                                                     |
| `UnsupportedHarnessError`    | exception        | Unsupported harness error.                                                            |
| `UnsupportedCapabilityError` | exception        | Unsupported capability error.                                                         |
| `BenchmarkMatrix`            | dataclass        | Lightweight benchmark matrix runner.                                                  |
| `Scenario`                   | dataclass        | Benchmark scenario descriptor.                                                        |
| `SetupProfile`               | dataclass        | Benchmark setup descriptor.                                                           |
| `CodingWindow`               | context helper   | Bounded repeated-run helper.                                                          |
| `WindowResult`               | dataclass        | Result summary for a `CodingWindow`.                                                  |
| `AccessPolicy`               | dataclass        | Generic sandbox, approval, network, path, and URL policy attached to a run spec.      |
| `OrchestrationCategory`      | literal alias    | Provider-neutral event categories emitted from stream items.                          |
| `OrchestrationEvent`         | dataclass        | Provider-neutral representation of stream output for UIs and orchestrators.           |
| `OrchestratorContext`        | dataclass        | Caller metadata, default title, and stable session context helper.                    |
| `NativeLaunchRequest`        | dataclass        | Messages, metadata, extra args, and terminal options for native interactive runs.     |
| `validate_spec`              | function         | Validate a run specification and attempt a non-launching preview.                     |
| `ValidationIssue`            | dataclass        | One warning or error produced while validating a run specification.                   |
| `SpecValidationResult`       | dataclass        | Validation outcome, issues, and optional preview.                                     |

## 2. Runtime Contract Module

`harnessbridge.runtime.contracts` is a stable secondary import surface for runtime-adjacent integrations:

```python
from harnessbridge.runtime.contracts import (
    AssistantFrame,
    CaptureStrategy,
    SlashPromptInvocation,
    CompletionMode,
    HarnessCapabilities,
    LiveRenderOptions,
    PreparedRun,
    PreviewResult,
    RunEvent,
    RunResult,
    RunStatus,
    RunStreamItem,
    RuntimeEventPayload,
    SessionCleanup,
    SessionMode,
    StructuredOutputMode,
    TokenUsage,
    build_live_renderer,
    build_preview,
    prepare_run,
    run_once,
    run_stream,
)
```

Normal application code should prefer top-level imports.

First-party extension imports have a separate, bounded `0.1.x` contract. See `docs/extending/adapters.rst` for the supported module list. Modules not on that list are not covered by the extension compatibility promise.

The following are not stable import contracts:

- `harnessbridge.runtime._internal_*`
- `harnessbridge.cli.*`
- `harnessbridge.adapters.*` except `harnessbridge.adapters` and `harnessbridge.adapters.base` as listed in the extension contract
- `harnessbridge.config.*` except modules listed in the extension contract
- `harnessbridge.rendering.*` except modules listed in the extension contract and documented CLI output behavior
- provider implementation internals (use the installed extension and its `provider_options` contract)
- provider session/event implementation modules

Compatibility facades such as `harnessbridge.runner`, `harnessbridge.supervisor`, `harnessbridge.runtime.supervisor`, and `harnessbridge.runtime.cli` may remain import-compatible, but downstream code should prefer the public surfaces above.

## 3. Execution API

### HarnessClient

Use `HarnessClient` for ordinary programmatic use. It binds one harness and common defaults, then exposes `run`, `stream`, `preview`, and `sessions`.

```python
from harnessbridge import HarnessClient, RunStatus

client = HarnessClient(
    harness="pi",
    cwd="/path/to/repo",
    model="openai/gpt-5.1",
    session_mode="harnessbridge",
    timeout=600,
)

result = client.run(
    "Run pytest. If one test fails, fix only the first failure.",
    disable_extensions=True,
    collect_events=True,
    provider_options={
        "provider": "openai",
        "thinking": "high",
        "tools": ("shell",),
    },
)

if result.status is RunStatus.SUCCEEDED:
    print(result.best_text)
else:
    print(result.summary_line)
    print(result.best_text)
```

Stable constructor fields:

| Field              | Type                     | Meaning                                                         |
| ------------------ | ------------------------ | --------------------------------------------------------------- |
| `harness`          | `str`                    | Required harness name: `pi`, `codex`, `copilot`, or `opencode`. |
| `cwd`              | `str \| Path \| None`    | Execution working directory default.                            |
| `session_mode`     | `SessionMode`            | Default session ownership. Defaults to `harnessbridge`.         |
| `env`              | `dict[str, str] \| None` | Runtime environment overrides.                                  |
| `config`           | `Any`                    | Reserved for future higher-level config object support.         |
| `model`            | `str \| None`            | Default model identifier.                                       |
| `variant`          | `str \| None`            | Default variant/thinking preset.                                |
| `agent_name`       | `str \| None`            | Default agent/profile name where supported.                     |
| `timeout`          | `float \| None`          | Default timeout in seconds.                                     |
| `thread_file`      | `str \| None`            | Default harnessbridge-managed Markdown thread file.             |
| `thread_max_chars` | `int \| None`            | Default maximum thread characters to inject into a run.         |

Stable additive spec helpers:

- `HarnessClient.from_spec(spec)` builds a client from `HarnessRunSpec`.
- `HarnessClient.run_spec(spec, prompt)` runs a one-shot prompt through `from_spec`.
- `HarnessClient.stream_spec(spec, prompt)` streams one run through `from_spec`.
- `HarnessClient.preview_spec(spec, prompt)` previews one run through `from_spec`.

### RunRequest

`RunRequest` is a lightweight request object for `HarnessClient` only.

| Field             | Type                                    | Meaning                                                                                                                        |
| ----------------- | --------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| `prompt`          | `str`                                   | Prompt text.                                                                                                                   |
| `timeout`         | `float \| timedelta \| None`            | Per-request timeout. `timedelta` is converted to seconds.                                                                      |
| `session`         | `str \| None`                           | Reserved. Passing it currently raises `LaunchError`.                                                                           |
| `session_policy`  | `Literal["auto", "keep", "discard"]`    | Maps to default, native, or harnessbridge session mode.                                                                        |
| `capture`         | `Literal["standard", "minimal", "off"]` | Maps to default, `capture_strategy="tail"`, or `capture_strategy="off"`.                                                       |
| `title`           | `str \| None`                           | Session/title hint.                                                                                                            |
| `workspace_roots` | `tuple[Path, ...]`                      | Sets both read and write roots when provided.                                                                                  |
| `metadata`        | `dict[str, object]`                     | Caller-owned metadata propagated to `RunResult.metadata` and harnessbridge session-ledger rows when ledger writing is enabled. |

Pass provider-native resume selectors through `provider_options` to `HarnessClient.run` or `Runner`. The available keys are defined and validated by the installed provider extension. Do not rely on `RunRequest.session`.

### HarnessRunSpec

`HarnessRunSpec` is the stable orchestration-facing request shape for downstream systems that already separate participant/runtime configuration from prompt text.

Stable fields:

| Field              | Type                      | Meaning                                                     |
| ------------------ | ------------------------- | ----------------------------------------------------------- |
| `harness`          | `str`                     | Target harness.                                             |
| `profile`          | `str \| None`             | Generic profile selector.                                   |
| `provider_profile` | `str \| None`             | Provider-specific profile selector override.                |
| `model`            | `str \| None`             | Model identifier.                                           |
| `provider`         | `str \| None`             | Provider selector where supported.                          |
| `thinking`         | `str \| None`             | Provider thinking/effort selector where supported.          |
| `variant`          | `str \| None`             | Generic variant/effort selector.                            |
| `agent_name`       | `str \| None`             | Agent/profile name where supported.                         |
| `allow_tools`      | `bool \| None`            | Generic tool enable/disable signal.                         |
| `allow_extensions` | `bool \| None`            | Generic extension/plugin enable/disable signal.             |
| `tool_policy`      | `ToolPolicy \| None`      | Provider-aware tool policy (`enabled`, `allow`, `deny`).    |
| `extension_policy` | `ExtensionPolicy \| None` | Provider-aware extension policy (`enabled`).                |
| `cwd`              | `str \| Path \| None`     | Execution working directory.                                |
| `timeout`          | `float \| None`           | Timeout in seconds.                                         |
| `session_mode`     | `str \| None`             | Session ownership mode.                                     |
| `title`            | `str \| None`             | Session title hint.                                         |
| `metadata`         | `dict[str, object]`       | Caller-owned metadata propagated to result/ledger metadata. |
| `provider_options` | `dict[str, Any]`          | Provider-specific escape hatch for additive options.        |

Use `HarnessClient.from_spec(spec)` or `runtime_kwargs_from_spec(spec)` to map this generic shape to runtime kwargs.

`RunRequest.metadata` and `HarnessRunSpec.metadata` are caller-owned JSON-like metadata. Harnessbridge does not interpret these keys. Harnessbridge copies them into `RunResult.metadata` and session-ledger rows when session-ledger writing is enabled. Values should be JSON-serializable primitives, arrays, and objects.

Merge behavior:

- Spec metadata only: copied as-is.
- Request metadata only: copied as-is.
- Both present: merged with request metadata taking precedence on key conflicts.

Downstream orchestrators should namespace custom keys or use stable keys such as `orchestrator`, `room_id`, `workflow`, `participant_id`, `turn_index`, `turn_title`, and `run_dir`. Harnessbridge does not mutate caller metadata.

### run_once

`run_once(...) -> RunResult` executes one prompt directly.

Stable keyword groups:

| Group                      | Keywords                                                                                                                                                                                   |
| -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Harness selection/config   | `harness`, `model`, `agent_name`, `variant`, `session_mode`, `disable_extensions`, `config_file`, `title`                                                                                  |
| Workspace/environment      | `cwd`, `read_roots`, `write_roots`, `env`                                                                                                                                                  |
| Execution control          | `timeout`, `done_file`, `prompt_template_file`, `thread_file`, `thread_max_chars`, `poll_interval_seconds`, `terminate_grace_seconds`, `kill_grace_seconds`, `thread_join_timeout_seconds` |
| Capture/events/usage       | `capture_output`, `capture_strategy`, `max_stdout_bytes`, `max_stderr_bytes`, `max_combined_output_bytes`, `collect_events`                                                                |
| Transcripts                | `stdout_transcript_path`, `stderr_transcript_path`, `event_transcript_path`                                                                                                                |
| Live/callback mode         | `live_output`, `on_stdout_line`, `on_stderr_line`, `on_event`                                                                                                                              |
| Provider extension options | `provider_options` (keys are validated and consumed by the selected extension)                                                                                                             |

Behavior contract:

- Empty or whitespace-only prompts are invalid.
- `run_once()` represents preparation/launch failures as a `RunResult` with `status == RunStatus.LAUNCH_ERROR`.
- `prepare_run()` and `build_preview()` raise `LaunchError` subclasses directly for preparation failures.
- Missing harness executables are launch failures.
- Unsupported harness/provider options fail through the public `HarnessError` hierarchy or as `RunStatus.LAUNCH_ERROR` results.
- `RunResult.ok` is `True` only for `RunStatus.SUCCEEDED`.
- `RunResult.raise_for_status()` returns the same result on success and raises `HarnessError` on failure.
- Structured-capable built-in harnesses use structured transport automatically, and usage metadata is parsed best-effort from structured output when available.
- `live_output=True` may force structured output on capable harnesses.
- `disable_extensions=True` maps to provider-specific extension/plugin controls where supported. It is intentionally a no-op for providers without such a switch.
- `thread_file` is harnessbridge-managed Markdown prompt context. It is separate from provider-native session options passed through `provider_options` and interpreted by the selected extension.

### run_stream

`run_stream(...) -> Iterator[RunStreamItem]` emits progress, events, and a final result.

Stable `RunStreamItem.kind` values:

- `stdout`
- `stderr`
- `event`
- `state`
- `result`

A normal stream ends with exactly one `result` item unless the caller closes the iterator early or the process is externally interrupted.

For `kind == "event"` items, `RunStreamItem.normalized_event` provides a normalized event view (`name`, `severity`, `display_text`, raw payload, timestamp/source) suitable for downstream live summaries.

### prepare_run

`prepare_run(...) -> PreparedRun` resolves a run without launching a harness.

Stable `PreparedRun` fields:

| Field                                                                                      | Purpose                                                                                                   |
| ------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------- |
| `runtime_config`                                                                           | Resolved runtime config object. Treat as inspectable, not as a serialization contract.                    |
| `harness_extensions`                                                                       | Resolved provider extension config.                                                                       |
| `harness`                                                                                  | Adapter object selected for the run. Do not persist or import adapter internals.                          |
| `run_cwd`                                                                                  | Resolved execution cwd.                                                                                   |
| `resolved_done_file`                                                                       | Resolved done-file path.                                                                                  |
| `resolved_prompt_template_file`                                                            | Resolved prompt template path.                                                                            |
| `final_prompt`                                                                             | Final prompt sent to the harness after template, slash-command expansion, and done-file suffix injection. |
| `session_title`                                                                            | Resolved provider session title, when supported.                                                          |
| `structured_output`                                                                        | Whether structured output is enabled for the run.                                                         |
| `final_message_path`                                                                       | Temporary final-message capture path, when supported.                                                     |
| `command`, `command_display`                                                               | Exact child argv and shell-display string.                                                                |
| `resolved_config_files`, `resolved_primary_config_root`, `resolved_value_sources`          | Config provenance.                                                                                        |
| `synthesized_harness_env`, `synthesized_provider_env`                                      | Provider-generated environment overlay, without inherited process env.                                    |
| `prompt_after_template`, `prompt_after_slash_prompt_expansion`, `slash_prompt_invocations` | Prompt transformation details.                                                                            |
| `resolved_read_roots`, `resolved_write_roots`                                              | Workspace root resolution.                                                                                |

### build_preview

`build_preview(...) -> PreviewResult` is the preferred dry-run API for audits, command inspection, prompt hashing, and benchmark planning.

`PreviewResult.prompt_tokens_estimated` is coarse and dependency-free. Use it only as an estimate when the harness does not return real token usage.

### Runner

`Runner` keeps reusable defaults and exposes `run`, `stream`, `prepare`, and `preview`. It supports the same runtime keyword groups as `run_once`, except callback functions are passed as per-call overrides rather than constructor defaults.

## 4. Result Contract

Stable literal values:

| Alias                  | Values                                              |
| ---------------------- | --------------------------------------------------- |
| `CapturePolicy`        | `standard`, `minimal`, `off`                        |
| `CaptureStrategy`      | `full`, `tail`, `off`                               |
| `CompletionMode`       | `process_exit`, `terminal_event`, `hybrid`          |
| `SessionMode`          | `harnessbridge`, `native`                           |
| `SessionPolicy`        | `auto`, `keep`, `discard`                           |
| `StructuredOutputMode` | `none`, `json-lines`, `json-object`, `event-stream` |

Stable `RunStatus` values:

| Value          | Meaning                                            |
| -------------- | -------------------------------------------------- |
| `succeeded`    | Harness completed successfully.                    |
| `failed`       | Harness reported failure or exited unsuccessfully. |
| `timed_out`    | Runtime timeout was reached.                       |
| `interrupted`  | Runtime was interrupted.                           |
| `terminated`   | Runtime deliberately terminated the process.       |
| `launch_error` | Runtime could not prepare or launch the harness.   |

### RunResult

`RunResult` is the normalized output contract. Treat `result.to_dict()` as the primary storage payload.

Stable fields:

| Field                                                                       | Type                                        | Notes                                                           |
| --------------------------------------------------------------------------- | ------------------------------------------- | --------------------------------------------------------------- |
| `harness`                                                                   | `str`                                       | Resolved harness name.                                          |
| `status`                                                                    | `RunStatus`                                 | Terminal status.                                                |
| `prompt`                                                                    | `str`                                       | Final prompt sent to the harness.                               |
| `cwd`                                                                       | `str \| None`                               | Resolved execution directory.                                   |
| `command`                                                                   | `list[str]`                                 | Exact command argv used to launch the harness.                  |
| `returncode`                                                                | `int \| None`                               | Process return code when available.                             |
| `pid`                                                                       | `int \| None`                               | Child process id when available.                                |
| `started_at`, `finished_at`                                                 | `datetime`                                  | UTC timestamps serialized as ISO strings.                       |
| `duration_seconds`                                                          | `float`                                     | Wall-clock runtime duration.                                    |
| `completion_method`                                                         | `str \| None`                               | How harnessbridge considered the run complete.                  |
| `stdout`, `stderr`                                                          | `str \| None`                               | Captured output according to capture policy.                    |
| `done_file`                                                                 | `str \| None`                               | Resolved done-file path when used.                              |
| `final_message`                                                             | `str \| None`                               | Best final-message file output, when supported.                 |
| `session_id`, `session_title`                                               | `str \| None`                               | Harness session identity when detected.                         |
| `session_cleanup`                                                           | `SessionCleanup \| None`                    | Cleanup details for harnessbridge-owned native session cleanup. |
| `provider_metadata`                                                         | `dict[str, object] \| None`                 | Provider/harness metadata.                                      |
| `metadata`                                                                  | `dict[str, object] \| None`                 | Caller metadata copied from `RunRequest`/`HarnessRunSpec`.      |
| `terminal_event`                                                            | `RuntimeEventPayload \| None`               | Terminal structured event.                                      |
| `assistant_frames`                                                          | `list[AssistantFrame] \| None`              | Captured assistant text frames.                                 |
| `usage`                                                                     | `TokenUsage \| None`                        | Actual token usage when emitted and recognized.                 |
| `usage_raw`                                                                 | `dict[str, object] \| None`                 | Provider-native raw usage payload, when available.              |
| `usage_source`                                                              | `str \| None`                               | Event/source that provided usage.                               |
| `events`                                                                    | `list[RunEvent] \| None`                    | Captured structured events when `collect_events=True`.          |
| `event_count`                                                               | `int \| None`                               | Count of captured structured events.                            |
| `stdout_bytes`, `stderr_bytes`                                              | `int \| None`                               | Byte counts.                                                    |
| `runtime_warnings`                                                          | `list[str] \| None`                         | Non-fatal runtime warnings.                                     |
| `stdout_truncated`, `stderr_truncated`                                      | `bool`                                      | Capture truncation flags.                                       |
| `capture_strategy`                                                          | `CaptureStrategy \| None`                   | Effective capture strategy.                                     |
| `structured_output`                                                         | `bool`                                      | Whether structured output was requested/enabled.                |
| `resolved_model`                                                            | `str \| None`                               | Effective model.                                                |
| `resolved_agent_name`                                                       | `str \| None`                               | Effective agent name.                                           |
| `resolved_variant`                                                          | `str \| None`                               | Effective variant/thinking mode.                                |
| `resolved_session_mode`                                                     | `SessionMode \| None`                       | Effective session lifecycle mode.                               |
| `resolved_prompt_template_file`                                             | `str \| None`                               | Effective prompt template file.                                 |
| `resolved_config_files`                                                     | `list[str] \| None`                         | Config files that contributed to the run.                       |
| `resolved_primary_config_root`                                              | `str \| None`                               | Primary config root.                                            |
| `resolved_value_sources`                                                    | `dict[str, dict[str, str \| None]] \| None` | Source provenance for resolved settings.                        |
| `prompt_hash`                                                               | `str \| None`                               | SHA-256 hash of final prompt.                                   |
| `prompt_preview`                                                            | `str \| None`                               | Short prompt preview.                                           |
| `output_preview`                                                            | `str \| None`                               | Short output preview.                                           |
| `prompt_after_template`                                                     | `str \| None`                               | Prompt after template application.                              |
| `prompt_after_slash_prompt_expansion`                                       | `str \| None`                               | Prompt after slash-command expansion.                           |
| `slash_prompt_invocations`                                                  | `tuple[SlashPromptInvocation, ...]`         | Expanded slash-command invocations.                             |
| `command_display`                                                           | `str \| None`                               | Shell-display command string.                                   |
| `env_keys_applied`                                                          | `list[str] \| None`                         | Environment variable names applied, not values.                 |
| `final_message_path_used`                                                   | `bool`                                      | Whether final-message file capture was active.                  |
| `stdout_transcript_path`, `stderr_transcript_path`, `event_transcript_path` | `str \| None`                               | Transcript paths.                                               |
| `read_roots`, `write_roots`                                                 | `list[str] \| None`                         | Resolved workspace roots.                                       |
| `harnessbridge_session`                                                     | `HarnessbridgeSessionRef \| None`           | Harnessbridge-owned session ledger run reference, when enabled. |

Stable convenience properties and methods:

| Member                                         | Contract                                                 |
| ---------------------------------------------- | -------------------------------------------------------- |
| `result.ok`                                    | `True` iff `result.status == RunStatus.SUCCEEDED`.       |
| `result.best_text`                             | Best human-readable output.                              |
| `result.summary_line`                          | Compact human status line. Do not parse for automation.  |
| `result.normalized_terminal_event`             | Normalized terminal event wrapper.                       |
| `result.normalized_events`                     | List of normalized captured events.                      |
| `result.to_dict()`                             | JSON-serializable payload.                               |
| `result.to_json(indent=None, sort_keys=False)` | JSON string produced from `to_dict()`.                   |
| `result.raise_for_status()`                    | Return self on success, raise `HarnessError` on failure. |

### TokenUsage

`RunResult.usage is None` means no reliable usage was observed. A present `TokenUsage` object may still contain `None` for individual fields. Unknown values must remain `None`, not `0`.

Stable fields: `input_tokens`, `output_tokens`, `reasoning_tokens`, `cache_read_tokens`, `cache_write_tokens`, `total_tokens`, and `cost`.

`TokenUsage.to_prompt_completion_dict()` is the compatibility bridge for downstream systems that store prompt/completion token names. It preserves unknown prompt/completion values through `prompt_tokens_reported` and `completion_tokens_reported`.

### PreviewResult

`PreviewResult` is the dry-run contract for inspecting a run before launch.

Key fields:

| Field                                                                                      | Purpose                                                                   |
| ------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------- |
| `harness_name`                                                                             | Resolved harness.                                                         |
| `resolved_model`, `resolved_agent_name`, `resolved_variant`, `resolved_session_mode`       | Effective runtime identity.                                               |
| `run_cwd`                                                                                  | Resolved execution directory.                                             |
| `resolved_done_file`, `resolved_prompt_template_file`                                      | Resolved file inputs.                                                     |
| `session_title`                                                                            | Resolved session title.                                                   |
| `structured_output`                                                                        | Whether structured output would be enabled.                               |
| `final_message_path`                                                                       | Final-message file path, if used.                                         |
| `command`, `command_display`                                                               | Command argv and shell-display string.                                    |
| `discovered_config_files`, `primary_config_root`, `value_sources`                          | Config provenance.                                                        |
| `harness_config_env`, `provider_env`, `env_keys_applied`                                   | Environment provenance without exposing inherited environment by default. |
| `provider_settings`, `provider_metadata`                                                   | Provider-specific metadata/settings.                                      |
| `harness_capabilities`                                                                     | Supported runtime features.                                               |
| `original_prompt`, `final_prompt`                                                          | Prompt before and after runtime transformations.                          |
| `prompt_hash`, `prompt_preview`                                                            | Prompt identity and short display.                                        |
| `original_chars`, `final_chars`                                                            | Prompt length metrics.                                                    |
| `templated`, `done_file_suffix_injected`                                                   | Prompt transformation flags.                                              |
| `prompt_tokens_estimated`                                                                  | Coarse offline estimate.                                                  |
| `prompt_after_template`, `prompt_after_slash_prompt_expansion`, `slash_prompt_invocations` | Intermediate prompt forms.                                                |
| `read_roots`, `write_roots`                                                                | Workspace root resolution.                                                |

`PreviewResult.to_dict()` and `PreviewResult.to_json()` are stable serialization helpers.

### Events and Assistant Frames

`RunEvent` fields are `timestamp`, `source`, `raw_line`, and `event`.

`RuntimeEventPayload` is a best-effort `TypedDict` with optional keys such as `type`, `event`, `hookEventName`, `message`, `error`, `content`, `delta`, `output`, `text`, `command`, and `cmd`. Downstream packages must tolerate extra keys.

`AssistantFrame` fields are `source_event_type`, `text`, `is_partial`, `is_final`, and optional `timestamp`.

### SessionCleanup

Stable fields are `requested`, `mode`, `performed`, `deleted`, and `warning`.

### HarnessCapabilities

Stable fields:

| Field                         | Meaning                                                 |
| ----------------------------- | ------------------------------------------------------- |
| `supports_native_completion`  | Harness can complete a one-shot prompt natively.        |
| `supports_structured_output`  | Harness can emit parseable structured output.           |
| `default_structured_output`   | Runtime should enable structured output by default.     |
| `supports_final_message_file` | Harness can write a final-message file.                 |
| `completion_mode`             | `CompletionMode` value.                                 |
| `supports_usage`              | Harness can provide token usage.                        |
| `supports_live_events`        | Harness can provide live event updates.                 |
| `supports_sessions`           | Harness supports session identity or session lifecycle. |
| `structured_output_mode`      | `StructuredOutputMode` value.                           |

Current built-in capability summary:

| Harness    | Structured output | Default structured output | Final-message file | Usage       | Sessions | Structured mode |
| ---------- | ----------------- | ------------------------- | ------------------ | ----------- | -------- | --------------- |
| `codex`    | yes               | yes                       | yes                | best-effort | no       | `json-lines`    |
| `copilot`  | yes               | yes                       | no                 | best-effort | yes      | `json-lines`    |
| `opencode` | yes               | yes                       | no                 | best-effort | yes      | `json-lines`    |
| `pi`       | yes               | yes                       | no                 | yes         | yes      | `event-stream`  |

## 5. JSON and JSONL Contract

`RunResult.to_dict()` is the canonical Python serialization method. CLI JSON result output and result artifact files expose compatible keys.

Rules for downstream packages:

- Store `status` as the enum value string, for example `succeeded`.
- Treat missing optional keys and `None` values as allowed.
- Do not parse human output to recover status, token counts, or event data.
- Preserve unknown token counts as `None`.
- Use `result_from_dict(payload)` for rehydration.

`run_stream()` emits `RunStreamItem` objects. JSONL adapters should serialize each item with `timestamp`, `kind`, `text`, `raw_line`, `event`, `state`, and `result` (as `item.result.to_dict()` when present).

## 6. Session API

Session operations are exposed through `client.sessions`, not provider internals.

Stable `SessionInfo` shape returned by session managers:

| Field        | Type          | Meaning                                     |
| ------------ | ------------- | ------------------------------------------- |
| `session_id` | `str`         | Provider session id.                        |
| `title`      | `str`         | Provider/harness session title.             |
| `harness`    | `str`         | Harness name.                               |
| `path`       | `str \| None` | Provider session path when known.           |
| `created`    | `int \| None` | Provider creation timestamp when known.     |
| `updated`    | `int \| None` | Provider modification timestamp when known. |

Stable `SessionManager` methods:

| Method                        | Contract                                                                                                     |
| ----------------------------- | ------------------------------------------------------------------------------------------------------------ |
| `list_sessions()`             | Return provider sessions for OpenCode/Copilot; raise `UnsupportedCapabilityError` for unsupported harnesses. |
| `get(session_id)`             | Return matching session or raise `LaunchError`.                                                              |
| `delete(session_id)`          | Delete provider session when supported; raise public errors on failure.                                      |
| `clear_harnessbridge_owned()` | Currently returns an empty list unless future harnessbridge-owned cleanup APIs are added.                    |
| `create(title=None)`          | Currently raises `UnsupportedCapabilityError`; runs create sessions.                                         |

Provider notes:

- Pi supports native-session selection at run time through extension-defined `provider_options`; it does not currently expose generic list/delete through `SessionManager`.
- OpenCode supports list/delete and harnessbridge-owned cleanup by session id/title prefix.
- Copilot supports list/delete through its state directory and sidecar metadata.
- Codex currently has no generic session listing/deletion surface.

## 7. Benchmark and Window Helpers

`BenchmarkMatrix` is a lightweight helper, not a full benchmark framework.

Stable helper dataclasses:

| Type              | Stable fields                                                       |
| ----------------- | ------------------------------------------------------------------- |
| `Scenario`        | `id`, `prompt`, `cwd`, `expected_checks`, `metadata`                |
| `SetupProfile`    | `id`, `env`, `disable_extensions`, `clean_session`, `isolated_home` |
| `BenchmarkMatrix` | `scenarios`, `harnesses`, `setups`                                  |
| `WindowResult`    | `runs`, `duration_seconds`, `timed_out`                             |

Use actual or fixture `RunResult` payloads for benchmark measurements. Unknown usage must remain `None`, not `0`.

Recommended benchmark rules:

- Keep failed and timed-out runs in the dataset.
- Use `collect_events=True` and `live_output=True` when measuring event-rich providers.
- Usage metadata is parsed best-effort from structured output; unknown usage remains `None`, not `0`.
- Prefer `session_mode="harnessbridge"` for reproducible one-shot benchmarks unless measuring native session reuse.
- Use `capture_strategy="tail"` for large matrices unless full transcripts are required.

`CodingWindow` supports bounded repeated runs with a shared client. Stable `WindowResult` fields are `runs`, `duration_seconds`, and `timed_out`.

## 8. CLI Contract for Automation

Python packages should prefer the Python API. Shell-based integrations should use provider-specific commands and machine-readable output modes.

Stable provider run commands:

```bash
hbridge pi run "Run tests"
hbridge codex run "Run tests"
hbridge copilot run "Run tests"
hbridge opencode run "Run tests"
```

`hbridge run` has been removed. Do not reintroduce it or document it for automation.

Common automation patterns:

```bash
# Structured one-shot result
hbridge pi run --output json --collect-events "Run tests"

# Streaming JSONL feed
hbridge pi run --output jsonl --collect-events "Run tests and report progress"

# Markdown report to stdout
hbridge codex run --output markdown "Generate a concise migration checklist"

# Clean assistant output only
hbridge codex run --output final-message "Generate a concise migration checklist"

# Exact provider command/env without launching
hbridge pi run --dry-run --output json --provider openai --thinking high "Fix tests"

# Continue one-shot work with a Markdown thread
hbridge pi run --thread .hbridge/threads/fix-tests.md "Inspect the failing tests"
hbridge pi run --thread .hbridge/threads/fix-tests.md "Now patch the smallest issue"
```

Stable output modes: `human`, `json`, `jsonl`, `markdown`, `raw`, `final-message`, `shell-command`, and `quiet`.

Dry-run output can include resolved environment values and provider settings. Redact secrets before sharing logs.

Thread files can contain prompts, model outputs, command summaries, and other
repository-sensitive details. Do not commit them unless they are intentionally
shareable.

## 9. Compatibility Rules

Backward-compatible minor changes may add optional keyword arguments, optional dataclass fields, provider metadata, human/markdown rendering improvements, token usage extraction improvements that preserve unknown values as `None`, or new supported harnesses.

Breaking changes require a contract update:

- Remove or rename a stable top-level export.
- Remove or rename a stable result/request/capability field.
- Change `RunStatus` string values.
- Change `RunStreamItem.kind` string values.
- Change literal alias values.
- Change `result.to_dict()` in a way that prevents `result_from_dict()` from reading older payloads.
- Make top-level `import harnessbridge` import CLI/workflow/project modules as side effects.
- Reintroduce ambiguous root `hbridge run` as the preferred execution path.
- Move orchestration concepts such as task ledgers, project loops, retries, persistence, analysis, or workspace lifecycle into the runtime API.

## 10. Recommended Downstream Patterns

Use top-level imports:

```python
from harnessbridge import HarnessClient, RunResult, RunStatus
```

Avoid implementation imports:

```python
from harnessbridge.runtime._internal_supervisor import run_once
# Provider implementation APIs belong to their extension package.
```

Store structured payloads:

```python
payload = result.to_dict()
restored = result_from_dict(payload)
```

Preserve unknown token values:

```python
total = result.usage.total_tokens if result.usage else None
```

Use preview/dry-run for audits:

```python
preview = client.preview("Run tests", disable_extensions=True)
print(preview.command_display)
```

## 11. Minimal API Smoke Test

Downstream packages can add this test to detect incompatible upgrades:

```python
from harnessbridge import (
    HarnessClient,
    Runner,
    RunResult,
    RunStatus,
    build_preview,
    result_from_dict,
    run_once,
    run_stream,
)


def test_harnessbridge_public_runtime_api_imports():
    assert callable(run_once)
    assert callable(run_stream)
    assert callable(build_preview)
    assert callable(result_from_dict)
    assert HarnessClient is not None
    assert Runner is not None
    assert RunResult is not None
    assert RunStatus.SUCCEEDED.value == "succeeded"
```

## 12. Required Verification

A coding agent changing runtime API code should run the narrowest relevant tests first:

```bash
pytest tests/test_runtime_api_surface.py
pytest tests/test_models.py
pytest tests/test_supervisor.py
pytest tests/test_cli.py
```

For provider-specific changes, run the owning extension's tests from that repository:

```bash
(cd ../harnessbridge-pi && pytest)
(cd ../harnessbridge-codex && pytest)
(cd ../harnessbridge-copilot && pytest)
(cd ../harnessbridge-opencode && pytest)
(cd ../harnessbridge-custom && pytest)
```

For broad API or release work, run:

```bash
pytest
ruff check --config=.ruff.toml .
mypy harnessbridge
```
