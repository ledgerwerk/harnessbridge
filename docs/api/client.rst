HarnessClient
=============

.. currentmodule:: harnessbridge.client

The primary entry point for programmatic use.

.. autoclass:: HarnessClient
   :members: from_spec, run_spec, stream_spec, preview_spec, run, stream, preview, sessions
   :special-members: __init__

``from_spec`` is the stable orchestration integration path. ``run_spec``,
``stream_spec``, and ``preview_spec`` are additive convenience helpers that
delegate through ``from_spec``.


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

Access native session listing and deletion through the ``sessions`` property.
The ``SessionManager`` exposes ``list_sessions()``, ``get()``, ``delete()``, and
``clear_harnessbridge_owned()``.

.. code-block:: python

   from harnessbridge import HarnessClient, UnsupportedCapabilityError

   client = HarnessClient(harness="opencode", cwd=".", session_mode="native")

   try:
       for session in client.sessions.list_sessions():
           print(session.session_id, session.title, session.updated)

       # Delete a known session when the user explicitly asks for cleanup.
       # client.sessions.delete("SESSION_ID")
   except UnsupportedCapabilityError:
       print(f"{client.harness} does not expose session listing/deletion")

.. note::

   Use ``list_sessions()`` (not ``list()``), and ``clear_harnessbridge_owned()`` (not
   ``cleanup()``).  These are the stable public method names on ``SessionManager``.


Result serialization
--------------------

Store normalized ``RunResult`` payloads and restore them later without importing
internal modules:

.. code-block:: python

   import json
   from pathlib import Path

   from harnessbridge import HarnessClient, result_from_dict

   client = HarnessClient(harness="pi", cwd=".", session_mode="harnessbridge")
   result = client.run("Summarize the public API surface.", timeout=300)

   path = Path(".hbridge/result.json")
   path.parent.mkdir(parents=True, exist_ok=True)
   path.write_text(result.to_json(indent=2, sort_keys=True), encoding="utf-8")

   restored = result_from_dict(json.loads(path.read_text(encoding="utf-8")))
   print(restored.status.value)
   print(restored.best_text)
