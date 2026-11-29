Requests
========

.. currentmodule:: harnessbridge.requests

RunRequest
----------

A structured request object that can be passed to :meth:`~harnessbridge.HarnessClient.run` instead of a plain string.

.. autoclass:: RunRequest
   :special-members: __init__

.. note::

   ``RunRequest.session`` is reserved for a future generic request protocol.
   For provider-native session selection, pass extension-defined options in the
   ``provider_options`` mapping to :meth:`~harnessbridge.HarnessClient.run` or
   :class:`~harnessbridge.Runner`.

``RunRequest.metadata`` and ``HarnessRunSpec.metadata`` are caller-owned
metadata. Harnessbridge copies merged metadata into ``RunResult.metadata`` and
session-ledger rows when ledger writing is enabled.

- If only one metadata dict is present, that dict is copied.
- If both are present, they are merged and request metadata wins on key
  conflicts.

Values should be JSON-serializable.


HarnessRunSpec
--------------

Stable orchestration-facing request shape used with
``HarnessClient.from_spec(spec)`` or ``runtime_kwargs_from_spec(spec)``.

.. autoclass:: HarnessRunSpec
   :special-members: __init__


ToolPolicy
----------

.. autoclass:: ToolPolicy
   :special-members: __init__


ExtensionPolicy
---------------

.. autoclass:: ExtensionPolicy
   :special-members: __init__


Type aliases
------------

.. data:: CapturePolicy

   ``Literal["standard", "minimal", "off"]``. High-level capture policy for a run request.

.. data:: SessionPolicy

   ``Literal["auto", "keep", "discard"]``. Whether to keep or discard the session after a run.


Helpers
-------

.. autofunction:: runtime_kwargs_from_spec
