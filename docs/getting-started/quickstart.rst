Quick start
===========

The default getting-started path uses only the ``harnessbridge`` core package.
It demonstrates the provider-neutral request API. It does not launch a coding
harness because provider extensions are separate distributions.

Install the core
----------------

.. code-block:: console

   python -m pip install harnessbridge

Construct a request
-------------------

``RunRequest`` is a provider-neutral request model and can be created without
installing any provider:

.. code-block:: python

   from harnessbridge import RunRequest

   request = RunRequest(prompt="Review this repository.")
   print(request.prompt)

The same example can be run directly after installation:

.. code-block:: console

   python -c 'from harnessbridge import RunRequest; print(RunRequest(prompt="Review this repository.").prompt)'

Running a real coding harness
-----------------------------

Executing a request requires a separately installed provider extension and its
external executable or runtime. The ``hbridge`` command requires the separate
``harnessbridge-cli`` distribution. Neither the CLI host nor a provider is part
of the initial core-only release. Provider-specific installation and usage
instructions belong to the owning extension repositories.

See :doc:`/api/requests` for request models, :doc:`/api/client` for execution
through an installed provider, and :doc:`/examples/index` for core examples.
