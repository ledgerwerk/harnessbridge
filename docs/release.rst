HarnessBridge 0.1.0 core release
=================================

The initial release targets the provider-neutral ``harnessbridge`` core. The
``harnessbridge-cli`` host and provider extensions are planned as independent
releases. The core release lane does not require their repositories.

Package status
--------------

* ``harnessbridge``: Core runtime, Python API, and extension contract. Initial release target: 0.1.0.
* ``harnessbridge-cli``: ``hbridge`` terminal host. Planned independent release.
* ``harnessbridge-pi``: Pi provider extension. Planned independent release.
* ``harnessbridge-codex``: Codex and Code extensions. Planned independent release.
* ``harnessbridge-opencode``: OpenCode extension. Planned independent release.
* ``harnessbridge-copilot``: Copilot extension. Planned independent release.
* ``harnessbridge-custom``: Custom-command extension. Planned independent release.

Core release lane
-----------------

The authoritative first-release gate is:

.. code-block:: console

   python scripts/release_check.py --scope core

This scope operates on the core repository only. It does not resolve or inspect
sibling directories. It checks a clean, full-history Git worktree at ``v0.1.0``,
runs core-marked tests and quality checks, builds the core wheel and source
distribution, runs Twine and artifact checks, and installs the core wheel in
clean environments. It verifies the installed API, empty provider discovery,
absence of CLI/provider implementation packages and terminal dependencies, and
runtime/generated/metadata version equality. CI runs clean-wheel smoke checks
on Python 3.10, 3.11, 3.12, and 3.13.

The first release is intentionally not a seven-distribution release. The core
wheel must not contain a provider implementation or the ``hbridge`` CLI. The
release workflow builds and publishes only ``harnessbridge``. It uses full Git
history and trusted publishing. Tag creation, publishing credentials, and
post-upload checks remain maintainer-controlled release actions.

Workspace compatibility lane
----------------------------

Cross-package checks remain available separately:

.. code-block:: console

   python scripts/release_check.py --scope workspace

The workspace lane requires the six extension repositories alongside the core.
It checks package tests, provider compatibility, entry points, built artifacts,
and clean-wheel combinations. It validates declared dependency compatibility
ranges. It does not require all distributions to have the same version or tag.

For local workspace testing, install core tooling and the CLI's runtime
dependencies, then install the sibling checkouts without resolving their
published dependencies:

.. code-block:: console

   python -m pip install -e ".[dev,docs]" click typer "prompt-toolkit>=3.0.52"
   python -m pip install --no-deps \
      -e ../harnessbridge-cli \
      -e ../harnessbridge-pi \
      -e ../harnessbridge-codex \
      -e ../harnessbridge-opencode \
      -e ../harnessbridge-copilot \
      -e ../harnessbridge-custom

The GitHub workspace integration workflow uses a separately selected extension
checkout ref and requires ``WORKSPACE_READ_TOKEN`` with read access to the
private extension repositories. This compatibility lane is not a prerequisite
for building or publishing the core.

Version and artifact policy
---------------------------

The core version is derived from Git tags using Hatch VCS. The first core
release is ``v0.1.0`` and must produce wheel and source-distribution metadata at
``0.1.0``. The generated ``harnessbridge/_version.py`` is a build artifact and
must not be maintained as a static source version.

Extension distributions declare compatible core and CLI version ranges. Their
release dates and patch versions are independent; exact version parity is not a
workspace release requirement. Build each distribution from its own full-history
checkout and verify the resulting artifact metadata and dependency constraints.

Operational sign-off
--------------------

Before publication, maintainers must verify the real ``LICENSE`` and
``.gitignore``, inspect the tag and release workflow, confirm the supported
Python CI matrix, and verify protected PyPI trusted-publishing configuration.
The release checker does not create tags, publish packages, or claim remote CI
and credential checks passed.
