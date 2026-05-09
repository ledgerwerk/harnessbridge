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
hbridge run --harness opencode "Create hello world"
hbridge stream --harness pi "Run tests"
hbridge doctor
hbridge preview --harness codex "Fix tests"
```
