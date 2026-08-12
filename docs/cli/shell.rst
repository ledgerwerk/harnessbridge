Interactive shell
=================

``hbridge`` now opens an interactive shell when stdin/stdout are TTYs. Use
``hbridge shell`` when you want the same shell behavior explicitly.

The shell keeps a process-local run state, exposes the current harness and key
settings in a bottom toolbar, persists prompt history under
``~/.harnessbridge/shell/history``, and executes supervised harnessbridge runs
without spawning ``hbridge`` as a child process.

Basic workflow
--------------

.. code-block:: bash

   hbridge
   pi set write-root .
   pi set provider openai
   pi set thinking high
   pi run "write a cool app"
   pi prompt "add feature b"
   codex run "add feature c"

Supported shell commands
------------------------

- ``show``
- ``use``
- ``set`` / ``unset``
- ``add`` / ``remove`` / ``clear``
- ``run`` / ``prompt``
- ``preview`` / ``dry-run``
- ``native`` (``interactive`` remains an alias)
- ``prompts list`` / ``prompts show`` / ``prompts test``
- ``exit`` / ``quit``

Slash prompt shorthand
----------------------

When a line starts with ``/``, the shell runs the current slash prompt through
the active harness and forwards the remaining shell words as prompt arguments.

.. code-block:: bash

   /coverage 1

This is equivalent to running the current harness with ``"/coverage"`` plus one
prompt argument.

Thread behavior
---------------

Shell mode uses harnessbridge-managed thread Markdown files under
``~/.harnessbridge/threads``. If there is an active named thread from
``hbridge thread use <ref>``, ``hbridge shell`` loads that thread on startup.
You can also load a specific stored thread with ``hbridge shell --thread
<id-or-name>`` or bypass active-thread loading with ``hbridge shell
--no-thread``.

Use ``set thread-auto false`` to disable automatic thread reuse, or ``set
thread PATH`` to pin the shell to an explicit thread file. When no named thread
is loaded and auto-threading is enabled, the first supervised run allocates a
process-local thread file under ``~/.harnessbridge/threads`` and reuses it for
the rest of that shell session.

TTY behavior
------------

Bare ``hbridge`` opens the shell only when stdin/stdout are interactive TTYs.
In non-interactive contexts it prints help, reports that the shell requires a
TTY, and exits nonzero instead of hanging scripts or pipelines.
