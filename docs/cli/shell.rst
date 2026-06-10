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

Shell mode enables automatic harnessbridge thread files by default. On the
first supervised run, the shell selects a reusable thread path under the active
project when possible, or falls back to ``~/.harnessbridge/threads``.

Use ``set thread-auto false`` to disable automatic thread reuse, or ``set
thread PATH`` to pin the shell to an explicit thread file.

TTY behavior
------------

Bare ``hbridge`` opens the shell only when stdin/stdout are interactive TTYs.
In non-interactive contexts it prints help, reports that the shell requires a
TTY, and exits nonzero instead of hanging scripts or pipelines.
