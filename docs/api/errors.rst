Errors
======

.. currentmodule:: harnessbridge.errors

All exceptions inherit from :class:`HarnessError`.

.. autoexception:: HarnessError
.. autoexception:: LaunchError
.. autoexception:: InvalidPromptError
.. autoexception:: HarnessNotInstalledError
.. autoexception:: UnsupportedHarnessError
.. autoexception:: UnsupportedCapabilityError

Hierarchy:

.. code-block:: text

   HarnessError
   └── LaunchError
       ├── InvalidPromptError
       ├── HarnessNotInstalledError
       ├── UnsupportedHarnessError
       └── UnsupportedCapabilityError
