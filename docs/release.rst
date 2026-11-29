Split release process
=====================

``harnessbridge`` is released as seven distributions: the core runtime,
``harnessbridge-cli``, and the Pi, Codex, OpenCode, Copilot, and Custom
provider extensions. A split release is blocked until every local gate passes
for the same source workspace.

Required workspace gate
-----------------------

Run the release checker from the core repository root after all six sibling
repositories are available in the parent directory:

.. code-block:: console

   python scripts/release_check.py

The checker is fail-fast. It labels each gate with its distribution, stops on a
missing tool or nonzero result, and does not treat skipped checks as passing.
It gates:

* core-only tests, workspace integration tests, and tests in each sibling
  distribution;
* Ruff lint and formatting checks for all seven distributions, mypy for core,
  and a Sphinx HTML build with warnings treated as errors;
* wheel and source distribution builds for every package, followed by
  ``twine check`` on every artifact;
* wheel and sdist contents, provider and CLI entry points, ``py.typed``, and
  synchronized wheel metadata versions;
* the clean-virtual-environment wheel install matrix, including core-only,
  generic CLI, each provider independently, all providers together, provider
  flag isolation, and a deliberately broken provider plugin;
* clean Python 3.10 through 3.13 environments each install all seven built wheels,
  verify runtime and metadata version parity, and run JSON dry-runs for every
  provider. A missing interpreter blocks the matrix.

The checker expects the test and release tools to be installed in the active
Python environment. It does not install tools, publish packages, create a tag,
or contact PyPI. A missing sibling repository or unavailable local tool is a
failed gate, not a skipped success.

Release policy
--------------

The first split release uses one synchronized version across all seven
distributions. Provider extensions declare bounded dependencies on the core
runtime. Provider settings and command flags belong to their respective
extensions. Public Python callers use the generic ``provider_options`` mapping
rather than provider-prefixed core keyword arguments.

Human release actions
---------------------

A passing local checker is necessary but does not authorize publication. Before
release, a maintainer must still:

* review the changelog, artifacts, and release notes;
* check package-name availability and credentials using the release account;
* create and verify the release tag;
* publish the distributions in dependency order;
* install the published distributions in a clean environment and verify the
  uploaded files and provider commands;
* verify provider executables and authentication with ``hbridge doctor`` in
  the target release environment.

These actions are external or human-operated gates. They remain pending until
someone performs them and records the evidence. Do not infer their success from
``scripts/release_check.py``.
