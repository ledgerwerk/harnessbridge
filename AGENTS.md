# AGENTS.md

This file defines how coding agents should work in the `harnessbridge` repository.

## 1. Communication

- Assume the user is technically strong.
- Be direct, concrete, and brief.
- Do not explain basic Python, Typer, subprocess, TOML, packaging, pytest, or dataclass concepts.
- Do not narrate trivial edits.
- Push back when a requested change weakens a CLI, config, runtime, or Python API contract.
- Ask a clarifying question only when ambiguity is likely to produce the wrong behavioral change.
- Otherwise, proceed with the smallest safe implementation.

## 2. Working Style

### 2.1 Prefer the smallest correct change

Default to the narrowest change that fixes the actual behavior.

Priorities:

1. behavior is correct
2. behavior is verified
3. intent is obvious in code
4. changes stay in the owning layer
5. CLI, config, dry-run, rendering, and library contracts remain stable unless the task explicitly changes them

Avoid:

- speculative abstractions
- hiding real provider differences behind generic normalization
- broad refactors during feature work
- renaming public symbols without a concrete payoff
- changing unrelated CLI text, ordering, or exit behavior
- changing `RunResult`, `PreviewResult`, dry-run, or JSON output shape casually
- changing prompt-processing order unless the task explicitly requires it
- weakening config validation to preserve old removed schemas
- mixing cleanup work into feature work

### 2.2 Treat current contracts as stability-sensitive

`harnessbridge` is alpha, but downstream users and tests already rely on these surfaces.

Preserve unless the task explicitly says otherwise:

- CLI entrypoint: `hbridge`
- root commands: `doctor`, `harnesses`, `file`, `replay`, `ps`, `kill`, `cleanup`, `config`, `commands`, `preview`
- provider run commands: `hbridge pi run`, `hbridge codex run`, `hbridge copilot run`, `hbridge opencode run`
- no root `hbridge run` command
- provider names: `pi`, `codex`, `copilot`, `opencode`
- common run options such as `--model`, `--variant`, `--session-mode`, `--disable-extensions`, `--cwd`, `--timeout`, `--done-file`, `--prompt-template-file`, `--env`, `--env-file`, `--dry-run`, artifact/transcript options, capture options, `--collect-events`, `--output`, `--json`, `--live`, `--present-live`, `--rich`, and `--verbosity`
- provider-specific short options such as `--provider`, `--thinking`, `--tool`, `--no-tools`, `--no-session`, `--session-dir`, `--continue`, `--resume`, `--offline` for Pi
- machine-readable CLI output from `--output json` and `--output jsonl`
- dry-run payload structure from `build_dry_run_payload`
- public imports from `harnessbridge.__init__`
- public imports from `harnessbridge.runtime.contracts`
- compatibility facades: `harnessbridge.runner`, `harnessbridge.supervisor`, `harnessbridge.runtime.cli`, `harnessbridge.runtime.supervisor`
- `run_once(...)`, `run_stream(...)`, `prepare_run(...)`, and `build_preview(...)` parameters and semantics
- `HarnessClient`, `Runner`, `RunRequest`, `RunResult`, `PreviewResult`, `RunStreamItem`, and `RunStatus`
- `RunStatus` values: `succeeded`, `failed`, `timed_out`, `interrupted`, `terminated`, `launch_error`
- `RunStreamItem.kind` values: `stdout`, `stderr`, `event`, `state`, `result`
- `result_to_dict`, `preview_to_dict`, and `result_from_dict` serialization behavior
- config discovery and config precedence rules
- supported config schema: `default_harness` and `[harness.<name>]`

If a task must break one of these, call it out explicitly in the plan and tests.

### 2.3 Solve tasks as verifiable outcomes

Use this loop:

1. identify the layer that owns the behavior
2. make the smallest coherent code change
3. run the narrowest useful test
4. widen verification only when the change crosses layers

Examples:

- provider command bug -> provider adapter test, for example `tests/test_pi_harness.py`
- config precedence or schema bug -> `tests/test_config.py`
- prompt template / slash-command expansion bug -> `tests/test_utils.py`, `tests/test_commands.py`, and targeted supervisor tests
- CLI option forwarding or output bug -> `tests/test_cli.py` or `tests/test_cli_options.py`
- live event normalization bug -> `tests/test_live_events.py`, provider live tests, or presentation renderer tests
- subprocess lifecycle, timeout, done-file, signal, or capture bug -> `tests/test_supervisor.py`
- public API surface change -> `tests/test_runtime_api_surface.py`, `tests/test_models.py`, and downstream contract tests

## 3. Repository-Specific Guidance

### 3.1 What this project is

`harnessbridge` is a typed Python bridge over external coding-agent CLIs. It resolves TOML config, builds provider-specific commands, launches subprocesses, supervises process lifecycle, handles timeouts and signals, captures stdout/stderr/events, parses structured events, supports live rendering, writes artifacts/transcripts, manages sessions, collects usage where supported, and normalizes results into `RunResult`.

Supported harnesses:

- Pi: `hbridge pi run`
- Codex: `hbridge codex run`
- GitHub Copilot CLI: `hbridge copilot run`
- OpenCode: `hbridge opencode run`

Important surfaces:

- `harnessbridge/__init__.py` — top-level public import surface.
- `harnessbridge/client.py` — `HarnessClient` wrapper.
- `harnessbridge/runtime/runner.py` — `Runner`, `run_once`, `run_stream`, `prepare_run`, `build_preview` owner surface.
- `harnessbridge/runtime/contracts.py` — narrow public runtime contract re-export.
- `harnessbridge/runner.py`, `harnessbridge/supervisor.py`, `harnessbridge/runtime/cli.py`, `harnessbridge/runtime/supervisor.py` — compatibility facades. Do not add core logic here.
- `harnessbridge/models.py` — `RunResult`, `PreviewResult`, `RunStatus`, events, usage, capabilities, public literals.
- `harnessbridge/requests.py` — `RunRequest`, capture/session policy literals.
- `harnessbridge/errors.py` — public exception taxonomy.
- `harnessbridge/commands.py` — slash command discovery, parsing, expansion, frontmatter runtime overrides.
- `harnessbridge/utils.py` — prompt file/template utilities and result serialization.
- `harnessbridge/adapters/base.py` — harness protocol and default adapter behavior.
- `harnessbridge/adapters/codex.py`, `copilot.py`, `opencode.py`, `pi.py` — provider command construction, capability declarations, terminal-event classification, env hooks, session metadata hooks.
- `harnessbridge/adapters/*_support.py` — provider-specific option normalization and metadata helpers.
- `harnessbridge/adapters/pi_events.py` and `harnessbridge/rendering/live_events.py` — structured event normalization.
- `harnessbridge/config/*` — config discovery, schema validation, provider config building, value source tracking, precedence resolution.
- `harnessbridge/cli/*` — CLI parameter definitions, option aggregation, artifacts, config commands, slash command commands, env parsing, preview commands.
- `harnessbridge/runtime/_internal_cli_root.py` — Typer app registration and root/provider command surfaces.
- `harnessbridge/runtime/provider_run_dispatch.py` — provider run command dispatch and provider-specific CLI values.
- `harnessbridge/runtime/_internal_cli.py` — runtime CLI handlers and rendering glue.
- `harnessbridge/runtime/_internal_supervisor.py` — orchestration entrypoint for preparation, execution, streaming, preview, and dry-run payloads.
- `harnessbridge/runtime/monitor.py` — process monitoring, terminal event, done-file, and timeout loop.
- `harnessbridge/runtime/capture.py` and `supervisor_capture.py` — stdout/stderr/event capture, transcript writing, capture limits, callback safety.
- `harnessbridge/runtime/supervisor_paths.py` — cwd, done-file, prompt-template, final-message path validation and cleanup.
- `harnessbridge/runtime/supervisor_signals.py` and `runtime/registry.py` — signal handling and tracked run registry.
- `harnessbridge/rendering/*` — human, JSON, JSONL, markdown, live, presentation, preview, and optional rich output.
- `harnessbridge/sessions/*` and provider session modules — session abstraction and provider-specific session listing/deletion.
- `harnessbridge/windows.py` — bounded coding windows.
- `harnessbridge/benchmark.py` — benchmark matrix API.
- `docs/`, `examples/`, `README.md` — user-facing docs that should track behavior changes.

### 3.2 Respect the architecture

Put behavior in the layer that owns it.

- CLI parsing, help text, command registration -> `harnessbridge/cli/*`, `harnessbridge/runtime/_internal_cli_root.py`, `harnessbridge/runtime/provider_run_dispatch.py`.
- CLI rendering and root command handlers -> `harnessbridge/runtime/_internal_cli.py`, `harnessbridge/rendering/*`, `harnessbridge/cli/cli_artifacts.py`.
- provider command syntax and capability flags -> `harnessbridge/adapters/*.py` and `harnessbridge/adapters/*_support.py`.
- config schema, validation, and precedence -> `harnessbridge/config/schema.py`, `harnessbridge/config/resolver.py`, provider config modules, and `harnessbridge/config/resolution.py`.
- prompt reading, template replacement, and serialization -> `harnessbridge/utils.py`.
- slash command parsing and expansion -> `harnessbridge/commands.py`.
- process lifecycle, streaming, timeout, done-file, final-message, registry, env assembly -> runtime supervisor modules.
- event normalization and live presentation -> provider event modules and `harnessbridge/rendering/live_events.py`.
- public result/status contracts -> `harnessbridge/models.py` and `harnessbridge/runtime/contracts.py`.
- public exception behavior -> `harnessbridge/errors.py`.

Do not add reusable behavioral logic to compatibility facades or docs-only modules.

### 3.3 Prefer reusable fixes over CLI-only patches

When a bug appears through the CLI, check whether the real issue lives below it.

Good:

- fix command construction in the relevant adapter
- fix option normalization in a provider support module
- fix config precedence in `resolve_runtime_context`
- fix slash-command expansion in `harnessbridge/commands.py`
- fix prompt-template behavior in `harnessbridge/utils.py` or `prepare_run`
- fix capture/termination behavior in runtime supervisor/capture/monitor modules
- fix JSON/human presentation in the renderer layer

Less good:

- patching around provider adapter bugs only in Typer callbacks
- special-casing one provider in generic CLI output when adapter capabilities should expose the difference
- duplicating config resolution outside `harnessbridge.config`
- bypassing `RunResult`/`PreviewResult` serialization helpers

## 4. Key Behavioral Contracts

### 4.1 Provider-specific run commands only

`hbridge run` has been removed. Keep provider execution explicit:

```bash
hbridge pi run "Fix tests"
hbridge codex run "Fix tests"
hbridge copilot run "Fix tests"
hbridge opencode run "Fix tests"
```

Do not reintroduce root `run`, hidden compatibility aliases, or dual command paths unless explicitly requested.

### 4.2 Dry-run is a first-class debug contract

`--dry-run` on provider run commands must not launch a subprocess. It must resolve the same command/config/env as a real run and emit a dry-run payload.

Dry-run output includes:

- summary: harness, model, agent name, variant, session mode
- prepared paths and structured-output settings
- discovered config files and value sources
- provider settings and metadata
- command `argv` and display string
- environment sources, overlay, and effective environment
- prompt hash, preview, and size metadata

Rules:

- preserve `kind = "dry_run"`, `version`, and `schema_version` unless intentionally changing the schema
- `--output json` must remain machine-readable
- `--output jsonl` is rejected for dry-run
- never launch real harness processes in dry-run tests
- treat dry-run output as potentially secret-bearing because it can include env values and provider settings

### 4.3 Prompt processing order matters

Current preparation order is:

1. validate prompt is non-empty
2. resolve config and value sources
3. resolve `cwd`, read/write roots, `done_file`, and `prompt_template_file`
4. validate `done_file` does not already exist
5. apply prompt template, if configured
6. discover and expand slash commands
7. overlay slash-command runtime overrides
8. inject done-file completion suffix
9. resolve session title
10. decide structured output and final-message file behavior
11. build the provider command

Do not reorder this casually. Template application happens before slash-command expansion, and done-file suffix injection happens after both.

### 4.4 Prompt templates are strict

Supported placeholders:

- `{{prompt}}`
- `%PROMPT%`

Rules:

- replacement treats prompt text literally
- template files are UTF-8 text files
- missing placeholders are an error
- path resolution is handled by runtime path helpers
- update `tests/test_utils.py` and focused supervisor tests when changing this behavior

### 4.5 Slash commands are runtime inputs, not simple text macros

Slash command files live under discovered `prompts/` directories and must be Markdown files with frontmatter.

Allowed frontmatter keys:

- `description`
- `harness`
- `agent`
- `model`
- `variant`

Slash command expansion can apply runtime overrides. Preserve:

- command filename validation
- cycle detection
- max-depth behavior
- `$@`, `$1`, `$#`, and indentation behavior
- source path tracking in `SlashPromptInvocation`
- command override precedence through `_overlay_command_runtime_context`

### 4.6 Config schema is intentionally strict

Current config uses:

```toml
default_harness = "pi"

[harness.pi]
model = "openai/gpt-5.1"
provider = "openai"
```

Strictly removed and invalid:

- top-level `harness = "pi"`
- `[harnesses.<name>]`
- top-level runtime keys such as `model`, `variant`, `timeout`, `session_mode`, `cwd`, `done_file`, `prompt_template_file`, `json`, `disable_extensions`, `collect_events`, `collect_usage`, and `env`
- top-level provider sections `[pi]`, `[codex]`, `[copilot]`, `[opencode]`
- removed `[project]` and `[ingest]` sections

Do not add compatibility mode or deprecation paths unless explicitly requested. This project has not promised old config compatibility.

### 4.7 Config precedence matters

Effective precedence is:

1. explicit CLI/API argument
2. selected `[harness.<name>]` config value
3. default value

`default_harness` selects the harness only when no explicit harness was provided.

Provider-specific options must only apply to the selected provider. Wrong-provider options should raise clear `LaunchError`s rather than being silently ignored.

### 4.8 Config discovery matters

Discovery order:

1. explicit `--config-file`
2. `HBRIDGE_CONFIG`
3. local `./harnessbridge.toml`
4. global `~/.config/harnessbridge/harnessbridge.toml`

Merged config layers preserve source tracking. Do not weaken `ResolvedRuntimeContext`, `source_for`, `value_source_for`, `discovered_config_files`, or `primary_config_root` behavior.

### 4.9 Environment precedence matters

Child environment construction combines:

1. inherited environment
2. harness config env synthesized by the adapter
3. provider runtime env synthesized by the adapter
4. explicit/config runtime env

`build_dry_run_payload` must expose sources, overlay, and effective environment consistently. Tests should cover collisions when changing this path.

### 4.10 Extension/plugin disabling is a shared runtime concept

`disable_extensions` is common config/CLI/API behavior, but provider command syntax differs:

- OpenCode: `--pure`
- Pi: `--no-extensions`
- Codex: `--disable plugins`
- Copilot: no equivalent command flag at present

Keep the common option in config/runtime surfaces, and keep provider translation in adapters.

### 4.11 Structured output drives runtime behavior

Structured output is not cosmetic. It affects:

- command arguments
- event parsing
- live rendering
- terminal-event completion
- assistant frame extraction
- best-effort usage parsing
- final-message behavior

Preserve capability methods:

- `supports_structured_output()`
- `default_structured_output()`
- `supports_final_message_file()`
- `supports_usage()`
- `supports_sessions()`
- `structured_output_mode()`
- `completion_hint()`
- `parse_event_line(...)`
- `classify_terminal_event(...)`
- `session_update_from_event(...)`

### 4.12 Live mode is not only display

`live_output=True` can force structured output for providers that support it and wires callbacks/presentation rendering.

When touching live behavior, test:

- callback invocation
- event normalization
- assistant frame extraction
- raw JSON suppression in presentation mode
- final buffered output suppression when already streamed
- JSON and JSONL behavior when live flags are present

### 4.13 Human output has precedence rules

Human output should remain concise and predictable.

Preserve the existing preference order:

1. status/summary
2. final message when present
3. normalized assistant frames when available
4. captured stdout
5. stderr/failure summary and notices where relevant
6. events/diagnostics only when requested by verbosity or flags

Do not duplicate live-rendered output in final output.

### 4.14 JSON and JSONL output are APIs

Treat CLI JSON as a machine contract.

When touching JSON/JSONL:

- preserve key names and status values
- preserve timestamp ISO formatting
- preserve stream item `kind` values
- test payload shape and exit code together
- keep stdout machine-readable in JSON modes
- do not require consumers to parse human text

### 4.15 Process control must stay deliberate

This project starts and stops real subprocesses.

Be especially careful with:

- `subprocess.Popen` options
- `start_new_session=True`
- parent-death signal behavior
- process group termination
- SIGTERM/SIGKILL escalation
- timeout handling
- done-file-triggered termination
- terminal-event-triggered termination
- capture thread draining and join timeouts
- final-message file lifecycle
- transient session cleanup
- active run registry creation/removal
- KeyboardInterrupt and SIGTERM handling

Prefer explicit control flow and focused tests over cleverness.

## 5. Provider-Specific Rules

### 5.1 Keep provider differences explicit

Do not force providers into a false common model.

Current differences include:

- Pi uses `pi -p --mode text/json`, receives prompt through stdin, supports usage, maps `variant`/`thinking`, uses event-stream structured output, and defaults session behavior through `no_session`/`session_mode` mapping.
- Codex uses `codex exec`, rejects `agent_name`, maps `variant` to `-c model_reasoning_effort=...`, supports `--json`, supports final-message file via `--output-last-message`, and has sandbox/profile/add-dir/config override flags.
- Copilot uses `copilot -p PROMPT --no-ask-user --stream on/off`, maps `variant` to `--effort`, supports permission presets, add dirs, tool/url allow/deny controls, and uses `-s` when not in structured-output mode.
- OpenCode uses `opencode run`, supports `--format json`, `--dir`, `--agent`, `--variant`, session titles, and provider env controls for prune/autocompact/plugins/permissions.

Provider-specific behavior belongs in provider adapters/support modules and provider-focused tests.

### 5.2 Add new provider behavior in the provider layer

When changing one provider’s syntax or capabilities:

- update the adapter or provider support module
- expose capability changes through adapter methods
- update config validation/building if config keys are added
- update Typer option definitions and provider dispatch only when the CLI surface changes
- add provider-focused tests
- update README/docs/examples when user-facing behavior changes

Do not spread one provider’s command rules across generic supervisor internals.

### 5.3 Session behavior differs by provider

Keep session handling explicit.

- Pi supports sessions and has `no_session`, `session_dir`, `continue`, and `resume` controls.
- OpenCode supports sessions, title generation, list/delete, and transient cleanup by title prefix/session id.
- Copilot supports sessions, title generation, sidecar metadata, list/delete, and transient cleanup.
- Codex currently has transient-only behavior through execution flags and does not expose the same session listing/deletion surface.

When touching sessions, test the relevant provider session module and any supervisor cleanup path.

## 6. Config and Path Rules

### 6.1 Validate near the boundary

- parse and type-check TOML in `load_config` / schema validation
- resolve precedence and value sources in `resolve_runtime_context`
- build provider config in provider config modules
- validate filesystem paths in `harnessbridge/runtime/supervisor_paths.py`
- surface user-facing failures through public exceptions, usually `LaunchError` or a specific subclass

Do not scatter config assumptions through unrelated modules.

### 6.2 Preserve path-resolution behavior

Path behavior includes:

- `cwd` must exist and be a directory
- relative `done_file` resolves against resolved `cwd` when present, otherwise current process directory
- relative `prompt_template_file` resolves the same way
- `done_file` must not already exist
- prompt-template file must exist and be a file
- read/write workspace roots resolve through runtime path helpers
- final-message temp files must be cleaned up

Changes here need focused supervisor path tests.

### 6.3 Keep provider config env behavior local to adapters

Adapter `config_env(...)` behavior is provider-specific:

- Codex: `CODEX_HOME` when harness config root exists
- Copilot: `COPILOT_HOME` when harness config root exists
- OpenCode: `OPENCODE_CONFIG` for config file or `OPENCODE_CONFIG_DIR` for directory
- Pi: `PI_CODING_AGENT_DIR` when harness config root exists

Do not recreate this logic in CLI or config resolver code.

## 7. Public API Rules

### 7.1 Top-level imports are tested

The top-level `harnessbridge` package exports the recommended runtime contract. Do not remove, reorder casually, or move owners without updating `tests/test_runtime_api_surface.py`.

Current public imports include:

```python
from harnessbridge import (
    HarnessClient,
    Runner,
    RunRequest,
    RunResult,
    PreviewResult,
    RunStreamItem,
    RunStatus,
    RunEvent,
    TokenUsage,
    AssistantFrame,
    SessionCleanup,
    HarnessCapabilities,
    CapturePolicy,
    CaptureStrategy,
    CompletionMode,
    SessionMode,
    SessionPolicy,
    StructuredOutputMode,
    HarnessError,
    LaunchError,
    InvalidPromptError,
    HarnessNotInstalledError,
    UnsupportedHarnessError,
    UnsupportedCapabilityError,
    run_once,
    run_stream,
    build_preview,
    prepare_run,
    result_from_dict,
)
```

### 7.2 Do not import CLI/workflow modules from package import

Importing `harnessbridge` should not pull in CLI or removed workflow modules. Keep the public package import lightweight.

### 7.3 Treat `RunResult` as the normalized output contract

Preserve field names and meanings unless the task explicitly changes them.

Important fields include:

- identity and status: `harness`, `status`, `returncode`, `pid`, timestamps, duration
- execution: `prompt`, `cwd`, `command`, `command_display`, `completion_method`
- output: `stdout`, `stderr`, `final_message`, `output_preview`, truncation flags, byte counts
- completion: `done_file`, `terminal_event`, `events`, `event_count`
- structured output: `assistant_frames`, `usage`, `usage_source`, `structured_output`
- config/runtime metadata: resolved model/agent/variant/session mode, config files, value sources, prompt hash/preview
- artifacts: transcript paths, final message path flag
- sessions: `session_id`, `session_title`, `session_cleanup`
- workspace roots: `read_roots`, `write_roots`
- slash commands: `prompt_after_template`, `prompt_after_slash_prompt_expansion`, `slash_prompt_invocations`

Add serialization and round-trip tests for any new field.

### 7.4 Treat `PreviewResult` as dry-run/inspection API

`PreviewResult` is used by Python callers and CLI preview rendering. Keep it aligned with `prepare_run` and dry-run payload behavior.

### 7.5 Treat `RunRequest` as a narrow request abstraction

`RunRequest.session` is reserved and currently rejected by `HarnessClient`. Use provider-specific resume options such as `pi_resume` or `copilot_resume` for 0.1.x behavior.

Do not silently start honoring `RunRequest.session` without designing and testing a generic session protocol.

## 8. CLI-Specific Rules

### 8.1 Preserve provider command ergonomics

Provider commands should use short, provider-local option names, not prefixed internal names.

Examples:

- Pi: `--provider`, `--thinking`, `--tool`, not `--pi-provider`
- Codex: `--ephemeral`, not `--codex-ephemeral`
- Copilot: `--permission-preset`, not `--copilot-permission-preset`
- OpenCode: `--disable-autocompact`, not `--opencode-disable-autocompact`

Internal Python parameters may remain provider-prefixed where needed to avoid collisions.

### 8.2 Update help text with behavior changes

When adding or changing CLI behavior, update:

- Typer option help in `harnessbridge/cli/cli_param_defs.py`
- provider dispatch wiring in `harnessbridge/runtime/provider_run_dispatch.py`
- CLI docs in `docs/cli/index.rst`
- README/examples when user-facing
- CLI tests for help and forwarding behavior

### 8.3 Keep output modes distinct

Output modes include human/text, JSON, JSONL, raw, final-message, markdown, quiet, compact/audit views, live, and presentation live.

Rules:

- `--output json` writes one JSON payload
- `--output jsonl` streams JSONL items and final result
- `--output final-message` prefers clean assistant final text
- `--output raw` is for captured streams
- live rendering must not corrupt JSON/JSONL stdout
- `--hide-stdout` affects raw/human display, not internal capture semantics

### 8.4 Artifacts are part of the debugging contract

Artifact-related behavior lives in `harnessbridge/cli/cli_artifacts.py` and runtime transcript/final-message helpers.

Preserve:

- `--artifact-dir`
- `--transcript-dir`
- `--stdout-transcript`
- `--stderr-transcript`
- `--event-transcript`
- `--result-file`
- `--save-final-message`
- `--markdown-report`

When changing artifact output, update both writer tests and renderer tests where relevant.

## 9. Rendering Rules

### 9.1 Keep renderers separate from runtime behavior

Rendering should not change process execution semantics. Runtime data should be collected before presentation-specific formatting.

Renderer ownership:

- `rendering/json_mode.py` and `json_payloads.py` — JSON/JSONL payload rendering
- `rendering/plain.py`, `plain_composition.py`, `plain_emit.py`, `plain_helpers.py` — human/plain output
- `rendering/output_v2.py` — structured report sections and next actions
- `rendering/markdown.py` — markdown reports
- `rendering/live.py`, `live_events.py`, `live_presentation.py` — live event state and presentation
- `rendering/preview.py` — preview output
- `rendering/rich_optional.py` — optional rich integration

Do not make runtime modules depend on optional rich behavior.

### 9.2 Event normalization should stay provider-aware

Raw provider events vary. Normalize them without leaking low-value raw JSON into presentation mode.

When touching event rendering, use fixture-backed tests:

- `tests/fixtures/pi_session_events.jsonl`
- `tests/fixtures/copilot_session_events.jsonl`
- `tests/fixtures/opencode_session_events.jsonl`

## 10. Testing Expectations

### 10.1 Minimum rule

Every non-trivial behavior change needs verification. Prefer the narrowest test that proves the change.

### 10.2 Test closest to the changed logic

- adapter command changes -> `tests/test_<provider>_harness.py`
- provider event parsing -> `tests/test_pi_events.py`, `tests/test_<provider>_live.py`, `tests/test_live_events.py`
- config schema or precedence -> `tests/test_config.py`
- CLI option forwarding/help/output -> `tests/test_cli.py`, `tests/test_cli_options.py`
- prompt/template behavior -> `tests/test_utils.py` and supervisor tests
- slash commands -> `tests/test_commands.py` and supervisor integration where runtime overrides matter
- process lifecycle/capture/signal/session cleanup -> `tests/test_supervisor.py`
- model/result serialization -> `tests/test_models.py`
- public API/import contract -> `tests/test_runtime_api_surface.py`, `tests/test_downstream_contract_example.py`
- examples -> `tests/test_examples_compile.py`
- renderers -> `tests/test_renderers_output_v2.py`, `tests/test_live_presentation_renderer.py`
- run registry -> CLI and runtime registry tests

### 10.3 Verify regression paths, not only happy paths

Include error-path checks when relevant:

- missing harness
- unsupported harness name
- harness executable not installed
- empty prompt
- invalid config types
- removed config schema (`harness = "..."`, `[harnesses]`, top-level runtime keys)
- provider options supplied to the wrong harness
- invalid `cwd`
- existing `done_file`
- missing prompt-template file
- prompt template without `{{prompt}}` or `%PROMPT%`
- invalid timeout/grace values
- conflicting provider flags such as Pi tools/no-tools or continue/resume
- missing or partial usage metadata
- JSON vs human vs JSONL output behavior
- dry-run environment precedence
- timeout / terminal-event / done-file / forced-termination paths
- transient session cleanup warnings

### 10.4 Tests must not launch real harnesses

Tests should patch `harnessbridge.runtime._internal_supervisor.subprocess.Popen` or use existing fake harnesses/processes. Do not call real `codex`, `copilot`, `opencode`, or `pi` from tests.

### 10.5 Avoid oversized test runs unless necessary

Typical progression:

1. specific affected test
2. affected test file
3. related cluster
4. full suite only for broad, cross-layer, or release-critical changes

## 11. Documentation Rules

Update docs when behavior changes.

Likely docs targets:

- `README.md` — quick start, supported harness matrix, public API, config example
- `docs/cli/index.rst` — CLI prompts/options/output modes
- `docs/config/index.rst` — config schema, discovery, precedence, examples
- `docs/examples/index.rst` and `examples/README.md` — workflows and demos
- `docs/api/*.rst` — public API changes
- `docs/extending/adapters.rst` — adapter/capability changes
- `docs/release.rst` and `docs/changelog.rst` — release process or release notes

Keep docs consistent with tests. Do not document compatibility behavior that the schema rejects.

## 12. Code Style Rules

- Follow existing repository style first.
- Use Python 3.10-compatible syntax.
- Keep functions focused and explicit.
- Prefer clear names over compressed cleverness.
- Add type hints for new or changed public/core functions.
- Preserve public exception types unless a real API change is intended.
- Avoid new dependencies unless explicitly requested.
- Keep optional dependencies optional; `rich` must remain optional.
- Do not reformat unrelated files.
- Do not rename public symbols without tests and explicit reason.
- Do not use git commands or create commits.

## 13. Preferred Verification Commands

Use the narrowest relevant command first.

```bash
# install editable package
python -m pip install -e .

# optional dev install
python -m pip install -e ".[dev]"

# targeted tests
pytest tests/test_config.py
pytest tests/test_cli.py
pytest tests/test_cli_options.py
pytest tests/test_commands.py
pytest tests/test_utils.py
pytest tests/test_models.py
pytest tests/test_runtime_api_surface.py
pytest tests/test_downstream_contract_example.py
pytest tests/test_supervisor.py
pytest tests/test_supervisor_metadata.py
pytest tests/test_codex_harness.py
pytest tests/test_copilot_harness.py
pytest tests/test_copilot_live.py
pytest tests/test_copilot_sessions.py
pytest tests/test_opencode_harness.py
pytest tests/test_opencode_live.py
pytest tests/test_pi_harness.py
pytest tests/test_pi_events.py
pytest tests/test_live_events.py
pytest tests/test_live_presentation_renderer.py
pytest tests/test_renderers_output_v2.py
pytest tests/test_examples_compile.py

# full test suite
pytest

# lint
ruff check --config=.ruff.toml .

# format only when requested or when formatting touched files is necessary
ruff format .

# type-check public/core changes
mypy harnessbridge
```

Notes:

- Prefer targeted `pytest` before `pytest`.
- Run `ruff check --config=.ruff.toml .` when touching Python code.
- Run `mypy harnessbridge` when changing typed public or core runtime logic.
- Do not install extra packages unless explicitly requested.

## 14. What good agent work looks like here

A strong change usually has these properties:

- edits the owning layer
- preserves provider differences explicitly
- preserves provider run command ergonomics
- preserves strict config schema and value-source tracking
- preserves prompt-template, slash-command, and done-file ordering
- preserves dry-run and preview introspection
- preserves `RunResult`, `PreviewResult`, JSON, and JSONL contracts
- preserves process lifecycle behavior
- adds or updates focused tests
- updates docs for user-facing changes
- avoids broad churn

## 15. What to avoid

- reintroducing `hbridge run`
- adding compatibility for removed config schemas without an explicit task
- fixing provider command construction only in CLI wrappers
- hiding provider command rules behind unclear generic abstractions
- changing `RunResult` or `PreviewResult` shape without serialization tests
- changing CLI text, JSON, or dry-run payloads casually
- corrupting JSON/JSONL stdout with human or live text
- reordering template expansion, slash command expansion, and done-file suffix injection without intent
- weakening path validation or process-stop behavior without tests
- mixing refactors with feature work
- broad style churn
- launching real provider CLIs from tests
