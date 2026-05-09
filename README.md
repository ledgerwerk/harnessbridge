# harnessbridge

Run, resume, observe, compare, and clean up coding harness sessions through one typed Python API.

## Install

```bash
pip install harnessbridge
```

## Quick start

```python
from harnessbridge import HarnessClient

client = HarnessClient(harness="opencode", cwd=".", session_mode="transient")
result = client.run("Create a hello-world CLI and run its tests.", timeout=300)

print(result.status)
print(result.best_text)
print(result.usage)
```

## CLI

```bash
# Run a one-shot prompt with any harness
hbridge run --harness opencode "Create hello world"
hbridge run --harness pi --live "Run tests"
hbridge run --harness codex --output json "Fix tests"

# Provider shortcuts with short options
hbridge opencode run --disable-autocompact "Refactor module"
hbridge copilot run --permission-preset allow-all-tools "Fix tests"
hbridge pi run --provider openai --live "Run tests"
hbridge codex run --session-mode transient "Quick check"

# Preview, diagnose, configure
hbridge preview run --harness codex "Fix tests"
hbridge doctor
hbridge config show
hbridge config example

# Session management
hbridge opencode sessions list
hbridge copilot sessions list
```

## Configuration

Prefer config for stable provider defaults. Create a config file:

```bash
hbridge config init
```

Example config with provider sections:

```toml
harness = "opencode"
model = "github-copilot/gpt-5-mini"
timeout = 300
session_mode = "transient"

[opencode]
auto_title = true
title_prefix = "rtd"
disable_autocompact = true

[copilot]
permission_preset = "allow-all-tools"
add_dirs = ["../shared"]

[pi]
provider = "openai"
tools = ["shell", "web"]
```

Run `hbridge config example` to see all available options.
