# harnessbridge examples

This directory contains executable examples that demonstrate harnessbridge as a typed,
inspectable, automation-friendly runtime layer over Pi, Codex, OpenCode, and Copilot.

Three points to take away:

1. The same Python API returns the same `RunResult` shape across all harnesses.
2. `--dry-run`, `preview`, config tracing, and artifacts expose the resolved command,
   environment, prompts, and result metadata without launching any agent.
3. The runtime adds process supervision, structured events, capture limits, transcripts,
   sessions, best-effort usage parsing, result serialization, and replayable artifacts over raw
   subprocess calls.

See [`docs/examples/`](../docs/examples/index.rst) for the full annotated reference.

---

## Three-minute CLI demo

### 1. Confirm harnessbridge can see local tools and config

```bash
hbridge doctor
hbridge harnesses
```

### 2. Inspect the exact command and environment without launching Pi

```bash
hbridge pi run \
  --dry-run \
  --provider openai \
  --thinking high \
  --tool shell \
  --disable-extensions \
  --output json \
  "Inspect this repository and propose the smallest test-first improvement."
```

> **Security note:** Dry-run output can include resolved environment values and provider settings. Redact secrets before sharing logs.

### 3. Run with live progress, automatic usage parsing, and replayable artifacts

```bash
mkdir -p .hbridge/demo

hbridge pi run \
  --provider openai \
  --thinking high \
  --tool shell \
  --present-live \
  --collect-events \
  --artifact-dir .hbridge/demo \
  --result-file .hbridge/demo/result.json \
  --save-final-message .hbridge/demo/final.md \
  --markdown-report .hbridge/demo/report.md \
  --transcript-dir .hbridge/demo/transcripts \
  "Run the test suite. If one test fails, fix only the first failure."
```

Why this demo works:

- `doctor` / `harnesses` — setup diagnostics
- `--dry-run` — safe introspection before spending tokens
- `--provider` / `--thinking` / `--tool` — provider-specific controls
- `--disable-extensions` — global safety switch
- `--present-live` + artifact flags — live progress and replayable evidence

---

## Directory layout

```text
  examples/
    README.md               ← you are here
    python/
    basic_run.py          ← HarnessClient: typed result, status, usage, best_text
    stream_events.py      ← Runner.stream(): drive a custom log/dashboard
    preview_command.py    ← client.preview(): dry-run from Python
    benchmark_matrix.py   ← BenchmarkMatrix: compare harnesses with one contract
    two_pi_debate.py      ← experimental two-role Pi debate with markdown output
    coding_window.py      ← CodingWindow: bounded multi-step work
  config/
    config.toml           ← default harness + default profile mapping
    profiles/
      readonly.toml       ← shared Pi/OpenCode/Copilot defaults
      review.toml         ← Codex-focused review defaults
      local.toml          ← custom harness profile example
  prompts/
    coverage.md          ← reusable slash prompt with argument hint
  commands/
    review.md             ← slash command: review selected files
    fix-tests.md          ← slash command: run tests and fix the first failure
```

---

## Python API quick start

```python
from harnessbridge import HarnessClient

client = HarnessClient(harness="pi", cwd=".", session_mode="harnessbridge")
result = client.run("Run tests and fix the first failure.", timeout=600)
result.raise_for_status()
print(result.best_text)
```

See `python/basic_run.py` for the full example with error handling and usage reporting.

---

## Experimental multi-model debate

`python/two_pi_debate.py` shows a thin orchestration example built on top of the
existing public API. It is deliberately **not** part of the stable runtime API
contract.

```bash
python examples/python/two_pi_debate.py \
  --topic "Should harnessbridge add a multi-model debate workflow?" \
  --model-positive openai/gpt-5.1 \
  --model-negative anthropic/claude-3-7-sonnet \
  --rounds 2 \
  --timeout 300 \
  --out .hbridge/debate.md
```

You can also load per-role harnessbridge config with
`--profile-positive` and `--profile-negative`.

Operational notes:

- safe defaults keep extensions disabled and Pi tools off unless `--allow-tools`
- `session_mode=harnessbridge` keeps Pi in harnessbridge-owned mode by default
- `--dry-run` uses `HarnessClient.preview()` instead of launching Pi
- usage and cost grow with each extra turn

---

## Provider-specific CLI examples

### Pi — provider, reasoning level, tool selection, structured output by default

```bash
hbridge pi run \
  --provider openai \
  --thinking high \
  --tool shell \
  "Review tests and propose the smallest safe fix."
```

### Codex — sandbox, profile, extra workspace roots, config overrides

```bash
hbridge codex run \
  --profile review \
  --sandbox workspace-write \
  --codex-profile default \
  --add-dir ../shared \
  --config-override sandbox_policy.network_access=enabled \
  "Fix failing tests without editing unrelated files."
```

### OpenCode — session title and plugin/extension controls

```bash
hbridge opencode run \
  --auto-title \
  --title-prefix hb-demo \
  --disable-extensions \
  --disable-default-plugins \
  "Refactor parser.py and update focused tests."
```

### Copilot — permissions and URL/tool allow/deny controls

```bash
hbridge copilot run \
  --permission-preset allow-all-tools \
  --allow-tool shell \
  --deny-tool browser \
  --allow-url github.com \
  "Update README examples and run formatting."
```

---

## Configuration

`config/config.toml` selects the default harness and per-harness default profiles.
Run-affecting defaults live in `config/profiles/*.toml`.

```bash
hbridge config show
hbridge config trace
hbridge config why model
hbridge config profiles
hbridge config doctor
```

---

## Slash prompts

```bash
hbridge prompts list
hbridge prompts show coverage
hbridge prompts test coverage 1
hbridge pi run "/coverage" --arg 1

# Legacy compatibility alias
hbridge commands expand "/review harnessbridge/client.py harnessbridge/models.py"
```
