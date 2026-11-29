# harnessbridge

Typed Python bridge around coding harness CLIs.

## Why

`harnessbridge` gives Python applications one API for running coding harnesses
such as OpenCode, GitHub Copilot CLI, Codex, Every Code, and Pi. It handles command
construction, process supervision, timeouts, structured event parsing, output
capture, best-effort usage parsing, sessions, previews, and normalized result objects.

## harnessbridge vs orchestrators

`harnessbridge` is a runtime bridge, not an orchestrator. It runs one prompt through one installed CLI harness and returns a normalized result. It does not decompose tasks, manage git worktrees, verify merges, open PRs, or coordinate agent crews.

Tools such as Bernstein can use harnessbridge underneath as a process/runtime layer. harnessbridge can also wrap an orchestrator CLI as an opaque child process, but it will not manage that orchestrator's internal agents or state.

## Supported harnesses

| Harness    | Command                        | Structured output | Sessions               | Usage       | Notes                                               |
| ---------- | ------------------------------ | ----------------- | ---------------------- | ----------- | --------------------------------------------------- |
| OpenCode   | `hbridge opencode run`         | yes               | yes                    | best-effort | supports title and plugin controls                  |
| Copilot    | `hbridge copilot run`          | yes               | yes                    | best-effort | supports permission presets and URL/tool allow/deny |
| Every Code | `hbridge code run`             | yes               | no generic session API | best-effort | Codex-compatible fork using `code` and `CODE_HOME`  |
| Codex      | `hbridge codex run`            | yes               | no generic session API | best-effort | supports sandbox/profile/add-dir/config overrides   |
| Pi         | `hbridge pi run`               | yes               | yes                    | yes         | supports provider/thinking/tools                    |
| Custom     | `hbridge custom run <profile>` | configurable      | no                     | no          | declarative argv-based wrapper for local CLI agents |

The commands above are provided by independent extensions. Install only the provider distributions you need; the CLI exposes commands and options only for installed extensions.

## Install

Install the provider-neutral Python API:

```bash
pip install harnessbridge
```

Install the CLI and Pi commands:

```bash
pip install harnessbridge-cli 'harnessbridge-pi[cli]'
```

Other provider commands are installed independently. Add the distributions you use:

```bash
pip install 'harnessbridge-codex[cli]' 'harnessbridge-opencode[cli]' \
  'harnessbridge-copilot[cli]' 'harnessbridge-custom[cli]'
```

The CLI mounts provider commands and options only when the extension's optional CLI integration is installed. Provider packages can also be used without the CLI when only the Python API is needed.

Optional rich terminal output:

```bash
pip install "harnessbridge[rich]"
```

Development from this repository:

```bash
git clone https://github.com/holgern/harnessbridge.git
cd harnessbridge
python -m pip install -e ".[dev,rich]" \
  -e ../harnessbridge-cli \
  -e "../harnessbridge-pi[cli]" \
  -e "../harnessbridge-codex[cli]" \
  -e "../harnessbridge-opencode[cli]" \
  -e "../harnessbridge-copilot[cli]" \
  -e "../harnessbridge-custom[cli]"
pytest -q
```

## Quick start: Python

This example requires the `harnessbridge-pi` extension in addition to the core package.

```python
from harnessbridge import HarnessClient, RunStatus

client = HarnessClient(harness="pi", cwd=".", session_mode="harnessbridge")
result = client.run("Run tests and fix the first failure.", timeout=300)

if result.status is RunStatus.SUCCEEDED:
    print(result.best_text)
else:
    print(result.summary_line)
    print(result.best_text)
```

## Orchestrator-facing spec flow

```python
from harnessbridge import HarnessClient, HarnessRunSpec

spec = HarnessRunSpec(
    harness="pi",
    profile="readonly",
    provider="openai",
    thinking="high",
    allow_tools=False,
    allow_extensions=False,
    cwd=".",
    timeout=600,
    session_mode="harnessbridge",
    metadata={
        "orchestrator": "agentroom",
        "room_id": "qa",
        "participant_id": "expert",
        "turn_index": 2,
    },
)

result = HarnessClient.run_spec(spec, "Answer the next room turn.")
print(result.metadata)
print(result.best_text)
```

## Preview without executing

```python
preview = client.preview("Fix tests", provider_options={"provider": "openai"})
print(preview.command_display)
print(preview.provider_settings)
```

## Streaming

```python
for item in client.stream("Refactor utils.py and run tests."):
    if item.kind == "stdout":
        print(item.text, end="")
    elif item.kind == "event":
        print(item.event)
    elif item.kind == "result" and item.result is not None:
        print(item.result.summary_line)
```

## Advanced configuration with Runner

```python
from harnessbridge import Runner

runner = Runner(
    harness="codex",
    cwd=".",
    model="gpt-5.1-codex",
    timeout=600,
    disable_extensions=True,
    provider_options={
        "sandbox": "workspace-write",
        "add_dirs": ("../shared",),
        "config_overrides": {"sandbox_policy.network_access": "enabled"},
    },
)

result = runner.run("Fix failing tests.")
result.raise_for_status()
```

Provider-specific Python options are passed through `provider_options` and validated by the selected extension. Their names belong to that extension. Provider-specific CLI flags remain on each extension's CLI command. Provider-prefixed Python keyword arguments are not part of the core API.

## CLI

```bash
hbridge
hbridge shell
hbridge thread new test
hbridge thread prompt "Hello"
hbridge doctor
hbridge harnesses

hbridge # on a TTY
pi set write-root .
pi set provider openai
pi set thinking high
pi run "write a cool app"
pi prompt "add feature b"
codex run "add feature c"

hbridge pi run --live "Run tests"
hbridge opencode run --disable-extensions "Fix tests"
hbridge code run --sandbox workspace-write "Fix tests"
hbridge codex run --sandbox workspace-write "Fix tests"
hbridge copilot run --permission-preset allow-all-tools "Fix tests"

hbridge pi install npm:@thesethrose/pi-zai-provider
hbridge pi interactive /login
hbridge pi interactive "Read package.json" "What dependencies do we have?"
hbridge pi list-models gpt

hbridge prompts add coverage \
  --description "Increase unit test coverage" \
  --argument-hint "<count>" \
  --body 'Increase coverage by adding $1 tests.'
hbridge prompts list
hbridge pi run "/coverage" --arg 1

hbridge pi run --dry-run --provider openai --thinking high "Fix tests"
hbridge config show
hbridge config example
```

Bare `hbridge` opens the interactive shell on a TTY. In non-interactive
contexts it prints help and exits with a clear TTY requirement instead of
hanging.

## Examples

Dry-run the exact provider command and environment without launching an agent:

```bash
hbridge pi run --dry-run --provider openai --thinking high --tool shell --output json "Fix tests"
```

> **Security note:** Dry-run output can include resolved environment values and provider settings. Redact secrets before sharing logs.

Continue supervised one-shot work with a thread file:

```bash
hbridge pi run "Inspect the failing tests" --thread .hbridge/threads/fix-tests.md
hbridge pi run "Now patch the smallest issue" --thread .hbridge/threads/fix-tests.md
```

`--thread` is harnessbridge-managed prompt context. It is separate from
provider-native sessions such as Pi `--session-dir`, `--continue`, or `--resume`.

> **Security note:** Thread files contain prompts, model outputs, command output summaries, and potentially sensitive repository details. Do not commit them unless they are intentionally shareable.

Create and reuse a named harnessbridge thread from the registry:

```bash
hbridge thread new test --harness opencode --model opencode-go/deepseek-v4-flash
hbridge thread prompt "Hello this is a test."
hbridge thread prompt "what did I ask before?"
hbridge shell
```

Named thread state lives under `~/.harnessbridge/threads/<thread-id>/` with a
`thread.md` conversation file plus `state.json` metadata. The active named
thread affects `hbridge thread ...` and `hbridge shell`, but it does **not**
change one-shot provider commands such as `hbridge pi run "hi"` unless you pass
an explicit `--thread PATH`.

Reusable slash prompts live in `~/.harnessbridge/prompts` or
`./.harnessbridge/prompts`. The legacy `prompts/` directory and
`hbridge prompts ...` remain available as compatibility aliases.

```bash
hbridge prompts add coverage \
  --description "Increase unit test coverage" \
  --argument-hint "<count>" \
  --body 'Increase coverage by adding $1 tests.'

hbridge prompts list
hbridge prompts show coverage
hbridge prompts test coverage 1
hbridge pi run --dry-run "/coverage" --arg 1
```

Install a Pi package or extension through the native Pi package manager:

```bash
hbridge pi install npm:@thesethrose/pi-zai-provider
hbridge pi interactive /login zai
hbridge pi list-models glm
```

> **Security note:** Third-party Pi packages can execute code. Review package source before installing.

Reusable slash prompts live in `~/.harnessbridge/prompts` or
`./.harnessbridge/prompts`. The legacy `prompts/` directory and
`hbridge prompts ...` remain available as compatibility aliases.

```bash
hbridge prompts add coverage \
  --description "Increase unit test coverage" \
  --argument-hint "<count>" \
  --body 'Increase coverage by adding $1 tests.'

hbridge prompts list
hbridge prompts show coverage
hbridge prompts test coverage 1
hbridge pi run --dry-run "/coverage" --arg 1
```

Run with live progress, automatic usage parsing, and replayable artifacts:

```bash
hbridge pi run \
  --present-live \
  --collect-events \
  --artifact-dir .hbridge/demo \
  --result-file .hbridge/demo/result.json \
  --save-final-message .hbridge/demo/final.md \
  "Run tests and fix the first failure."
```

Use the typed Python API:

```python
from harnessbridge import HarnessClient

client = HarnessClient(harness="pi", cwd=".", session_mode="harnessbridge")
result = client.run("Run tests and fix the first failure.", timeout=600)
result.raise_for_status()
print(result.best_text)
```

See [`examples/`](examples/) and [`docs/examples/`](docs/examples/index.rst) for
provider-specific CLI examples, streaming, result serialization, benchmark matrices,
sessions, and config tracing.

## Configuration

`harnessbridge` loads a config root with `config.toml` plus optional
`profiles/<name>.toml` files.

Discovery order:

1. `--config-file` (explicit `config.toml` path)
2. `HARNESSBRIDGE_HOME/config.toml`
3. `./.harnessbridge/config.toml`
4. `~/.harnessbridge/config.toml`

`config.toml` selects the default harness and the default profile per harness.
Run-affecting settings live in `profiles/*.toml`. The global home defaults to
`~/.harnessbridge` and can be overridden with `HARNESSBRIDGE_HOME`.

Example:

```toml
# config.toml
default_harness = "pi"

[session_ledger]
store_prompts = false

[default_profile]
pi = "readonly"
opencode = "readonly"
copilot = "readonly"
code = "review"
codex = "review"

# profiles/readonly.toml
[harness.pi]
model = "openai/gpt-5.1"
provider = "openai"
thinking = "high"
session_mode = "harnessbridge"
disable_extensions = true
timeout = 300

# profiles/review.toml
[harness.code]
model = "gpt-5.1-codex"
sandbox = "workspace-write"
add_dirs = ["../shared"]

# profiles/review.toml
[harness.codex]
model = "gpt-5.1-codex"
sandbox = "workspace-write"
add_dirs = ["../shared"]

# profiles/readonly.toml
[harness.opencode]
model = "github-copilot/gpt-5-mini"
auto_title = true
title_prefix = "hb"

[harness.copilot]
permission_preset = "allow-all-tools"
add_dirs = ["../shared"]
```

## Public API stability

Stable imports for application code:

```python
from harnessbridge import (
    __version__,
    BenchmarkMatrix,
    AccessPolicy,
    CapturePolicy,
    CodingWindow,
    ExtensionPolicy,
    HarnessCapabilities,
    HarnessRunSpec,
    OrchestrationCategory,
    OrchestrationEvent,
    OrchestratorContext,
    CaptureStrategy,
    HarnessClient,
    NativeLaunchRequest,
    HarnessbridgeSessionRef,
    HarnessError,
    HarnessNotInstalledError,
    InvalidPromptError,
    AssistantFrame,
    CompletionMode,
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
    TokenCost,
    TokenUsage,
    ToolPolicy,
    UnsupportedCapabilityError,
    UnsupportedHarnessError,
    WindowResult,
    build_preview,
    prepare_run,
    result_from_dict,
    runtime_kwargs_from_spec,
    run_once,
    run_stream,
    validate_spec,
    ValidationIssue,
    SpecValidationResult,
)
```

Avoid importing from `harnessbridge.runtime._internal_*`.

## Error handling

```python
from harnessbridge import HarnessError

try:
    result = client.run("Fix tests")
    result.raise_for_status()
except HarnessError as exc:
    print(exc)
```

## Serialization

```python
from harnessbridge import result_from_dict

payload = result.to_dict()
restored = result_from_dict(payload)
```

## Security note

`--dry-run`, `preview`, and result artifacts can include resolved environment
values and provider settings. Redact secrets before sharing logs.

## License

Apache-2.0.

## Links

- Docs: https://holgern.github.io/harnessbridge/
- Changelog: https://github.com/holgern/harnessbridge/releases
- Issues: https://github.com/holgern/harnessbridge/issues
