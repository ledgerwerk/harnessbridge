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
   model = "github-copilot/gpt-5-mini"
   timeout = 300
   session_mode = "transient"
   disable_extensions = true

   [opencode]
   auto_title = true
   title_prefix = "rtd"
   disable_autocompact = true

   [copilot]
   permission_preset = "allow-all-tools"
   add_dirs = ["../shared"]

   [pi]
   provider = "openai"
   tools = ["shell", "web"]


Top-level options
-----------------

``harness``
    Default harness to use (``"opencode"``, ``"copilot"``, ``"codex"``, ``"pi"``).

``model``
    Default model identifier.

``timeout``
    Default run timeout in seconds.

``session_mode``
    Default session mode (``"transient"`` or ``"persistent"``).

``variant``
    Default variant for the harness.

``disable_extensions``
    Disable extension/plugin discovery where supported by the selected harness.

``agent_name``
    Default agent name for harnesses that support multiple agents.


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
