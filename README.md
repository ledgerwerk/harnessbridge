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
# Provider run commands
hbridge opencode run "Create hello world"
hbridge pi run --live "Run tests"
hbridge codex run --output json "Fix tests"

# Provider-specific short options plus generic run options
hbridge pi run --provider openai --artifact-dir .artifacts --collect-usage --live "Run tests"
hbridge opencode run --disable-autocompact --result-file result.json "Refactor module"
hbridge copilot run --permission-preset allow-all-tools --read-root ../shared "Fix tests"
hbridge codex run --session-mode transient --markdown-report report.md "Quick check"

# Provider dry-run (no subprocess launch)
hbridge opencode run --dry-run --model github-copilot/gpt-5-mini "Fix tests"
hbridge pi run --dry-run --provider openai --thinking high "Fix tests"
hbridge codex run --dry-run --ephemeral "Fix tests"
hbridge copilot run --dry-run --permission-preset allow-all-tools "Fix tests"

# Preview, diagnose, configure
hbridge preview run --harness codex "Fix tests"
hbridge doctor
hbridge config show
hbridge config example

# Session management
hbridge opencode sessions list
hbridge copilot sessions list
```

`--dry-run` output includes the resolved command and full environment maps
(harness/provider/runtime sources, overlay, and effective child environment). It
may include secrets; review before sharing.

## Configuration

Prefer config for stable provider defaults. Create a config file:

```bash
hbridge config init
```

Example config with harness-scoped runtime/provider settings:

```toml
default_harness = "opencode"

[harness.opencode]
model = "github-copilot/gpt-5-mini"
timeout = 300
auto_title = true
title_prefix = "rtd"
disable_autocompact = true

[harness.copilot]
permission_preset = "allow-all-tools"
add_dirs = ["../shared"]

[harness.pi]
provider = "openai"
tools = ["shell", "web"]
```

Run `hbridge config example` to see all available options.
