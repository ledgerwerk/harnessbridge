Quick start
===========

The simplest way to use harnessbridge is through the :class:`~harnessbridge.HarnessClient`.

Basic run
---------

.. code-block:: python

   from harnessbridge import HarnessClient

   client = HarnessClient(harness="opencode", cwd=".", session_mode="transient")
   result = client.run("Create a hello-world CLI and run its tests.", timeout=300)

   print(result.status)        # RunStatus.SUCCEEDED
   print(result.best_text)     # Best available assistant output
   print(result.usage)         # TokenUsage or None

The client selects the right adapter for the chosen harness, builds the command, launches the process, captures output, and returns a typed :class:`~harnessbridge.RunResult`.


Streaming
---------

For long-running prompts, use ``stream()`` to receive events incrementally:

.. code-block:: python

   for item in client.stream("Refactor utils.py into separate modules."):
       if item.kind == "event" and item.event:
           print(item.event)
       elif item.kind == "result":
           print(item.result.summary_line)


Preview
-------

Dry-run a prompt to see the resolved command, model, and config without executing:

.. code-block:: python

   preview = client.preview("Fix the failing test in test_main.py")
   print(preview.command_display)
   print(preview.resolved_model)
   print(preview.final_prompt)


Using the CLI
-------------

The ``hbridge`` command provides shell access to the same functionality:

.. code-block:: bash

   # Run a prompt
   hbridge opencode run "Create hello world"

   # Preview without executing
   hbridge preview run --harness codex "Fix tests"

   # Provider dry-run without launching the harness process
   hbridge opencode run --dry-run "Fix tests"

   # List sessions
   hbridge opencode sessions list

   # Diagnose setup issues
   hbridge doctor

See :doc:`/cli/index` for the full CLI reference.
