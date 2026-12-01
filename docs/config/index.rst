Configuration
=============

HarnessBridge core owns generic TOML loading, configuration precedence, shared
runtime options, and the session ledger settings. The core does not include
providers or the ``hbridge`` CLI. Provider-specific keys, executable
requirements, sessions, and CLI switches are owned by the corresponding
provider extension.

Configuration files
--------------------

The default configuration file is ``~/.harnessbridge/config.toml``. Set
``HARNESSBRIDGE_HOME`` to change the global config root. A project may provide
``.harnessbridge/config.toml``; an explicit config path takes precedence over
both. When multiple files are discovered, later project and explicit layers
override earlier global values.

Profile files are stored under ``profiles/`` in the config root. The optional
``[default_profile]`` table maps harness names to profile names. Harness names
are supplied by installed extensions, not built into the core.

Example root ``config.toml``:

.. code-block:: toml

   default_harness = "example-provider"

   [default_profile]
   example-provider = "review"

   [session_ledger]
   enabled = true
   store_prompts = false

Example ``profiles/review.toml`` with shared runtime settings:

.. code-block:: toml

   [harness.example-provider]
   model = "example-model"
   timeout = 300
   session_mode = "native"
   disable_extensions = true

The ``example-provider`` name is illustrative. A matching provider extension
must be installed to resolve and execute runs for it.

Shared profile settings
-----------------------

The core recognizes common settings under ``[harness.<name>]``:

* ``model``, ``agent_name``, and ``variant`` select runtime behavior when the
  provider supports them.
* ``cwd``, ``done_file``, and ``prompt_template_file`` control run paths and
  prompt preparation.
* ``timeout``, ``poll_interval_seconds``, ``terminate_grace_seconds``,
  ``kill_grace_seconds``, and ``thread_join_timeout_seconds`` control run
  supervision.
* ``capture_strategy``, ``max_stdout_bytes``, ``max_stderr_bytes``, and
  ``max_combined_output_bytes`` control captured output.
* ``collect_events``, ``disable_extensions``, and ``json`` control shared
  runtime behavior where supported.
* ``session_mode`` selects ``harnessbridge``-owned or ``native`` session
  behavior.
* ``env``, ``env_policy``, ``pass_env``, and ``unset_env`` configure the child
  process environment.

An installed provider extension may define additional keys for its own
``[harness.<name>]`` section. Its ``ProviderConfigHooks`` implementation owns
validation and resolution of those keys. Consult that extension's documentation
for its settings; this page does not define provider-specific configuration.

Precedence and validation
-------------------------

Explicit API or CLI values take precedence over the selected profile, which in
turn takes precedence over core defaults. ``default_harness`` is used only when
no harness is selected explicitly. Provider-specific options are validated by
the selected extension; options for another provider are not silently applied.

The core validates the shared configuration schema and delegates provider-owned
settings to the selected extension. Provider extensions should implement
``ProviderConfigHooks`` from ``harnessbridge.plugins.contracts`` and keep their
configuration models and operational details in the extension package. The
extension import contract is documented in ``docs/extending/adapters.rst``.

The optional CLI host may provide commands for initializing, inspecting, or
tracing configuration. Those commands belong to the separate CLI distribution,
not the core package.
