Models
======

.. currentmodule:: harnessbridge.models

Core data types returned by the API.

RunResult
---------

.. autoclass:: RunResult
   :members: ok, best_text, summary_line, normalized_terminal_event, normalized_events, to_dict, to_json, raise_for_status

``RunResult`` includes caller metadata (`metadata`), provider-native usage
payload (`usage_raw`), and optional harnessbridge session ledger references
(`harnessbridge_session`) in addition to normalized status/output fields.

RunStatus
---------

.. autoclass:: RunStatus
   :members:

TokenUsage
----------

.. autoclass:: TokenUsage

Use ``TokenUsage.to_prompt_completion_dict()`` as the compatibility bridge for
downstream systems that store prompt/completion token names.

AssistantFrame
--------------

.. autoclass:: AssistantFrame

RunStreamItem
-------------

.. autoclass:: RunStreamItem
   :members: normalized_event

RunEvent
--------

.. autoclass:: RunEvent

PreviewResult
-------------

.. autoclass:: PreviewResult
   :members: summary_line, to_dict, to_json

SessionCleanup
--------------

.. autoclass:: SessionCleanup

HarnessCapabilities
-------------------

.. autoclass:: HarnessCapabilities


Type aliases
------------

.. data:: CaptureStrategy

   ``Literal["full", "tail", "off"]``. Controls how much stdout/stderr is captured during a run.

.. data:: CompletionMode

   ``Literal["process_exit", "terminal_event", "hybrid"]``. How the runtime decides a run has completed.

.. data:: SessionMode

   ``Literal["harnessbridge", "native"]``. Whether harnessbridge owns session accounting/cleanup or the native harness does.

.. data:: StructuredOutputMode

   ``Literal["none", "json-lines", "json-object", "event-stream"]``. The structured output protocol the harness supports.
