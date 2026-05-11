Contributing
============

Contributions are welcome. Please open an issue first to discuss what you would like to change.

Development setup
-----------------

.. code-block:: bash

   git clone https://github.com/holgern/harnessbridge.git
   cd harnessbridge
   pip install -e ".[dev,rich]"

Running checks
--------------

.. code-block:: bash

   # Lint
   ruff check .

   # Type check
   mypy harnessbridge

   # Tests
   pytest

Building docs
-------------

.. code-block:: bash

   cd docs
   make html

Or use live reload during editing:

.. code-block:: bash

   cd docs
   make livehtml
