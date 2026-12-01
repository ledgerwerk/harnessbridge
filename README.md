# harnessbridge

`harnessbridge` is the provider-neutral Python runtime and extension contract. It
supervises processes, captures output and events, and returns typed results. It
does not bundle coding-harness adapters or the `hbridge` terminal application.

## Package ownership

| Distribution             | Role                                                                         | Initial release status        |
| ------------------------ | ---------------------------------------------------------------------------- | ----------------------------- |
| `harnessbridge`          | Core runtime, Python API, configuration, plugin contract, provider discovery | Initial release target, 0.1.0 |
| `harnessbridge-cli`      | Provider-neutral `hbridge` terminal host                                     | Planned independent release   |
| `harnessbridge-pi`       | Pi provider extension                                                        | Planned independent release   |
| `harnessbridge-codex`    | Codex and Code provider extensions                                           | Planned independent release   |
| `harnessbridge-opencode` | OpenCode provider extension                                                  | Planned independent release   |
| `harnessbridge-copilot`  | GitHub Copilot provider extension                                            | Planned independent release   |
| `harnessbridge-custom`   | Custom-command provider extension                                            | Planned independent release   |

The provider-neutral core can be installed and used without any provider. A
compatible extension is required only to execute a real coding harness.
Provider-specific settings and CLI options belong to their extensions.

## Installation

The initial release installs only the provider-neutral core:

```bash
python -m pip install harnessbridge
```

This provides the Python API, configuration and plugin contracts, and provider
discovery. It does not install a provider implementation, external coding
harness, or the `hbridge` CLI. Installing `harnessbridge` alone does not run a
real coding harness.

To execute a real coding harness, install a compatible HarnessBridge provider
extension and its external executable/runtime, then configure the credentials
and settings required by that provider. Provider and CLI packages are planned
as independent releases. Provider-specific options and CLI behavior belong to
their owning extensions.

## Extension discovery

Installed extensions register entry points in `harnessbridge.providers`. The
CLI host discovers provider CLI integrations through `harnessbridge.cli` and
provides the `hbridge` console command. Discovery is lazy: the core does not
import provider implementation packages, and a missing or broken extension
does not prevent provider-neutral core imports. The host exposes commands only
for installed extensions.

## Python API

The core API can be imported and used to construct requests with no provider
installed:

```python
from harnessbridge import RunRequest

request = RunRequest(prompt="Review this repository.")
print(request.prompt)
```

Provider execution example. This requires the separately released Pi extension and
is not part of the core-only install:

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

## Core development and tests

Install the core development and documentation tools:

```bash
python -m pip install -e ".[dev,docs]"
```

The core suite does not require extension repositories, provider executables, or
credentials:

```bash
python -m pytest -q -m core
python -m ruff check --no-fix .
python -m ruff format --check .
python -m mypy harnessbridge
python -m sphinx -W -b html docs build/docs
```

The authoritative first-release gate uses
`python scripts/release_check.py --scope core`. It requires a clean,
full-history checkout at the `v0.1.0` tag and Python 3.10 through 3.13. It builds
and inspects only the core distribution.

Workspace compatibility is a separate optional gate. It needs the extension
checkouts and validates them against declared compatibility ranges, not a
synchronized version number:

```bash
python scripts/release_check.py --scope workspace
```

See [the release guide](docs/release.rst) for workspace setup and operational
release requirements.

## Releases

The initial public release targets the provider-neutral `harnessbridge` core at
version 0.1.0. The CLI host and provider extensions are planned as independent
releases, and their repositories are not required to release or certify the
core. See [the release guide](docs/release.rst) for the core and workspace
release lanes.

## License

Apache-2.0. See [LICENSE](LICENSE).
