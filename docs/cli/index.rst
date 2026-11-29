CLI reference
=============

The ``hbridge`` command-line tool provides shell access to all harnessbridge functionality.


Provider commands are registered by installed extensions. Install ``harnessbridge-cli`` plus the provider packages you need, for example ``pip install harnessbridge-cli 'harnessbridge-pi[cli]'``. Commands and provider-specific options are absent when their extension is not installed.

.. code-block:: bash

   hbridge [OPTIONS] COMMAND [ARGS]...


.. toctree::
   :maxdepth: 1

   shell


Interactive shell
-----------------

Bare ``hbridge`` opens the interactive shell when stdin/stdout are TTYs.
``hbridge shell`` opens the same shell explicitly.

Use ``hbridge shell --thread <id-or-name>`` to load a stored named thread on
startup, or ``hbridge shell --no-thread`` to skip loading the active named
thread for that shell process.

.. code-block:: bash

   hbridge
   pi set write-root .
   pi run "write a cool app"
   pi prompt "add feature b"
   codex run "add feature c"

The shell supports ``show``, ``use``, ``set``, ``unset``, ``add``, ``remove``,
``clear``, ``run``, ``prompt``, ``preview``, ``dry-run``, ``native``,
``prompts list/show/test``, and ``exit``.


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

``hbridge prompts``
    Manage reusable slash prompts stored under ``prompts/``.

``hbridge shell``
    Open the interactive harnessbridge shell explicitly.

``hbridge thread``
    Manage named harnessbridge threads backed by ``~/.harnessbridge/threads``.

``hbridge ps``
    Show running harness processes.

``hbridge kill``
    Kill a running harness process.

``hbridge cleanup``
    Clean up stale sessions and artifacts.

``hbridge sessions path``
    Show the harnessbridge home, session run directory, and session index.
    Use ``--json`` for machine-readable output.


Harness-specific run commands
-----------------------------

Each supported harness has its own subcommand for running prompts:

``hbridge opencode run [OPTIONS] PROMPT``
    Run a prompt through OpenCode.

``hbridge copilot run [OPTIONS] PROMPT``
    Run a prompt through GitHub Copilot CLI.

``hbridge code run [OPTIONS] PROMPT``
    Run a prompt through Every Code.

``hbridge codex run [OPTIONS] PROMPT``
    Run a prompt through Codex.

``hbridge pi run [OPTIONS] PROMPT``
    Run a prompt through Pi.

``hbridge custom run [OPTIONS] PROMPT``
    Run a prompt through a declarative custom harness profile selected with
    ``--custom-profile`` inside the active harnessbridge config profile.


Provider-specific examples
--------------------------

**Pi** — provider, reasoning level, tool selection, structured output by default:

.. code-block:: bash

   hbridge pi run \
     --provider openai \
     --thinking high \
     --tool shell \
      "Review tests and propose the smallest safe fix."

**Codex** — sandbox, profile, additional workspace roots, and config overrides:

.. code-block:: bash

   hbridge codex run \
     --profile review \
     --sandbox workspace-write \
     --codex-profile default \
     --add-dir ../shared \
      --config-override sandbox_policy.network_access=enabled \
      "Fix failing tests without editing unrelated files."

**Every Code** — Codex-compatible command surface using the ``code`` executable:

.. code-block:: bash

   hbridge code run \
     --profile review \
     --sandbox workspace-write \
     --code-profile default \
     --add-dir ../shared \
     --config-override sandbox_policy.network_access=enabled \
     "Fix failing tests without editing unrelated files."

**OpenCode** — session title and plugin/extension controls:

.. code-block:: bash

   hbridge opencode run \
     --auto-title \
     --title-prefix hb-demo \
     --disable-extensions \
     --disable-default-plugins \
     "Refactor parser.py and update focused tests."

**Copilot** — permissions and URL/tool allow/deny controls:

.. code-block:: bash

   hbridge copilot run \
     --permission-preset allow-all-tools \
     --allow-tool shell \
     --deny-tool browser \
     --allow-url github.com \
     "Update README examples and run formatting."

**Custom** — argv-based local CLI wrapper:

.. code-block:: bash

   hbridge custom run --profile local --custom-profile local-agent --dry-run "Fix failing tests."

PI utilities
~~~~~~~~~~~~

Use ``hbridge pi interactive`` when the native PI process must keep the terminal,
for example during authentication or a multi-message interactive exchange:

.. code-block:: bash

   hbridge pi interactive /login
   hbridge pi interactive "Read package.json" "What dependencies do we have?"

This command is not a supervised harnessbridge run. It does not produce a
``RunResult`` and does not support transcript or artifact capture. It still
applies harnessbridge PI config, cwd, environment policy, model/provider/thinking
flags, tools, session flags, and ``--no-extensions``.

Use ``hbridge pi list-models`` to run PI's native model inspection command:

.. code-block:: bash

   hbridge pi list-models
   hbridge pi list-models gpt
   hbridge pi list-models --provider openai gpt

Use ``hbridge pi install`` to install a native PI package or extension into the
active PI configuration used by harnessbridge:

.. code-block:: bash

   hbridge pi install npm:@thesethrose/pi-zai-provider
   hbridge pi install --local npm:@thesethrose/pi-zai-provider

This command forwards to ``pi install SOURCE``. It is not a supervised
harnessbridge run, does not produce a ``RunResult``, and does not support
transcript or artifact capture. Use ``--dry-run`` to inspect the resolved native
command and environment.

Security: third-party PI packages can execute code. Review package source before
installing.

Common run options
~~~~~~~~~~~~~~~~~~

``--model MODEL``
    Override the model selection.

``--timeout SECONDS``
    Maximum run duration in seconds.

``--profile NAME``
    Select the harnessbridge config profile loaded from ``profiles/<name>.toml``.

``--session-mode MODE``
    One of ``harnessbridge`` (default) or ``native``.

``--thread PATH``
    Load prior Markdown turns from ``PATH`` before the run and append the new
    user/assistant turn after completion. This is harnessbridge-managed prompt
    context, not a provider-native session.

``--thread-max-chars N``
    Limit how many characters of an existing thread are injected into the next
    prompt. When the file is longer, harnessbridge injects only the tail with a
    truncation notice and leaves the file unchanged.

``--disable-extensions`` / ``--enable-extensions``
    Disable or re-enable extension/plugin discovery where supported by the harness.

``--output FORMAT``
    Result output mode: ``human`` (default), ``json``, ``jsonl``,
    ``markdown``, ``raw``, ``final-message``, ``shell-command``, or
    ``quiet``.

``--dry-run``
    Resolve the provider command/config/env and print a debug payload without
    launching the child harness process.

``--arg TEXT``
    Argument passed to a top-level slash prompt. Repeat for multiple arguments.
    This applies before provider command construction.

``--live``
    Stream output to the terminal as the run progresses.

Built-in structured harnesses use structured JSON transport internally by default.
When a provider emits usage metadata, harnessbridge parses and displays it
automatically.

``--artifact-dir DIR``
    Directory for storing run artifacts.

``--result-file PATH``
    Write the full RunResult JSON to this file.

``--output json``
    Emit machine-readable structured JSON output for scripts and automation.


Thread files
------------

Use ``--thread`` when you want multiple supervised one-shot runs to share
Markdown context without switching to a native provider session:

.. code-block:: bash

   hbridge pi run \
     --thread .hbridge/threads/fix-tests.md \
     "Inspect the failing tests."

   hbridge pi run \
     --thread .hbridge/threads/fix-tests.md \
     "Now patch the smallest issue."

``--thread`` is separate from native session controls such as Pi
``--session-dir``, ``--continue``, and ``--resume``.

Thread files can contain prompts, model outputs, command summaries, and other
repository-sensitive details. Do not commit them unless they are intentionally
shareable.


Named threads
-------------

Use ``hbridge thread`` when you want a durable registry of named threads on top
of the existing ``--thread PATH`` prompt-context mechanism:

.. code-block:: bash

   hbridge thread new test --harness opencode --model opencode-go/deepseek-v4-flash
   hbridge thread set cwd .
   hbridge thread prompt "Hello this is a test."
   hbridge thread prompt "what did I ask before?"
   hbridge thread use test
   hbridge shell

Named thread storage lives under ``~/.harnessbridge/threads/<thread-id>/`` and
contains ``thread.md`` plus ``state.json`` metadata. The active named thread is
used by ``hbridge thread ...`` and by ``hbridge shell`` when you do not pass
``--thread`` or ``--no-thread``.

The active named thread does **not** implicitly affect provider-specific run
commands such as ``hbridge pi run`` or ``hbridge codex run``. Keep using
``--thread PATH`` on those commands when you want explicit one-shot prompt
context reuse.


Session management
------------------

``hbridge opencode sessions list``
    List native OpenCode sessions.

``hbridge copilot sessions list``
    List native Copilot sessions.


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

``hbridge config why FIELD``
    Explain why a particular config value was resolved the way it was.

``hbridge config doctor``
    Validate the configuration and report issues.


Preview commands
----------------

``hbridge preview run --harness HARNESS PROMPT``
    Dry-run: show the resolved command, model, and config without executing.

``hbridge preview file [FILES] ...``
    Dry-run for a file-based prompt.

Provider dry-run
----------------

Use ``--dry-run`` directly on provider run commands to inspect the exact
resolved command and environment:

.. code-block:: bash

   hbridge opencode run --dry-run --model github-copilot/gpt-5-mini "Fix tests"
   hbridge pi run --dry-run --provider openai --thinking high "Fix tests"
   hbridge code run --dry-run --session-mode harnessbridge "Fix tests"
   hbridge codex run --dry-run --session-mode harnessbridge "Fix tests"
   hbridge copilot run --dry-run --permission-preset allow-all-tools "Fix tests"

The output includes command argv/display, cwd, config/value sources, harness and
provider env maps, runtime env overrides, environment overlay, effective child
environment, and thread metadata when ``--thread`` is provided.

Dry-run output can include resolved environment values and provider settings.
Redact secrets before sharing logs.


Prompts and legacy commands
---------------------------

``hbridge prompts list``
    List discovered reusable slash prompts with argument hints when present.

``hbridge prompts show NAME``
    Show details for a specific slash prompt.

``hbridge prompts add NAME [OPTIONS]``
    Create a prompt under ``~/.harnessbridge/prompts`` by default or
    ``./.harnessbridge/prompts`` with ``--project``.

``hbridge prompts edit NAME``
    Open the highest-precedence resolved prompt file in ``$VISUAL`` or ``$EDITOR``.

``hbridge prompts lint [NAME]``
    Validate slash prompt definitions.

``hbridge prompts expand TEXT``
    Expand slash prompts in the given text.

``hbridge prompts test NAME [ARGS] ...``
    Test a slash prompt expansion.

``hbridge prompts ...``
    Compatibility alias for the legacy command surface. ``prompts/`` files still
    resolve, but ``prompts/`` is the preferred location.


CI-friendly final-message output
---------------------------------

Use ``--output final-message`` when a CI job only needs the clean assistant answer,
not the full human report:

.. code-block:: bash

   hbridge codex run \
     --sandbox workspace-write \
     --output final-message \
     --save-final-message .hbridge/final.md \
     "Generate a concise migration checklist."

Shell command output for chaining
---------------------------------

Use ``--output shell-command`` when the model should return exactly one shell
command and the caller needs only that command on stdout:

.. code-block:: bash

   hbridge pi run \
     --output shell-command \
     "Return a bash command that prints hi."

The output may be a single ``bash``, ``sh``, or ``shell`` fenced code block, or
a single plain command line. Ambiguous output is rejected.

Use ``--run-output-command`` to review and confirm the extracted command before
running it locally. Add ``--yes`` to skip the confirmation prompt:

.. code-block:: bash

   hbridge pi run \
     --run-output-command \
     "Return a bash command that prints hi."


JSONL stream output for automation
------------------------------------

Use ``--output jsonl`` to consume stream items while the process is still running.
Dashboards and CI systems can filter by item kind with ``jq``:

.. code-block:: bash

   hbridge pi run \
     --provider openai \
     --thinking high \
     --collect-events \
     --output jsonl \
     "Run tests and report progress." \
     | jq -c 'select(.kind == "event" or .kind == "result")'

.. note::

   ``--dry-run`` rejects ``--output jsonl``; use ``--output json`` for dry-run payloads.


Output capture limits for noisy agents
---------------------------------------

Prevent unbounded output from noisy long-running agents by setting capture limits:

.. code-block:: bash

   hbridge opencode run \
     --capture-strategy tail \
     --max-stdout-bytes 20000 \
     --max-stderr-bytes 20000 \
     --max-combined-output-bytes 40000 \
     --result-file .hbridge/noisy-run.json \
     "Run the full test suite and summarize failures."

``--capture-strategy tail`` retains the most recent bytes when limits are reached.
The result object exposes ``stdout_truncated`` and ``stderr_truncated`` flags.
