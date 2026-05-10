Requests
========

.. currentmodule:: harnessbridge.requests

RunRequest
----------

A structured request object that can be passed to :meth:`~harnessbridge.HarnessClient.run` instead of a plain string.

.. autoclass:: RunRequest
   :special-members: __init__


Type aliases
------------

.. data:: CapturePolicy

   ``Literal["standard", "minimal", "off"]``. High-level capture policy for a run request.

.. data:: SessionPolicy

   ``Literal["auto", "keep", "discard"]``. Whether to keep or discard the session after a run.
