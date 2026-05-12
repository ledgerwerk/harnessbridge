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

   [harness.custom]
   profile = "local-agent"

   [harness.custom.profiles.local-agent]
   command = "my-agent"
   args = ["run"]
   prompt_arg = "--prompt"

Top-level options
-----------------

``default_harness``
    Default harness to use when no CLI/API harness override is provided.

``[harness.<name>]``
    Harness-scoped runtime and provider settings.

Top-level run settings are intentionally not supported. Configure run-affecting
values under ``[harness.<name>]`` instead.


Harness-scoped key reference
----------------------------

Common keys supported under ``[harness.<name>]``:

.. list-table::
   :header-rows: 1

   * - Key
     - Description
   * - ``model``
     - Harness model identifier.
   * - ``agent_name``
     - Agent profile/name selector when supported.
   * - ``variant``
     - Variant preset for the selected harness.
   * - ``cwd``
     - Working directory override for execution.
   * - ``done_file``
     - Completion marker file path.
   * - ``prompt_template_file``
     - Prompt template to apply before execution.
   * - ``timeout``
     - Run timeout in seconds.
   * - ``poll_interval_seconds``
     - Polling interval while monitoring a run.
   * - ``terminate_grace_seconds``
     - Grace period after SIGTERM before escalation.
   * - ``kill_grace_seconds``
     - Grace period after SIGKILL request.
   * - ``thread_join_timeout_seconds``
     - Timeout for watcher thread joins.
   * - ``capture_strategy``
     - Output capture mode (``full``, ``tail``, ``off``).
   * - ``max_stdout_bytes``
     - Maximum captured stdout bytes.
   * - ``max_stderr_bytes``
     - Maximum captured stderr bytes.
   * - ``max_combined_output_bytes``
     - Combined output capture limit.
   * - ``collect_events``
     - Enable structured event collection.
   * - ``collect_usage``
     - Enable token usage collection.
   * - ``disable_extensions``
     - Disable external extension/plugin discovery.
   * - ``json``
     - Prefer JSON output mode in CLI.
   * - ``session_mode``
     - ``transient`` or ``persistent``.
   * - ``env``
     - Additional environment variables for child processes.
   * - ``env_policy``
     - Child environment policy: ``inherit`` (default), ``clean``, or ``allowlist``.
   * - ``pass_env``
     - Environment keys retained when using ``clean`` or ``allowlist``.
   * - ``unset_env``
     - Environment keys removed after synthesized and explicit env values are applied.

Provider-specific keys:

``[harness.codex]``
   ``ephemeral``, ``sandbox``, ``profile``, ``add_dirs``,
   ``config_overrides``, ``dangerously_bypass_approvals_and_sandbox``.

``[harness.copilot]``
   ``permission_preset``, ``add_dirs``, ``allow_all_paths``,
   ``allow_tools``, ``deny_tools``, ``allow_urls``, ``deny_urls``,
   ``allow_all_urls``, ``continue``, ``resume``.

``[harness.opencode]``
   ``auto_title``, ``title_prefix``, ``disable_prune``,
   ``disable_autocompact``, ``disable_claude_code_skills``,
   ``disable_default_plugins``, ``permission_json``.

``[harness.pi]``
   ``provider``, ``thinking``, ``tools``, ``no_tools``, ``no_session``,
   ``session_dir``, ``continue``, ``resume``, ``offline``.


Provider examples
-----------------

.. code-block:: bash

   # Codex: workspace sandbox + profile + extra read roots
   hbridge codex run --sandbox workspace-write --profile default --add-dir ../shared "Fix tests"

   # Pi: provider and reasoning/tool controls
   hbridge pi run --provider openai --thinking high --tool shell "Refactor parser"

   # Copilot: permission preset and scoped allowances
   hbridge copilot run --permission-preset allow-all-tools --allow-url github.com "Update docs"

   # OpenCode: title and plugin controls
   hbridge opencode run --auto-title --title-prefix hb --disable-default-plugins "Run lint"


Inspecting resolved config
--------------------------

.. code-block:: bash

   # Show the fully resolved config
   hbridge config show

   # Trace where each value came from
   hbridge config trace

   # Explain a specific value
   hbridge config why model

   # Print a full example config
   hbridge config example
