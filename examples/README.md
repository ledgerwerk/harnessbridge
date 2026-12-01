# HarnessBridge examples

The 0.1.0 release starts with the provider-neutral `harnessbridge` core. The
executable examples under `core/` require only that distribution. The existing
provider and CLI examples are retained as future extension reference material.

## Core-only examples

Install the core distribution, then run these examples from the repository root:

```bash
python -m pip install harnessbridge
python examples/core/core_smoke.py
python examples/core/request_model.py
```

`core_smoke.py` checks the installed version and verifies that provider discovery
is empty in a clean core-only environment. `request_model.py` builds and
serializes the public `RunRequest` model without loading a provider.

## Future extension reference material

These directories are not part of the core-only getting-started path and require
separately released CLI/provider distributions for their runtime behavior:

- `python/`: provider-backed runs, previews, streaming, sessions, and workflows.
- `config/`: provider-specific configuration samples.
- `prompts/`: Markdown prompts consumed by the separately released CLI.

Real runs also require the relevant external harness executable and credentials.

## Directory layout

```text
examples/
  README.md
  core/
    core_smoke.py       # core-only package and provider-discovery check
    request_model.py    # public request construction and JSON serialization
  python/               # future provider and CLI reference examples
    basic_run.py
    benchmark_matrix.py
    coding_window.py
    preview_command.py
    stream_events.py
    two_pi_debate.py
  config/                # future provider configuration references
    config.toml
    profiles/
      local.toml
      readonly.toml
      review.toml
  prompts/               # future CLI prompt references
    coverage.md
    fix-tests.md
    review.md
```

See [`docs/examples/`](../docs/examples/index.rst) for the core-only examples and
scope notes.
