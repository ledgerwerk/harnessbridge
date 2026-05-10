HarnessClient
=============

.. currentmodule:: harnessbridge.client

The primary entry point for programmatic use.

.. autoclass:: HarnessClient
   :members: run, stream, preview, sessions
   :special-members: __init__


Lifecycle
---------

A ``HarnessClient`` is lightweight and stateless between calls. Construct it once and reuse it:

.. code-block:: python

   from harnessbridge import HarnessClient

   client = HarnessClient(harness="opencode", cwd=".")

   result1 = client.run("Write a unit test for foo.py")
   result2 = client.run("Run the tests")


Session management
------------------

Access persistent session listing and cleanup through the ``sessions`` property:

.. code-block:: python

   client = HarnessClient(harness="opencode", session_mode="persistent")

   for session in client.sessions.list():
       print(session.id, session.title)

   client.sessions.cleanup()
