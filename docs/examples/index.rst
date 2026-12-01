Examples
========

The initial release includes examples that use only the provider-neutral
``harnessbridge`` core. The provider and CLI examples retained in the repository
are future extension reference material, not part of the core-only getting-started
path.

Core-only examples
------------------

These scripts run with only the core distribution installed:

.. code-block:: console

   python -m pip install harnessbridge
   python examples/core/core_smoke.py
   python examples/core/request_model.py

``core_smoke.py`` checks runtime/metadata version equality and confirms that
provider discovery is empty in a clean core-only environment.

``request_model.py`` constructs and serializes the public ``RunRequest`` model
without loading a provider.

Future extension examples
-------------------------

The following repository materials require separately released CLI/provider
packages and, for real execution, their external harness executables and
credentials:

- ``examples/python/``: provider-backed runs, streaming, previews, sessions,
  benchmark matrices, and provider orchestration;
- ``examples/config/``: provider-specific configuration samples;
- ``examples/prompts/``: prompt files consumed by the separately released CLI.

These are retained as reference material for extension development. They are
not commands that work after installing only ``harnessbridge``. Provider-owned
repositories will own their detailed operational examples.
