Split release process
=====================

The HarnessBridge workspace contains seven independently built distributions:

* ``harnessbridge``: core runtime and Python API;
* ``harnessbridge-cli``: provider-neutral ``hbridge`` host;
* ``harnessbridge-pi``;
* ``harnessbridge-codex`` (Codex and Code providers);
* ``harnessbridge-opencode``;
* ``harnessbridge-copilot``; and
* ``harnessbridge-custom``.

The first split release uses one synchronized version across all seven packages.
The core derives its version from Git tags with Hatch VCS. Generated version
modules are build artifacts, not maintained source. Release artifacts must be
built from real, full-history Git checkouts with tags available. A source
checkout's ``0.0.0+unknown`` fallback is not a publishable version.

Workspace layout and local gate
-------------------------------

Check out the repositories as siblings, using the exact private repositories
configured by the workspace integration workflow:

.. code-block:: text

   workspace/
   ├── harnessbridge/
   ├── harnessbridge-cli/
   ├── harnessbridge-pi/
   ├── harnessbridge-codex/
   ├── harnessbridge-opencode/
   ├── harnessbridge-copilot/
   └── harnessbridge-custom/

For a local workspace, install core tooling and the CLI's third-party runtime
dependencies, then register the six sibling checkouts in the active environment.
The authoritative GitHub workflow performs this setup for release candidates.

.. code-block:: console

   python -m pip install -e ".[dev,docs]" click typer "prompt-toolkit>=3.0.52"
   python -m pip install --no-deps \
      -e ../harnessbridge-cli \
      -e ../harnessbridge-pi \
      -e ../harnessbridge-codex \
      -e ../harnessbridge-opencode \
      -e ../harnessbridge-copilot \
      -e ../harnessbridge-custom
   python scripts/release_check.py

The checker fails on dirty worktrees, missing Git history or tags, unavailable
tools, or any failed gate. It runs core and sibling tests, lint and formatting,
core type checks, documentation builds, all seven wheel and source builds,
artifact and entry-point inspection, synchronized-version checks, and clean
virtual-environment wheel-install and provider-isolation tests. The supported
Python install matrix is 3.10 through 3.13. It does not create tags, publish
packages, or contact PyPI.

GitHub Actions
--------------

``.github/workflows/ci.yml`` runs deterministic core tests and quality gates on
pull requests and pushes, and builds and smoke-tests distributions separately.
It does not require real provider executables or credentials.

``.github/workflows/workspace-integration.yml`` is the authoritative seven-repo
gate. It checks out all seven private repositories at the same release tag, with
full history and tags, then runs ``scripts/release_check.py`` and enumerates the
installed provider and CLI entry points. Configure the repository secret
``WORKSPACE_READ_TOKEN`` with read access to the six private sibling
repositories. The workflow fails before checkout when this secret is absent.

``.github/workflows/release.yml`` builds the core wheel and source distribution
from a tag, verifies that the tag matches the derived version, checks the
artifacts, and publishes the exact build artifact through PyPI trusted
publishing. Configure the protected ``pypi`` environment and PyPI OIDC trusted
publisher. No long-lived PyPI password or token is used. Require the workspace
gate to pass before approving the protected publishing environment.

Publication order
-----------------

Publish the first synchronized release in dependency order:

#. ``harnessbridge`` core;
#. ``harnessbridge-cli``; then
#. provider extensions: Pi, Codex/Code, OpenCode, Copilot, and Custom.

Provider distributions depend on the core runtime; their optional ``[cli]``
integration depends on the CLI host. Use the same release version for each
distribution in the first split. Each repository must build from its own tagged
Git checkout, and the workspace gate must confirm metadata parity before
publication proceeds.

A passing local or CI gate is necessary, not sufficient, for publication. Before
releasing, maintainers must review the changelog and artifacts, confirm package
names and release metadata, coordinate the matching tags, and verify installed
packages and provider commands after upload. Real provider executable,
credential, and network checks remain explicit environment-specific checks.
