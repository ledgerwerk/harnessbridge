Provider plugins and adapters
==============================

New provider packages should register through the ``harnessbridge.providers``
entry-point group. Each entry point must return a ``ProviderPlugin`` from ``harnessbridge.plugins.contracts``.

.. code-block:: toml

   [project.entry-points."harnessbridge.providers"]
   my-provider = "my_package.plugin:get_plugin"

A minimal plugin factory looks like:

.. code-block:: python

   from harnessbridge.plugins.contracts import PLUGIN_API_VERSION, ProviderPlugin
   from my_package.harness import MyHarness

   def get_plugin() -> ProviderPlugin:
       return ProviderPlugin(
           api_version=PLUGIN_API_VERSION,
           name="my-provider",
           harness_factory=MyHarness,
       )

The core also reads the legacy ``harnessbridge.adapters`` entry-point group
for existing harness adapters. Use ``harnessbridge.providers`` for new
extensions so they can own provider configuration, sessions, events, and
lifecycle hooks.

CLI extensions
--------------

Provider packages may register CLI commands through the separate
``harnessbridge.cli`` entry-point group. Keep this integration optional when
possible. The CLI distribution does not depend on provider packages, and only
installed extensions contribute their commands and flags.

Provider option ownership
-------------------------

Python callers use the generic ``provider_options`` mapping on runtime APIs or
:class:`harnessbridge.requests.HarnessRunSpec`. The selected extension validates
and consumes its own option keys. Do not add provider-name-prefixed keyword
arguments to core APIs.

.. code-block:: python

   from harnessbridge import HarnessClient

   client = HarnessClient(harness="my-provider")
   result = client.run("Inspect the project", provider_options={"mode": "safe"})

Implement option validation in the provider's configuration hooks. Keep CLI
flag names, configuration keys, command construction, and provider-specific
event/session behavior in the extension that owns them.

Declarative custom harnesses
----------------------------

The built-in custom provider reads settings from a selected profile file. For
example, set the default profile in ``config.toml`` and define the command in
``profiles/local.toml``:

.. code-block:: toml

   # config.toml
   [default_profile]
   custom = "local"

   # profiles/local.toml
   [harness.custom]
   profile = "local-agent"

   [harness.custom.profiles.local-agent]
   command = "my-agent"
   args = ["run", "--safe"]
   prompt_arg = "--prompt"
   model_arg = "--model"

The custom provider builds an argv list and never invokes a shell. Python
callers may select a configured custom profile with
``provider_options={"profile": "local-agent"}``.

Capabilities and structured output
----------------------------------

Providers report structured-output, session, completion, and usage support
through :class:`harnessbridge.HarnessCapabilities` and their plugin hooks.
Keep raw provider event parsing and normalization in the owning extension.

Testing
-------

Provider packages should test entry-point discovery, option validation and
command construction, and provider-specific event/session behavior. Generic
plugin contracts belong in the core integration tests.
