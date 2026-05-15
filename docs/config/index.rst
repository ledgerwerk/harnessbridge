Configuration
=============

harnessbridge uses a TOML config file for stable defaults. Create one with:

.. code-block:: bash

   hbridge config init

This creates a config root with ``config.toml`` and example
``profiles/*.toml`` files.


Config file location
--------------------

harnessbridge looks for config in this order:

1. ``--config-file`` CLI option
2. ``HARNESSBRIDGE_HOME/config.toml``
3. ``./.harnessbridge/config.toml``
4. ``~/.harnessbridge/config.toml``

The global home defaults to ``~/.harnessbridge`` and can be overridden with
``HARNESSBRIDGE_HOME``.


Example configuration
---------------------

.. code-block:: toml

   # config.toml
   default_harness = "opencode"

   [session_ledger]
   store_prompts = false

    [default_profile]
    opencode = "readonly"
    copilot = "readonly"
    code = "review"
    codex = "review"
    pi = "readonly"
    custom = "local"

   # profiles/readonly.toml
   [harness.opencode]
   model = "github-copilot/gpt-5-mini"
   timeout = 300
   auto_title = true
   title_prefix = "rtd"
   disable_autocompact = true

   # profiles/readonly.toml
   [harness.copilot]
   permission_preset = "allow-all-tools"
   add_dirs = ["../shared"]

   # profiles/readonly.toml
   [harness.pi]
   provider = "openai"
   tools = ["shell", "web"]
   session_mode = "harnessbridge"

   # profiles/local.toml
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

``[default_profile]``
    Mapping from harness name to the default profile name loaded from
    ``profiles/<name>.toml`` for that harness.

Root ``config.toml`` intentionally does not accept run-affecting
``[harness.<name>]`` sections. Put harness-scoped runtime and provider settings
in profile files instead.

``[session_ledger]``
    Global harnessbridge-owned session ledger settings. Supported keys are
    ``enabled``, ``store_prompts``, and ``store_assistant_text``. Harnessbridge
    writes the generic JSONL session ledger under ``~/.harnessbridge/sessions``.
    Usage rows are written only for harnessbridge-owned runs; native runs may
    still write session, message, and result rows, but token usage is
    intentionally omitted because the native harness session remains the source
    of truth.


Profile file key reference
--------------------------

Common keys supported under ``[harness.<name>]`` inside profile files:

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
   * - ``disable_extensions``
     - Disable external extension/plugin discovery.
   * - ``json``
     - Prefer JSON output mode in CLI.
   * - ``session_mode``
     - ``harnessbridge`` or ``native``.
   * - ``env``
     - Additional environment variables for child processes.
   * - ``env_policy``
     - Child environment policy: ``inherit`` (default), ``clean``, or ``allowlist``.
   * - ``pass_env``
     - Environment keys retained when using ``clean`` or ``allowlist``.
   * - ``unset_env``
     - Environment keys removed after synthesized and explicit env values are applied.

Provider-specific keys:

   ``[harness.code]``
   Same keys as ``[harness.codex]``: ``sandbox``, ``profile``, ``add_dirs``,
   ``config_overrides``, ``dangerously_bypass_approvals_and_sandbox``.

   ``[harness.codex]``
   ``sandbox``, ``profile``, ``add_dirs``,
   ``config_overrides``, ``dangerously_bypass_approvals_and_sandbox``.

``[harness.copilot]``
   ``permission_preset``, ``add_dirs``, ``allow_all_paths``,
   ``allow_tools``, ``deny_tools``, ``allow_urls``, ``deny_urls``,
   ``allow_all_urls``, ``continue_last``, ``resume``.

``[harness.opencode]``
   ``auto_title``, ``title_prefix``, ``disable_prune``,
   ``disable_autocompact``, ``disable_claude_code_skills``,
   ``disable_default_plugins``, ``permission_json``.

   ``[harness.pi]``
   ``provider``, ``thinking``, ``tools``, ``no_tools``,
   ``session_dir``, ``continue_last``, ``resume``, ``offline``.

Use the common ``session_mode`` key for harnessbridge-owned versus native
session behavior. ``no_session`` is intentionally not a config key.

Provider examples
-----------------

.. code-block:: bash

    # Codex: config profile + provider profile + extra read roots
    hbridge codex run --profile review --sandbox workspace-write --codex-profile default --add-dir ../shared "Fix tests"

    # Every Code: same Codex-family runtime options with the code executable
    hbridge code run --profile review --sandbox workspace-write --code-profile default --add-dir ../shared "Fix tests"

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

   # List discovered config profiles
   hbridge config profiles

   # Print a full example config
   hbridge config example
