Installation
============

Install the provider-neutral core from PyPI:

.. code-block:: console

   python -m pip install harnessbridge

The core package supports Python 3.10 and newer. It provides the Python runtime,
configuration, plugin contracts, and provider discovery. It does not install a
provider implementation or the ``hbridge`` terminal application.

Core requirements
-----------------

- Python 3.10 or newer
- ``harnessbridge``

Requirements for executing a real coding harness
-------------------------------------------------

A real run also requires all of the following:

- a compatible HarnessBridge provider extension;
- that provider's external executable or runtime;
- any provider-specific credentials and configuration.

The CLI host is a separate distribution, ``harnessbridge-cli``. Installing only
``harnessbridge`` does not provide ``hbridge`` or any provider. Provider
and CLI packages are planned as independent releases and are documented by
their owning repositories.
