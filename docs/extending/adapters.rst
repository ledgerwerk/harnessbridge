Provider plugins and adapters
==============================

Provider extensions are separate distributions that depend on the provider-neutral
``harnessbridge`` core. Core discovers plugins through the
``harnessbridge.providers`` entry-point group. Each entry point returns a
``ProviderPlugin`` from ``harnessbridge.plugins.contracts``.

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
for existing harness adapters. New extensions should use
``harnessbridge.providers`` so they can provide configuration, sessions,
events, lifecycle, and utility hooks through the plugin contract.

0.1.x extension import contract
--------------------------------

The top-level ``harnessbridge`` exports remain the recommended API for ordinary
application code. First-party provider extensions also use the following core
modules. These module paths are supported for first-party extension packages
throughout the ``0.1.x`` release line:

.. code-block:: text

   harnessbridge
   harnessbridge.adapters
   harnessbridge.adapters.base
   harnessbridge.config
   harnessbridge.config.models
   harnessbridge.config.provider_shared
   harnessbridge.config.resolution
   harnessbridge.config.validation
   harnessbridge.errors
   harnessbridge.model_refs
   harnessbridge.models
   harnessbridge.plugins.contracts
   harnessbridge.rendering.common
   harnessbridge.rendering.json_payloads
   harnessbridge.rendering.live_events
   harnessbridge.requests
   harnessbridge.runtime.native_launch
   harnessbridge.sessions.manager
   harnessbridge.sessions.modes
   harnessbridge.text

Core changes must preserve these first-party imports within the ``0.1.x`` line.
The integration contract test scans the supplied provider packages and rejects
imports outside this list. This compatibility promise does not make other
``harnessbridge.*`` modules stable, and it does not make provider implementation
details part of the core API.

Configuration ownership
-----------------------

The core owns configuration discovery, shared runtime settings, and the
``ProviderConfigHooks`` protocol. An extension implements its own config hooks
to validate and resolve provider-specific settings. Keep provider-specific
configuration models, session behavior, executable requirements, and examples
in the owning extension package. See ``docs/config/index.rst`` for the shared
configuration contract.

Custom harness ownership
------------------------

Custom harness support is provided by the separate ``harnessbridge-custom``
extension distribution. The core does not bundle a custom provider. The custom
extension owns its declarative profile format and its operational documentation.

CLI extensions
--------------

Provider packages may register CLI commands through the separate
``harnessbridge.cli`` entry-point group. Keep this integration optional when
possible. The CLI distribution does not depend on provider packages, and only
installed extensions contribute their commands and flags. Provider-specific
CLI switches and help text belong to the owning extension.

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

Implement option validation in the provider's configuration hooks. Keep
provider-specific configuration keys, command construction, and event/session
behavior in the extension that owns them.

Capabilities and structured output
----------------------------------

Providers report structured-output, session, completion, and usage support
through :class:`harnessbridge.HarnessCapabilities` and their plugin hooks. Keep
raw provider event parsing and normalization in the owning extension.

Testing
-------

Provider packages should test entry-point discovery, option validation and
command construction, and provider-specific event/session behavior. The core
integration suite checks the first-party import contract when the provider
workspaces are available.
