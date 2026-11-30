# harnessbridge

`harnessbridge` is the provider-neutral Python runtime for running coding-agent
harnesses. It builds provider commands, supervises processes, captures output and
events, and returns typed results. It does not bundle provider implementations
or the terminal host.

## Package ownership

| Distribution             | Responsibility                                                                    |
| ------------------------ | --------------------------------------------------------------------------------- |
| `harnessbridge`          | Core runtime, Python API, configuration, plugin contracts, and provider discovery |
| `harnessbridge-cli`      | Provider-agnostic `hbridge` terminal host                                         |
| `harnessbridge-pi`       | Pi provider extension                                                             |
| `harnessbridge-codex`    | Codex and Code provider extensions                                                |
| `harnessbridge-opencode` | OpenCode provider extension                                                       |
| `harnessbridge-copilot`  | GitHub Copilot provider extension                                                 |
| `harnessbridge-custom`   | Configurable custom-command provider extension                                    |

The core works without any provider installed. Install only the extensions you
need. Provider-specific settings and CLI options belong to their extensions.

## Installation

The Python API and CLI host are separate. To use a provider through Python only,
install the core and the provider, without a CLI extra:

```bash
python -m pip install harnessbridge harnessbridge-pi
```

To install the generic CLI with Pi commands, install the CLI host and the
provider's `[cli]` extra:

```bash
python -m pip install harnessbridge-cli 'harnessbridge-pi[cli]'
hbridge pi run "Run the tests and report failures"
```

Install several providers together by listing each provider's `[cli]` extra:

```bash
python -m pip install harnessbridge-cli \
  'harnessbridge-pi[cli]' \
  'harnessbridge-codex[cli]' \
  'harnessbridge-opencode[cli]' \
  'harnessbridge-copilot[cli]' \
  'harnessbridge-custom[cli]'
```

The Codex extension also exposes the `code` harness. Provider packages without
the `[cli]` extra remain usable through the Python API, but do not install that
provider's CLI command integration.

## Extension discovery

Installed extensions register entry points in `harnessbridge.providers`. The
CLI host discovers provider CLI integrations through `harnessbridge.cli` and
provides the `hbridge` console command. Discovery is lazy: the core does not
import provider implementation packages, and a missing or broken extension
does not prevent provider-neutral core imports. The host exposes commands only
for installed extensions.

## Python API

This example requires the Pi extension to be installed:

```python
from harnessbridge import HarnessClient

client = HarnessClient(harness="pi", cwd=".")
result = client.run("Run the tests and fix the first failure.", timeout=300)
result.raise_for_status()
print(result.final_message or result.stdout)
```

For command previews, streaming, result serialization, and the rest of the
public runtime contract, see the [documentation](docs/index.rst) and
[examples](examples/).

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

## Python and version policy

The core supports Python 3.10 and newer. CI covers Python 3.10, 3.11, 3.12, and
3.13.

Build versions come from Git/SCM through Hatch VCS. Release tags use the
`vMAJOR.MINOR.PATCH` form. The generated `harnessbridge/_version.py` is included
in built packages but is not committed. An unbuilt source checkout without SCM
version data reports `0.0.0+unknown`; that fallback is not a release version.
Release artifacts must be built from a full Git checkout with the relevant tags
available.

## Development and tests

Install the core's development tools, with documentation dependencies available
as a separate extra:

```bash
python -m pip install -e ".[dev,docs]"
```

The deterministic core suite does not launch provider executables or require
credentials:

```bash
python -m pytest -q -m core
python -m ruff check --no-fix .
python -m ruff format --check .
python -m mypy harnessbridge
python -m sphinx -W -b html docs build/docs
```

The `integration` tests require the complete seven-repository workspace. From a
clean, tagged workspace, run the authoritative cross-package gates with:

```bash
python scripts/release_check.py
```

That checker runs core and extension tests, quality gates, builds and inspects
all seven distributions, tests wheel installs in clean environments, and checks
provider isolation and synchronized versions. Tests that require real provider
executables, credentials, or network access are separate opt-in checks and are
not part of normal core CI.

For local development against sibling checkouts, place all seven repositories
next to one another as described in [the release guide](docs/release.rst). If
their development versions do not satisfy published dependency constraints,
install the core and third-party CLI dependencies first, then install the
sibling packages without resolving their external package dependencies:

```bash
python -m pip install -e ".[dev,docs]" click typer "prompt-toolkit>=3.0.52"
python -m pip install --no-deps \
  -e ../harnessbridge-cli \
  -e ../harnessbridge-pi \
  -e ../harnessbridge-codex \
  -e ../harnessbridge-opencode \
  -e ../harnessbridge-copilot \
  -e ../harnessbridge-custom
```

## Releases

The first split release uses one synchronized version across all seven
distributions. Publish in dependency order: core, CLI host, then provider
extensions. See [the release guide](docs/release.rst) for tag, workspace,
artifact, and publication gates.

## License

Apache-2.0. See [LICENSE](LICENSE).
