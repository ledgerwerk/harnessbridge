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

   harness = "opencode"

   [harnesses.opencode]
   model = "github-copilot/gpt-5-mini"
   timeout = 300
   auto_title = true
   title_prefix = "rtd"
   disable_autocompact = true

   [harnesses.copilot]
   permission_preset = "allow-all-tools"
   add_dirs = ["../shared"]

   [harnesses.pi]
   provider = "openai"
   tools = ["shell", "web"]
   session_mode = "transient"


Top-level options
-----------------

``harness``
    Default harness to use (``"opencode"``, ``"copilot"``, ``"codex"``, ``"pi"``).

Top-level run settings are intentionally not supported. Configure run-affecting
values under ``[harnesses.<name>]`` instead.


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
