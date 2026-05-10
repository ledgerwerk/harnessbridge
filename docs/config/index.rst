Configuration
=============

harnessbridge uses a TOML config file for stable defaults. Create one with:

.. code-block:: bash

   hbridge config init

This creates ``harnessbridge.toml`` in the current directory.


Config file location
--------------------

harnessbridge looks for config in this order:

1. ``--config-file`` CLI option
2. ``HBRIDGE_CONFIG`` environment variable
3. ``./harnessbridge.toml``
4. ``~/.config/harnessbridge/harnessbridge.toml``


Example configuration
---------------------

.. code-block:: toml

   default_harness = "opencode"

   [harness.opencode]
   model = "github-copilot/gpt-5-mini"
   timeout = 300
   auto_title = true
   title_prefix = "rtd"
   disable_autocompact = true

   [harness.copilot]
   permission_preset = "allow-all-tools"
   add_dirs = ["../shared"]

   [harness.pi]
   provider = "openai"
   tools = ["shell", "web"]
   session_mode = "transient"


Top-level options
-----------------

``default_harness``
    Default harness to use when no CLI/API harness override is provided.

``[harness.<name>]``
    Harness-scoped runtime and provider settings.

Top-level run settings are intentionally not supported. Configure run-affecting
values under ``[harness.<name>]`` instead.


Inspecting resolved config
--------------------------

.. code-block:: bash

   # Show the fully resolved config
   hbridge config show

   # Trace where each value came from
   hbridge config trace

   # Explain a specific value
   hbridge config why

   # Print a full example config
   hbridge config example
