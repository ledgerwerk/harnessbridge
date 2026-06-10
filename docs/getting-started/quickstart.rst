Quick start
===========

The fastest way to evaluate harnessbridge is three commands: a setup check, a
dry-run, and a live run with artifacts.


Three-minute CLI demo
---------------------

**Step 1 — Confirm harnessbridge can see local tools and config:**

.. code-block:: bash

   hbridge doctor
   hbridge harnesses

**Step 2 — Inspect the exact command and environment without launching Pi:**

.. code-block:: bash

   hbridge pi run \
     --dry-run \
     --provider openai \
     --thinking high \
     --tool shell \
     --disable-extensions \
     --output json \
     "Inspect this repository and propose the smallest test-first improvement."

.. warning::

   Dry-run output can include resolved environment values and provider settings.
   Redact secrets before sharing logs.

**Step 3 — Run with live progress, automatic usage parsing, and replayable artifacts:**

.. code-block:: bash

   mkdir -p .hbridge/demo

   hbridge pi run \
     --provider openai \
     --thinking high \
     --tool shell \
     --present-live \
     --collect-events \
      --artifact-dir .hbridge/demo \
     --result-file .hbridge/demo/result.json \
     --save-final-message .hbridge/demo/final.md \
     --markdown-report .hbridge/demo/report.md \
     --transcript-dir .hbridge/demo/transcripts \
     "Run the test suite. If one test fails, fix only the first failure."

Why this demo works:

- ``doctor`` / ``harnesses`` — setup diagnostics
- ``--dry-run`` — safe introspection without spending tokens
- ``--provider`` / ``--thinking`` / ``--tool`` — provider-specific controls
- ``--disable-extensions`` — global safety switch
- ``--present-live`` + artifact flags — live progress and replayable evidence

Interactive shell quick start
-----------------------------

For repeated local work, use the interactive shell instead of retyping run
flags for every prompt:

.. code-block:: bash

   hbridge
   pi set write-root .
   pi set provider openai
   pi set thinking high
   pi run "write a cool app"
   pi prompt "add feature b"
   codex run "add feature c"

Bare ``hbridge`` opens the shell only on a TTY. In non-interactive contexts it
prints help and exits nonzero instead of hanging.

Reusable config
---------------

If you want reusable defaults, scaffold a project config root:

.. code-block:: bash

   hbridge config init --project

This creates ``.harnessbridge/config.toml`` plus example
``.harnessbridge/profiles/*.toml`` files and the ``.harnessbridge/prompts/``
scaffold.


Reusable slash prompts
----------------------

Reusable prompts live under ``~/.harnessbridge/prompts`` or
``./.harnessbridge/prompts``.

.. code-block:: bash

   hbridge prompts add coverage \
     --project \
     --description "Increase unit test coverage" \
     --argument-hint "<count>" \
     --body 'Increase coverage by adding $1 tests.'

   hbridge prompts list
   hbridge prompts test coverage 1
   hbridge pi run "/coverage" --arg 1


Python API quick start
----------------------

The simplest way to use harnessbridge programmatically is through
:class:`~harnessbridge.HarnessClient`:

.. code-block:: python

   from harnessbridge import HarnessClient

   client = HarnessClient(harness="pi", cwd=".", session_mode="harnessbridge")
   result = client.run("Run tests and fix the first failure.", timeout=600)
   result.raise_for_status()
   print(result.best_text)

The client selects the right adapter for the chosen harness, builds the command,
launches the process, captures output, and returns a typed
:class:`~harnessbridge.RunResult`.


Streaming
---------

For long-running prompts, use ``stream()`` to receive events incrementally:

.. code-block:: python

   from harnessbridge import Runner

   runner = Runner(harness="opencode", cwd=".", collect_events=True)
   for item in runner.stream("Refactor utils.py into separate modules."):
       if item.kind == "event" and item.event:
           event_type = item.event.get("type") or item.event.get("event")
           print(f"[event] {event_type}")
       elif item.kind == "result" and item.result:
           print(item.result.summary_line)


Preview (dry-run from Python)
-----------------------------

Inspect the resolved command and config without executing:

.. code-block:: python

   preview = client.preview("Fix the failing test in test_main.py")
   print(preview.command_display)
   print(preview.summary_line)


Next steps
----------

- See :doc:`/examples/index` for provider-specific CLI examples, streaming, benchmark
  matrices, sessions, and config tracing.
- See :doc:`/cli/index` for the full CLI reference.
- See :doc:`/api/client` for the full Python API reference.
