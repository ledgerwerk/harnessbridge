# harnessbridgeer is not None
    assert RunResult is not None
    assert RunStatus.SUCCEEDED.value == "succeeded"
```

For benchmark packages, assert token usage through an actual or fixture `RunResult` payload rather than importing non-top-level implementation types. Unknown usage must remain `None`, not `0`. API Contract      | Requested harness and/or `result.harness`.                   |
| `model`                                | Requested model and/or `result.resolved_model`.              |
| `variant`                              | Requested variant and/or `result.resolved_variant`.          |
| `session_mode`                         | Requested session mode and/or `result.resolved_session_mode`. |
| `status`                               | `result.status.value`.                                       |
| `ok`                                   | `result.ok`.                                                 |
| `duration_seconds`                     | `result.duration_seconds`.                                   |
| `prompt_hash`                          | `preview.prompt_hash` or `result.prompt_hash`.               |
| `prompt_chars`                         | `preview.final_chars`.                                       |
| `prompt_tokens_estimated`              | `preview.prompt_tokens_estimated`.                           |
| `input_tokens`                         | `result.usage.input_tokens`, preserving `None`.              |
| `output_tokens`                        | `result.usage.output_tokens`, preserving `None`.             |
| `cache_read_tokens`                    | `result.usage.cache_read_tokens`, preserving `None`.         |
| `cache_write_tokens`                   | `result.usage.cache_write_tokens`, preserving `None`.        |
| `total_tokens`                         | `result.usage.total_tokens`, preserving `None`.              |
| `usage_source`                         | `result.usage_source`.                                       |
| `event_count`                          | `result.event_count`.                                        |
| `stdout_truncated`, `stderr_truncated` | Capture quality flags.                                       |
| `best_text`                            | `result.best_text`, optionally truncated by the benchmark package. |
| `result`                               | Full `result.to_dict()` payload for audit/replay.            |

Benchmark rules:

- Keep failed and timed-out runs in the dataset.
- Use `collect_events=True` and `live_output=True` when measuring event-rich providers.
- Use `collect_usage=True` only where the harness supports usage. Currently that means Pi.
- Prefer `session_mode="transient"` for reproducible one-shot benchmarks unless the benchmark explicitly measures session reuse.
- For Pi, `pi_no_session=True` can be used when the benchmark must avoid Pi-layer session reuse.
- Use `capture_strategy="tail"` for large matrices unless full transcripts are required.

### `CodingWindow`

`CodingWindow` supports bounded repeated runs with a shared client.

```python
from datetime import timedelta
from harnessbridge import CodingWindow, HarnessClient

client = HarnessClient(harness="opencode", cwd=".", session_mode="persistent")

with CodingWindow(client, duration=timedelta(minutes=20), title="api-polish") as window:
    window.run("Fix the first failing test.")
    window.run("Update docs for the changed behavior.")

summary = window.result
print(summary.duration_seconds, summary.timed_out)
```

Stable `WindowResult` fields are `runs`, `duration_seconds`, and `timed_out`.

---

## 7. CLI contract for automation

Python packages should prefer the Python API. Shell-based integrations should use provider-specific commands and machine-readable output modes.

Stable provider run commands:

```bash
hbridge pi run "Run tests"
hbridge codex run "Run tests"
hbridge copilot run "Run tests"
hbridge opencode run "Run tests"
```

`hbridge run` has been removed. Do not reintroduce it and do not document it for automation.

Common automation patterns:

```bash
# Structured one-shot result
hbridge pi run --output json --collect-events --collect-usage "Run tests"

# Streaming JSONL feed
hbridge pi run --output jsonl --collect-events "Run tests and report progress"

# Markdown report to stdout
hbridge codex run --output markdown "Generate a concise migration checklist"

# Clean assistant output only
hbridge codex run --output final-message "Generate a concise migration checklist"

# Exact provider command/env without launching
hbridge pi run --dry-run --output json --provider openai --thinking high "Fix tests"
```

Stable output modes:

| Mode            | Purpose                                                      |
| --------------- | ------------------------------------------------------------ |
| `human`         | Default human-readable result.                               |
| `jsemantics
- session lifecycle semantics exposed through `session_mode`, `session_cleanup`, or `client.sessions`

### Backward-compatible changes

These are allowed in a minor release:

- Add optional keyword arguments to `run_once`, `run_stream`, `prepare_run`, `build_preview`, `HarnessClient` methods, or `Runner`.
- Add optional fields to `RunResult`, `PreviewResult`, `HarnessCapabilities`, or provider metadata payloads.
- Add new harness-specific metadata under `provider_metadata` or `provider_settings`.
- Improve human output, rich output, and markdown rendering.
- Improve token usage extraction as long as unknown values remain `None`.
- Add new supported harnesses without changing existing harness semantics.

### Breaking changes

These require a major-version contract change:

- Remove or rename a stable top-level export.
- Remove or rename a stable `RunResult`, `PreviewResult`, `RunEvent`, `RunStreamItem`, `TokenUsage`, `RunRequest`, or `HarnessCapabilities` field.
- Change `RunStatus` string values.
- Change `RunStreamItem.kind` string values.
- Change literal alias values.
- Change `result.to_dict()` in a way that prevents `result_from_dict()` from reading older payloads.
- Make top-level `import harnessbridge` import CLI/workflow/project modules as side effects.
- Reintroduce ambiguous root `hbridge run` as the preferred execution path.
- Move orchestration concepts such as task ledgers, project loops, retries, persistence, analysis, or workspace lifecycle into the runtime API.

### Required verification

A coding agent changing runtime API code should run the narrowest relevant tests first:

```bash
pytest tests/test_runtime_api_surface.py
pytest tests/test_models.py
pytest tests/test_supervisor.py
pytest tests/test_pi_events.py
pytest tests/test_cli.py
```

For provider-specific changes, also run the focused provider tests:

```bash
pytest tests/test_pi_harness.py tests/test_pi_events.py
pytest tests/test_codex_harness.py
pytest tests/test_copilot_harness.py tests/test_copilot_live.py tests/test_copilot_sessions.py
pytest tests/test_opencode_harness.py tests/test_opencode_live.py
```

For broad API or release work, run:

```bash
pytest
ruff check --config=.ruff.toml .
mypy harnessbridge
```

---

## 11. Recommended downstream usage patterns

### Use top-level imports

Good:

```python
from harnessbridge import HarnessClient, RunResult, RunStatus
```

Avoid:

```python
from harnessbridge.runtime._internal_supervisor import run_once
from harnessbridge.adapters.pi import PiHarness
```

### Store structured payloads

Good:

```python
payload = result.to_dict()
restored = result_from_dict(payload)
```

Avoid parsing:

```python
# Do not parse this for automation.
line = result.summary_line
```

### Preserve unknown token values

Good:

```python
total = result.usage.total_tokens if result.usage else None
```

Avoid:

```python
# Unknown usage is not zero usage.
total = 0 if result.usage is None else result.usage.total_tokens
```

### Use preview/dry-run for audits

Good:

```python
preview = client.preview("Run tests", disable_extensions=True)
print(preview.command_display)
```

For shell automation:

```bash
hbridge pi run --dry-run --output json --provider openai "Run tests"
```

Do not launch a real provider command to inspect command construction.

### Keep orchestration outside harnessbridge

Packages such as task engines, CI integrations, benchmark runners, release bots, and coding agents should own:

- task IDs
- retry policy
- persistence
- benchmark matrices
- prompt libraries
- project/workspace lifecycle
- result analysis

They should call harnessbridge only to preview or execute one prompt through one harness.

---

## 12. Minimal stable API smoke tests

Downstream packages can add this test to detect incompatible harnessbridge upgrades:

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
    assert Runn

Status: **proposed stable runtime API contract for harnessbridge 0.x**  
Contract version: **1**  
Audience: downstream Python packages, benchmark harnesses, task/orchestration tools, CI automation, and coding agents that need to run one prompt through an installed coding harness.

`harnessbridge` is the one-shot execution bridge for coding-harness CLIs. It resolves configuration, constructs the provider command, launches the child process, captures stdout/stderr/events/usage where available, supervises timeouts and termination, and returns typed Python results. It should not become a project/task/loop/workspace orchestration framework.

The public API is centered on:

- `HarnessClient` for normal application use.
- `Runner` for reusable default runtime options.
- `run_once`, `run_stream`, `prepare_run`, and `build_preview` for direct one-shot execution and dry-run planning.
- `RunResult`, `PreviewResult`, and related dataclasses for stable structured results.

This document defines the contract coding agents should preserve while stabilizing harnessbridge for release. Additive optional fields and keyword-only arguments are acceptable in minor releases. Removing stable exports, changing enum/literal string values, changing stream item kind strings, or breaking `result_from_dict()` compatibility requires a contract update.

---

## 1. Contract scope

### Stable top-level import surface

Downstream packages should import from the top-level package:

```python
from harnessbridge import (
    BenchmarkMatrix,
    CapturePolicy,
    CaptureStrategy,
    CodingWindow,
    CompletionMode,
    HarnessCapabilities,
    HarnessClient,
    HarnessError,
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
    TokenUsage,
    UnsupportedCapabilityError,
    UnsupportedHarnessError,
    WindowResult,
    build_preview,
    prepare_run,
    result_from_dict,
    run_once,
    run_stream,
)
```

The following names are stable and must remain importable from `harnessbridge`:

| Symbol                       |             Kind | Purpose                                                      |
| ---------------------------- | ---------------: | ------------------------------------------------------------ |
| `HarnessClient`              | dataclass facade | Primary programmatic entry point for one harness with reusable defaults. |
| `Runner`                     | dataclass facade | Reusable default configuration wrapper around the direct runtime functions. |
| `run_once`                   |         function | Execute one prompt and return a `RunResult`.                 |
| `run_stream`                 |         function | Execute one prompt and yield `RunStreamItem` objects, ending with a `result` item. |
| `prepare_run`                |         function | Resolve config, prompt transformations, command, and environment without launching. |
| `build_preview`              |         function | Return a serializable `PreviewResult` for dry-run/audit/benchmark planning. |
| `result_from_dict`           |         function | Rehydrate a `RunResult` from `RunResult.to_dict()` / JSON payloads. |
| `RunRequest`                 |        dataclass | Optional request object accepted by `HarnessClient.run/stream/preview`. |
| `RunResult`                  |        dataclass | Stable execution result object.                              |
| `RunStatus`                  |             enum | Stable terminal status values.                               |
| `RunStreamItem`              |        dataclass | Stream item emitted by `run_stream`.                         |
| `RunEvent`                   |        dataclass | Captured normalized runtime event wrapper.                   |
| `PreviewResult`              |        dataclass | Stable dry-run/preview object.                               |
| `HarnessCapabilities`        |        dataclass | Harness capability metadata.                                 |
| `TokenUsage`                 |        dataclass | Best-effort token accounting.                                |
| `AssistantFrame`             |        dataclass | Captured assistant text frame.                               |
| `SessionCleanup`             |        dataclass | Session cleanup outcome details.                             |
| `CapturePolicy`              |    literal alias | Request capture policy values: `"standard"`, `"minimal"`, `"off"`. |
| `CaptureStrategy`            |    literal alias | Runtime capture strategy values: `"full"`, `"tail"`, `"off"`. |
| `CompletionMode`             |    literal alias | Harness completion mode strings used by `HarnessCapabilities`. |
| `SessionMode`                |    literal alias | Session lifecycle values: `"transient"`, `"persistent"`.     |
| `SessionPolicy`              |    literal alias | Request session policy values: `"auto"`, `"keep"`, `"discard"`. |
| `StructuredOutputMode`       |    literal alias | Structured-output mode strings used by `HarnessCapabilities`. |
| `HarnessError`               |        exception | Base harnessbridge public error type.                        |
| `LaunchError`                |        exception | Launch/preparation failure type.                             |
| `InvalidPromptError`         |        exception | Invalid prompt payload error.                                |
| `HarnessNotInstalledError`   |        exception | Missing harness executable error.                            |
| `UnsupportedHarnessError`    |        exception | Unsupported harness/agent-mode error.                        |
| `UnsupportedCapabilityError` |        exception | Unsupported capability error, for example unavailable usage/session APIs. |
| `BenchmarkMatrix`            |        dataclass | Lightweight benchmark matrix runner.                         |
| `Scenario`                   |        dataclass | Benchmark scenario descriptor.                               |
| `SetupProfile`               |        dataclass | Benchmark setup descriptor.                                  |
| `CodingWindow`               |   context helper | Bounded repeated-run helper.                                 |
| `WindowResult`               |        dataclass | Result summary for a `CodingWindow`.                         |

`__version__` is also exported from `harnessbridge` and should remain present.

### Advanced runtime contract module

`harnessbridge.runtime.contracts` is a stable secondary import surface for code that integrates with runtime rendering or preview internals:

```python
from harnessbridge.runtime.contracts import (
    AssistantFrame,
    CaptureStrategy,
    CommandInvocation,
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

Use this only when top-level imports are insufficient. Normal downstream packages should prefer the top-level package.

### Explicitly internal / not stable

Only names exported from `harnessbridge.__all__`, `harnessbridge.runtime.contracts.__all__`, documented dataclasses/enums/literal aliases, and documented error classes are stable.

Downstream packages must not import from these modules as stable contracts:

- `harnessbridge.runtime._internal_*`
- `harnessbridge.cli.*`
- `harnessbridge.rendering.*`, except through documented CLI output behavior
- `harnessbridge.config.*`, unless a separate config API contract is created
- harness implementation modules such as `harnessbridge.adapters.pi`
- provider support modules such as `harnessbridge.adapters.pi_support`
- provider event parser modules such as `harnessbridge.adapters.pi_events`
- provider session implementation modules such as `harnessbridge.adapters.opencode_sessions` or `harnessbridge.adapters.copilot_sessions`

Compatibility facades such as `harnessbridge.runner`, `harnessbridge.supervisor`, `harnessbridge.runtime.supervisor`, and `harnessbridge.runtime.cli` may remain import-compatible, but downstream code should treat them as legacy facades and prefer top-level imports.

Stable functions and types may currently be owned by implementation modules. The owner module shown in `__module__` is not the contract. Import path stability is defined by the public surfaces above.

---

## 2. Stable execution API

### `HarnessClient`

Use `HarnessClient` for ordinary programmatic use. It binds one harness and common defaults, then exposes `run`, `stream`, `preview`, and `sessions`.

```python
from harnessbridge import HarnessClient, RunStatus

client = HarnessClient(
    harness="pi",
    cwd="/path/to/repo",
    model="openai/gpt-5.1",
    session_mode="transient",
    timeout=600,
)

result = client.run(
    "Run pytest. If one test fails, fix only the first failure.",
    disable_extensions=True,
    collect_events=True,
    collect_usage=True,
    pi_provider="openai",
    pi_thinking="high",
    pi_tools=("shell",),
)

if result.status is RunStatus.SUCCEEDED:
    print(result.best_text)
else:
    print(result.summary_line)
    print(result.best_text)
```

Stable constructor fields:

| Field          | Type                    | Meaning                                                      |
| -------------- | ----------------------- | ------------------------------------------------------------ |
| `harness`      | `str`                   | Required harness name: currently `"pi"`, `"codex"`, `"copilot"`, or `"opencode"`. |
| `cwd`          | `str | Path | None`     | Execution working directory default.                         |
| `session_mode` | `SessionMode`           | Default session lifecycle. Defaults to `"transient"`.        |
| `env`          | `dict[str, str] | None` | Runtime environment overrides.                               |
| `config`       | `Any`                   | Reserved for future higher-level config object support. Do not depend on semantics yet. |
| `model`        | `str | None`            | Default model identifier.                                    |
| `variant`      | `str | None`            | Default variant/thinking preset.                             |
| `agent_name`   | `str | None`            | Default agent/profile name where supported.                  |
| `timeout`      | `float | None`          | Default timeout in seconds.                                  |

Stable methods:

| Method                                | Equivalent                                                   |
| ------------------------------------- | ------------------------------------------------------------ |
| `client.run(prompt, **overrides)`     | `run_once(prompt=prompt, harness=client.harness, **client_defaults, **overrides)` |
| `client.stream(prompt, **overrides)`  | `run_stream(prompt=prompt, harness=client.harness, **client_defaults, **overrides)` |
| `client.preview(prompt, **overrides)` | `build_preview(prompt=prompt, harness=client.harness, **client_defaults, **overrides)` |
| `client.sessions`                     | Lazy `SessionManager` for supported providers.               |

`HarnessClient` accepts either a plain prompt string or a `RunRequest`.

### `RunRequest`

`RunRequest` is a lightweight request object for `HarnessClient` only:

```python
from datetime import timedelta
from pathlib import Path
from harnessbridge import HarnessClient, RunRequest

client = HarnessClient(harness="opencode", cwd=".")
request = RunRequest(
    prompt="Review the public API surface.",
    timeout=timedelta(minutes=10),
    session_policy="discard",
    capture="minimal",
    workspace_roots=(Path("."),),
)
result = client.run(request)
```

Stable fields:

| Field             | Type                             | Meaning                                                      |
| ----------------- | -------------------------------- | ------------------------------------------------------------ |
| `prompt`          | `str`                            | Prompt text.                                                 |
| `timeout`         | `float | timedelta | None`       | Per-request timeout. `timedelta` is converted to seconds.    |
| `session`         | `str | None`                     | Reserved. Passing it currently raises `LaunchError`; use provider-specific resume options instead. |
| `session_policy`  | `"auto" | "keep" | "discard"`    | Maps to default, persistent, or transient session mode.      |
| `capture`         | `"standard" | "minimal" | "off"` | Maps to default, `capture_strategy="tail"`, or `capture_strategy="off"`. |
| `title`           | `str | None`                     | Session/title hint.                                          |
| `workspace_roots` | `tuple[Path, ...]`               | Sets both read and write roots when provided.                |
| `metadata`        | `dict[str, object]`              | Caller metadata. Currently stored on request only; do not assume runtime propagation. |

### `run_once(...) -> RunResult`

Use this for direct one-shot execution without constructing a client.

```python
from harnessbridge import run_once

result = run_once(
    prompt="Run pytest and summarize failures.",
    harness="pi",
    model="openai/gpt-5.1",
    cwd="/path/to/repo",
    timeout=600,
    disable_extensions=True,
    capture_strategy="tail",
    collect_events=True,
    collect_usage=True,
    live_output=True,
    pi_provider="openai",
    pi_thinking="high",
)

result.raise_for_status()
print(result.best_text)
```

Stable keyword groups:

| Group                    | Keywords                                                     |
| ------------------------ | ------------------------------------------------------------ |
| Harness selection/config | `harness`, `model`, `agent_name`, `variant`, `session_mode`, `disable_extensions`, `config_file`, `title` |
| Workspace/environment    | `cwd`, `read_roots`, `write_roots`, `env`                    |
| Execution control        | `timeout`, `done_file`, `prompt_template_file`, `poll_interval_seconds`, `terminate_grace_seconds`, `kill_grace_seconds`, `thread_join_timeout_seconds` |
| Capture/events/usage     | `capture_output`, `capture_strategy`, `max_stdout_bytes`, `max_stderr_bytes`, `max_combined_output_bytes`, `collect_events`, `collect_usage` |
| Transcripts              | `stdout_transcript_path`, `stderr_transcript_path`, `event_transcript_path` |
| Live/callback mode       | `live_output`, `on_stdout_line`, `on_stderr_line`, `on_event` |
| Codex-specific           | `codex_ephemeral`, `codex_sandbox`, `codex_profile`, `codex_add_dirs`, `codex_config_overrides`, `codex_dangerously_bypass_approvals_and_sandbox` |
| Copilot-specific         | `copilot_permission_preset`, `copilot_add_dirs`, `copilot_allow_all_paths`, `copilot_allow_tools`, `copilot_deny_tools`, `copilot_allow_urls`, `copilot_deny_urls`, `copilot_allow_all_urls`, `copilot_continue`, `copilot_resume` |
| OpenCode-specific        | `opencode_auto_title`, `opencode_title_prefix`, `opencode_disable_prune`, `opencode_disable_autocompact`, `opencode_disable_claude_code_skills`, `opencode_disable_default_plugins`, `opencode_permission_json` |
| Pi-specific              | `pi_provider`, `pi_thinking`, `pi_tools`, `pi_no_tools`, `pi_no_session`, `pi_session_dir`, `pi_continue`, `pi_resume`, `pi_offline` |

Behavior contract:

- Empty or whitespace-only prompts are invalid. `run_once()` represents preparation/launch failures as a `RunResult` with `status == RunStatus.LAUNCH_ERROR`; `prepare_run()` and `build_preview()` raise `LaunchError` subclasses directly.
- Missing harness executables are launch failures, not successful runs.
- Unsupported harness/provider options must fail through the public `HarnessError` hierarchy or as `RunStatus.LAUNCH_ERROR` results.
- `RunResult.ok` is `True` only for `RunStatus.SUCCEEDED`.
- `RunResult.raise_for_status()` returns the same result on success and raises `HarnessError` on failure.
- `collect_usage=True` is only valid for harnesses that expose usage support. Currently Pi supports usage collection.
- `live_output=True` may force structured output on capable harnesses. This is useful for event capture and token usage extraction even without a live renderer.
- `disable_extensions=True` is a common switch that maps to provider-specific extension/plugin controls where supported. It is intentionally a no-op for providers that do not expose such a switch.
- `capture_strategy="tail"` is the preferred default for large CI or benchmark matrices where full transcripts are not required.

### `run_stream(...) -> Iterator[RunStreamItem]`

Use this for progress, event traces, or JSONL-style runtime feeds.

```python
from harnessbridge import run_stream

for item in run_stream(
    prompt="Fix the failing tests.",
    harness="opencode",
    cwd=".",
    collect_events=True,
    live_output=True,
):
    if item.kind == "stdout" and item.text:
        print(item.text, end="")
    elif item.kind == "event" and item.event:
        handle_event(item.event)
    elif item.kind == "result" and item.result:
        handle_result(item.result)
```

Stable `RunStreamItem.kind` values:

- `"stdout"`
- `"stderr"`
- `"event"`
- `"state"`
- `"result"`

A normal stream ends with exactly one `result` item unless the caller closes the iterator early or the process is externally interrupted.

### `prepare_run(...) -> PreparedRun`

Use this when a tool needs the resolved command and prompt but must not launch a harness.

```python
from harnessbridge import prepare_run

prepared = prepare_run(
    prompt="Run pytest",
    harness="pi",
    model="openai/gpt-5.1",
    cwd="/path/to/repo",
    pi_provider="openai",
)

print(prepared.command_display)
print(prepared.final_prompt)
```

`PreparedRun` is stable enough for runtime tooling and dry-run implementations, but ordinary downstream packages should prefer `build_preview()` unless they need command/environment details not present in `PreviewResult`.

Stable `PreparedRun` fields:

| Field                                                        | Purpose                                                      |
| ------------------------------------------------------------ | ------------------------------------------------------------ |
| `runtime_config`                                             | Resolved runtime config object. Treat as inspectable, not as a serialization contract. |
| `harness_extensions`                                         | Resolved provider extension config. Treat as inspectable, not as a serialization contract. |
| `harness`                                                    | Adapter object selected for the run. Do not persist or import adapter internals. |
| `run_cwd`                                                    | Resolved execution cwd.                                      |
| `resolved_done_file`                                         | Resolved done-file path.                                     |
| `resolved_prompt_template_file`                              | Resolved prompt template path.                               |
| `final_prompt`                                               | Final prompt sent to the harness after template, slash-command expansion, and done-file suffix injection. |
| `session_title`                                              | Resolved provider session title, when supported.             |
| `structured_output`                                          | Whether structured output is enabled for the run.            |
| `final_message_path`                                         | Temporary final-message capture path, when supported.        |
| `command`, `command_display`                                 | Exact child argv and shell-display string.                   |
| `resolved_config_files`, `resolved_primary_config_root`, `resolved_value_sources` | Config provenance.                                           |
| `synthesized_harness_env`, `synthesized_provider_env`        | Provider-generated environment overlay, without inherited process env. |
| `prompt_after_template`, `prompt_after_command_expansion`, `expanded_commands` | Prompt transformation details.                               |
| `resolved_read_roots`, `resolved_write_roots`                | Workspace root resolution.                                   |

### `build_preview(...) -> PreviewResult`

Use this for dry-run validation, command auditing, prompt hashing, prompt-size estimation, and benchmark planning.

```python
from harnessbridge import build_preview

preview = build_preview(
    prompt="Run pytest",
    harness="pi",
    model="openai/gpt-5.1",
    cwd="/path/to/repo",
    pi_provider="openai",
)

print(preview.command_display)
print(preview.prompt_hash)
print(preview.prompt_tokens_estimated)
```

`PreviewResult.prompt_tokens_estimated` is intentionally coarse and dependency-free. Use it only as an estimate when the harness does not return real token usage.

### `Runner`

Use `Runner` when a downstream package repeatedly runs prompts with the same defaults and wants direct access to `run`, `stream`, `prepare`, and `preview`.

```python
from harnessbridge import Runner

runner = Runner(
    harness="codex",
    cwd="/path/to/repo",
    model="gpt-5.1-codex",
    timeout=600,
    session_mode="transient",
    disable_extensions=True,
    codex_sandbox="workspace-write",
    codex_add_dirs=("../shared",),
)

preview = runner.preview("Run pytest")
result = runner.run("Run pytest")
```

Stable methods:

| Method                                | Equivalent                                                   |
| ------------------------------------- | ------------------------------------------------------------ |
| `runner.run(prompt, **overrides)`     | `run_once(prompt=prompt, **runner_defaults, **overrides)`    |
| `runner.stream(prompt, **overrides)`  | `run_stream(prompt=prompt, **runner_defaults, **overrides)`  |
| `runner.prepare(prompt, **overrides)` | `prepare_run(prompt=prompt, **runner_defaults, **overrides)` |
| `runner.preview(prompt, **overrides)` | `build_preview(prompt=prompt, **runner_defaults, **overrides)` |

`Runner` supports the same runtime keyword groups as `run_once`, except callback functions are passed as per-call overrides rather than constructor defaults.

---

## 3. Stable result contract

### Literal aliases and enum values

Stable literal values:

| Alias                  | Values                                                      |
| ---------------------- | ----------------------------------------------------------- |
| `CapturePolicy`        | `"standard"`, `"minimal"`, `"off"`                          |
| `CaptureStrategy`      | `"full"`, `"tail"`, `"off"`                                 |
| `CompletionMode`       | `"process_exit"`, `"terminal_event"`, `"hybrid"`            |
| `SessionMode`          | `"transient"`, `"persistent"`                               |
| `SessionPolicy`        | `"auto"`, `"keep"`, `"discard"`                             |
| `StructuredOutputMode` | `"none"`, `"json-lines"`, `"json-object"`, `"event-stream"` |

Stable `RunStatus` enum values:

| Value          | Meaning                                                      |
| -------------- | ------------------------------------------------------------ |
| `succeeded`    | Harness completed successfully.                              |
| `failed`       | Harness reported failure or exited unsuccessfully.           |
| `timed_out`    | Runtime timeout was reached.                                 |
| `interrupted`  | Runtime was interrupted, for example by keyboard interrupt or signal. |
| `terminated`   | Runtime deliberately terminated the process.                 |
| `launch_error` | Runtime could not prepare or launch the harness.             |

### `RunResult`

`RunResult` is the normalized output contract. Treat it as the primary storage and integration payload.

Stable fields:

| Field                                                        | Type                                      | Notes                                                  |
| ------------------------------------------------------------ | ----------------------------------------- | ------------------------------------------------------ |
| `harness`                                                    | `str`                                     | Resolved harness name.                                 |
| `status`                                                     | `RunStatus`                               | Terminal status.                                       |
| `prompt`                                                     | `str`                                     | Final prompt sent to the harness.                      |
| `cwd`                                                        | `str | None`                              | Resolved execution directory.                          |
| `command`                                                    | `list[str]`                               | Exact command argv used to launch the harness.         |
| `returncode`                                                 | `int | None`                              | Process return code when available.                    |
| `pid`                                                        | `int | None`                              | Child process id when available.                       |
| `started_at`, `finished_at`                                  | `datetime`                                | UTC timestamps; serialized as ISO strings.             |
| `duration_seconds`                                           | `float`                                   | Wall-clock runtime duration.                           |
| `completion_method`                                          | `str | None`                              | How harnessbridge considered the run complete.         |
| `stdout`, `stderr`                                           | `str | None`                              | Captured output according to capture policy.           |
| `done_file`                                                  | `str | None`                              | Resolved done-file path when used.                     |
| `final_message`                                              | `str | None`                              | Best final-message file output, when supported.        |
| `session_id`, `session_title`                                | `str | None`                              | Harness session identity when detected.                |
| `session_cleanup`                                            | `SessionCleanup | None`                   | Cleanup details for transient sessions.                |
| `provider_metadata`                                          | `dict[str, object] | None`                | Provider/harness metadata.                             |
| `terminal_event`                                             | `RuntimeEventPayload | None`              | Terminal structured event.                             |
| `assistant_frames`                                           | `list[AssistantFrame] | None`             | Captured assistant text frames.                        |
| `usage`                                                      | `TokenUsage | None`                       | Actual token usage when emitted and recognized.        |
| `usage_source`                                               | `str | None`                              | Event/source that provided usage.                      |
| `events`                                                     | `list[RunEvent] | None`                   | Captured structured events when `collect_events=True`. |
| `event_count`                                                | `int | None`                              | Count of captured structured events.                   |
| `stdout_bytes`, `stderr_bytes`                               | `int | None`                              | Byte counts.                                           |
| `runtime_warnings`                                           | `list[str] | None`                        | Non-fatal runtime warnings.                            |
| `stdout_truncated`, `stderr_truncated`                       | `bool`                                    | Capture truncation flags.                              |
| `capture_strategy`                                           | `CaptureStrategy | None`                  | Effective capture strategy.                            |
| `structured_output`                                          | `bool`                                    | Whether structured output was requested/enabled.       |
| `resolved_model`                                             | `str | None`                              | Effective model.                                       |
| `resolved_agent_name`                                        | `str | None`                              | Effective agent name.                                  |
| `resolved_variant`                                           | `str | None`                              | Effective variant/thinking mode.                       |
| `resolved_session_mode`                                      | `SessionMode | None`                      | Effective session lifecycle mode.                      |
| `resolved_prompt_template_file`                              | `str | None`                              | Effective prompt template file.                        |
| `resolved_config_files`                                      | `list[str] | None`                        | Config files that contributed to the run.              |
| `resolved_primary_config_root`                               | `str | None`                              | Primary config root.                                   |
| `resolved_value_sources`                                     | `dict[str, dict[str, str | None]] | None` | Source provenance for resolved settings.               |
| `prompt_hash`                                                | `str | None`                              | SHA-256 hash of final prompt.                          |
| `prompt_preview`                                             | `str | None`                              | Short prompt preview.                                  |
| `output_preview`                                             | `str | None`                              | Short output preview.                                  |
| `prompt_after_template`                                      | `str | None`                              | Prompt after template application.                     |
| `prompt_after_command_expansion`                             | `str | None`                              | Prompt after slash-command expansion.                  |
| `expanded_commands`                                          | `tuple[CommandInvocation, ...]`           | Expanded slash-command invocations.                    |
| `command_display`                                            | `str | None`                              | Shell-display command string.                          |
| `env_keys_applied`                                           | `list[str] | None`                        | Environment variable names applied, not values.        |
| `final_message_path_used`                                    | `bool`                                    | Whether final-message file capture was active.         |
| `stdout_transcript_path`, `stderr_transcript_path`, `event_transcript_path` | `str | None`                              | Transcript paths.                                      |
| `read_roots`, `write_roots`                                  | `list[str] | None`                        | Resolved workspace roots.                              |

Stable convenience properties/methods:

| Member                                         | Contract                                                     |
| ---------------------------------------------- | ------------------------------------------------------------ |
| `result.ok`                                    | `True` iff `result.status == RunStatus.SUCCEEDED`.           |
| `result.best_text`                             | Best human-readable output. Preference order: `final_message`, final assistant frame, `stdout`, normalized terminal event text, stderr tail, stdout tail. |
| `result.summary_line`                          | Compact human status line. Do not parse this for automation. |
| `result.normalized_terminal_event`             | Normalized event wrapper for terminal event.                 |
| `result.normalized_events`                     | List of normalized captured events.                          |
| `result.to_dict()`                             | Stable JSON-serializable payload.                            |
| `result.to_json(indent=None, sort_keys=False)` | JSON string produced from `to_dict()`.                       |
| `result.raise_for_status()`                    | Return self on success, raise `HarnessError` on failure.     |

### `TokenUsage`

Token usage is best-effort. `RunResult.usage is None` means no reliable usage was observed. A present `TokenUsage` object may still contain `None` for individual fields. Unknown must remain `None`; it must not be coerced to `0`.

Stable fields:

| Field                | Meaning                                                      |
| -------------------- | ------------------------------------------------------------ |
| `input_tokens`       | Prompt/input tokens, when reported.                          |
| `output_tokens`      | Completion/output tokens, when reported.                     |
| `cache_read_tokens`  | Cache-read tokens, when reported.                            |
| `cache_write_tokens` | Cache-write/cache-creation tokens, when reported.            |
| `total_tokens`       | Total tokens. If a harness omits total but reports enough parts, harnessbridge may derive it. |

Recommended helper shape:

```python
def usage_payload(result: RunResult) -> dict[str, int | str | None]:
    usage = result.usage
    return {
        "input_tokens": usage.input_tokens if usage else None,
        "output_tokens": usage.output_tokens if usage else None,
        "cache_read_tokens": usage.cache_read_tokens if usage else None,
        "cache_write_tokens": usage.cache_write_tokens if usage else None,
        "total_tokens": usage.total_tokens if usage else None,
        "usage_source": result.usage_source,
    }
```

### `PreviewResult`

`PreviewResult` is the stable dry-run contract for inspecting a run before launch.

Key fields for benchmark and audit tooling:

| Field                                                        | Purpose                                                      |
| ------------------------------------------------------------ | ------------------------------------------------------------ |
| `harness_name`                                               | Resolved harness.                                            |
| `resolved_model`, `resolved_agent_name`, `resolved_variant`, `resolved_session_mode` | Effective runtime identity.                                  |
| `run_cwd`                                                    | Resolved execution directory.                                |
| `resolved_done_file`, `resolved_prompt_template_file`        | Resolved file inputs.                                        |
| `session_title`                                              | Resolved session title.                                      |
| `structured_output`                                          | Whether structured output would be enabled.                  |
| `final_message_path`                                         | Final-message file path, if used.                            |
| `command`, `command_display`                                 | Command argv and shell-display string.                       |
| `discovered_config_files`, `primary_config_root`, `value_sources` | Config provenance.                                           |
| `harness_config_env`, `provider_env`, `env_kejys_applied`     | Environment provenance without exposing inherited environment by default. |
| `provider_settings`, `provider_metadata`                     | Provider-specific metadata/settings.                         |
| `harness_capabilities`                                       | Supported runtime features.                                  |
| `original_prompt`, `final_prompt`                            | Prompt before and after runtime transformations.             |
|`prompt_hash`, `prompt_preview`                              | Prompt identity and short display.                           |
| `original_chars`, `final_chars`                              | Prompt length metrics.                                       |
| `templated`, `done_file_suffix_injected`                     | Prompt transformation flags.                                 |
| `prompt_tokens_estimated`                                    | Coarse offline estimate.                                     |
| `prompt_after_template`, `prompt_after_command_expansion`, `expanded_commands` | Intermediate prompt forms.                                   |
| `read_roots`, `write_roots`                                  | Workspace root resolution.                                   |

`PreviewResult.to_dict()` and `PreviewResult.to_json()` are stable serialization helpers.

### `RunEvent`, `RuntimeEventPayload`, and `AssistantFrame`

`RunEvent` fields:

| Field       | Type                            | Meaning                           |
| ----------- | ------------------------------- | --------------------------------- |
| `timestamp` | `datetime`                      | Time the event was captured.      |
| `source`    | `"stdout" | "stderr" | "event"` | Source stream.                    |
| `raw_line`  | `str | None`                    | Raw line that produced the event. |
| `event`     | `RuntimeEventPayload | None`    | Parsed event payload.             |

`RuntimeEventPayload` is a best-effort `TypedDict` with optional keys such as `type`, `event`, `hookEventName`, `message`, `error`, `content`, `delta`, `output`, `text`, `command`, and `cmd`. Downstream packages must tolerate extra keys.

`AssistantFrame` fields:

| Field               | Meaning                                         |
| ------------------- | ----------------------------------------------- |
| `source_event_type` | Provider event type that produced the frame.    |
| `text`              | Assistant text.                                 |
| `is_partial`        | Whether the frame is an in-progress partial.    |
| `is_final`          | Whether the frame is a final assistant message. |
| `timestamp`         | Optional timestamp.                             |

### `SessionCleanup`

Stable fields:

| Field       | Meaning                                                  |
| ----------- | -------------------------------------------------------- |
| `requested` | Whether cleanup was requested by transient session mode. |
| `mode`      | Effective `SessionMode`.                                 |
| `performed` | Whether cleanup was attempted.                           |
| `deleted`   | Whether a session was deleted.                           |
| `warning`   | Non-fatal cleanup warning.                               |

### `HarnessCapabilities`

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
| `supports_sessions`  de`      | `StructuredOutputMode` value.                           |

Current built-in capability summary:

| Harness    | Structured output | Default structured output | Usage | Sessions | Structured mode |
| ---------- | ----------------- | ------------------------- | ----- | -------- | --------------- |
| `codex`    | yes               | yes                       | no    | no       | `json-lines`    |
| `copil         | Harness supports session identity or session lifecycle. |
| `strucot`  | yes               | no                        | no    | yes      | `json-lines`    |
| `opencode` | yes               | no                        | no    | yes      | `json-lines`    |
| `pi`       | yes               | no                        | yes   | yes      | `event-stream`  |

---

## 4. JSON and JSONL contract

### Result JSON

`RunResult.to_dict()` is the canonical Python serialization method. CLI JSON result output and result artifact files should expose compatible keys.

Rules for downstream packages:

- Use `result.to_dict()` for storage.
- Use `result_from_dict(payload)` for rehydration.
- Treat missing optional keys and `None` values as allowed.
- Store `status` as the enum value string, for example `"succeeded"`, not as `RunStatus.SUCCEEDED` text.
- Do not parse human output to recover status, token counts, or event data.
- Do not assume unknown token counts are zero.

### Stream JSONL

`run_stream()` emits `RunStreamItem` objects. A downstream JSONL adapter should serialize each item as:

```python
payload = {
    "timestamp": item.timestamp.isoformat(),
    "kind": item.kind,
    "text": item.text,
    "raw_line": item.raw_line,
    "event": item.event,
    "state": item.state,
    "result": item.result.to_dict() if item.result else None,
}
```

Stable item kinds are `stdout`, `stderr`, `event`, `state`, and `result`.

---

## 5. Session API contract

Session operations are exposed through `client.sessions`, not through provider internals.

```python
from harnessbridge import HarnessClient, UnsupportedCapabilityError

client = HarnessClient(harness="opencode", cwd=".", session_mode="persistent")

try:
    for session in client.sessions.list_sessions():
        print(session.session_id, session.title, session.updated)
except UnsupportedCapabilityError:
    print(f"{client.harness} does not expose session operations")
```

Stable `SessionInfo` shape returned by session managers:

| Field        | Type         | Meaning                                     |
| ------------ | ------------ | ------------------------------------------- |
| `session_id` | `str`        | Provider session id.                        |
| `title`      | `str`        | Provider/harness session title.             |
| `harness`    | `str`        | Harness name.                               |
| `path`       | `str | None` | Provider session path when known.           |
| `created`    | `int | None` | Provider creation timestamp when known.     |
| `updated`    | `int | None` | Provider modification timestamp when known. |

Stable `SessionManager` methods:

| Method               | Contract                                                     |
| -------------------- | ------------------------------------------------------------ |
| `list_sessions()`    | Return provider sessions for OpenCode/Copilot; raise `UnsupportedCapabilityError` for unsupported harnesses. |
| `get(session_id)`    | Return matching session or raise `LaunchError`.              |
| `delete(session_id)` | Delete provider session when supported; raise public errors on failure. |
| `clear_transient()`  | Currently returns an empty list unless future transient cleanup APIs are added. |
| `create(title=None)` | Currently raises `UnsupportedCapabilityError`; runs create sessions. |

Provider notes:

- Pi supports sessions at run time through `pi_no_session`, `pi_session_dir`, `pi_continue`, and `pi_resume`, but does not currently expose generic list/delete through `SessionManager`.
- OpenCode supports list/delete and transient cleanup by session id/title prefix.
- Copilot supports list/delete through its state directory and sidecar metadata.
- Codex currently has no generic session listing/deletion surface.

---

## 6. Benchmark and window helper contracts

### `BenchmarkMatrix`

`BenchmarkMatrix` is a lightweight helper, not a full benchmark framework. Benchmark packages may use it, but serious benchmark tools should own persistence, analysis, retries, and matrix semantics themselves.

Stable dataclasses:

| Type              | Stable fields                                                |
| ----------------- | ------------------------------------------------------------ |
| `Scenario`        | `id`, `prompt`, `cwd`, `expected_checks`, `metadata`         |
| `SetupProfile`    | `id`, `env`, `disable_extensions`, `clean_session`, `isolated_home` |
| `BenchmarkMatrix` | `scenarios`, `harnesses`, `setups`                           |
| `BenchmarkReport` | `results`, `write_json(path)`                                |

Example:

```python
from pathlib import Path
from harnessbridge import BenchmarkMatrix, HarnessClient, Scenario, SetupProfile

matrix = BenchmarkMatrix(
    scenarios=[
        Scenario(
            id="docs-review",
            prompt="Review README.md and suggest three concrete improvements.",
            cwd=Path("."),
        ),
    ],
    harnesses=[
        HarnessClient(harness="pi", cwd=".", session_mode="transient"),
        HarnessClient(harness="codex", cwd=".", session_mode="transient"),
    ],
    setups=[SetupProfile(id="extensions-off", disable_extensions=True)],
)
report = matrix.run(timeout_per_case=600)
report.write_json(".hbridge/benchmark-report.json")
```

### Recommended benchmark data model

For each run, store:

| Field                                  | Source                                                       |
| -------------------------------------- | ------------------------------------------------------------ |
| `benchmark_id`                         | Benchmark package.                                           |
| `case_id`                              | Benchmark package.                                           |
| `harness`                        tured_output_mo
