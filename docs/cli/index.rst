CLI reference
=============

The ``hbridge`` command-line tool provides shell access to all harnessbridge functionality.

.. code-block:: bash

   hbridge [OPTIONS] COMMAND [ARGS]...


Global commands
---------------

``hbridge doctor``
    Diagnose the local setup: check which harnesses are installed, whether config files are valid, and report any issues.

``hbridge harnesses``
    List all harness adapters known to harnessbridge.

``hbridge file [FILES] ...``
    Run a prompt assembled from one or more file paths.

``hbridge replay``
    Replay a previous run from a result file.

``hbridge ps``
    Show running harness processes.

``hbridge kill``
    Kill a running harness process.

``hbridge cleanup``
    Clean up stale sessions and artifacts.


Harness-specific run commands
-----------------------------

Each supported harness has its own subcommand for running prompts:

``hbridge opencode run [OPTIONS] PROMPT``
    Run a prompt through OpenCode.

``hbridge copilot run [OPTIONS] PROMPT``
    Run a prompt through GitHub Copilot CLI.

``hbridge codex run [OPTIONS] PROMPT``
    Run a prompt through Codex.

``hbridge pi run [OPTIONS] PROMPT``
    Run a prompt through Pi.


Common run options
~~~~~~~~~~~~~~~~~~

``--model MODEL``
    Override the model selection.

``--timeout SECONDS``
    Maximum run duration in seconds.

``--session-mode MODE``
    One of ``transient`` (default) or ``persistent``.

``--disable-extensions`` / ``--enable-extensions``
    Disable or re-enable extension/plugin discovery where supported by the harness.

``--output FORMAT``
    Output format: ``text`` (default) or ``json``.

``--dry-run``
    Resolve the provider command/config/env and print a debug payload without
    launching the child harness process.

``--live``
    Stream output to the terminal as the run progresses.

``--collect-usage``
    Collect and display token usage after the run.

``--artifact-dir DIR``
    Directory for storing run artifacts.

``--result-file PATH``
    Write the full RunResult JSON to this file.


Session management
------------------

``hbridge opencode sessions list``
    List persistent OpenCode sessions.

``hbridge copilot sessions list``
    List persistent Copilot sessions.


Config commands
---------------

``hbridge config show``
    Display the resolved configuration.

``hbridge config example``
    Print a full example config file with all available options.

``hbridge config init``
    Create a starter config file.

``hbridge config trace``
    Show where each config value comes from.

``hbridge config why``
    Explain why a particular config value was resolved the way it was.

``hbridge config doctor``
    Validate the configuration and report issues.


Preview commands
----------------

``hbridge preview run --harness HARNESS PROMPT``
    Dry-run: show the resolved command, model, and config without executing.

``hbridge preview file [FILES] ...``
    Dry-run for a file-based prompt.

``hbridge preview prompt PROMPT``
    Dry-run for a text prompt.


Provider dry-run
----------------

Use ``--dry-run`` directly on provider run commands to inspect the exact
resolved command and environment:

.. code-block:: bash

   hbridge opencode run --dry-run --model github-copilot/gpt-5-mini "Fix tests"
   hbridge pi run --dry-run --provider openai --thinking high "Fix tests"
   hbridge codex run --dry-run --ephemeral "Fix tests"
   hbridge copilot run --dry-run --permission-preset allow-all-tools "Fix tests"

The output includes command argv/display, cwd, config/value sources, harness and
provider env maps, runtime env overrides, environment overlay, and effective
child environment. This output can include secrets.


Commands (slash commands)
-------------------------

``hbridge commands list``
    List discovered slash command definitions.

``hbridge commands show NAME``
    Show details for a specific slash command.

``hbridge commands lint [NAME]``
    Validate slash command definitions.

``hbridge commands expand TEXT``
    Expand slash commands in the given text.

``hbridge commands test NAME [ARGS] ...``
    Test a slash command expansion.
