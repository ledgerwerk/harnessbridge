Contributing
============

Contributions are welcome. Discuss larger changes with the maintainers before
opening a pull request.

Development setup
-----------------

The core repository is ``https://github.com/ledgerwerk/harnessbridge``. The
split workspace uses sibling checkouts for the CLI and provider extensions.
Install the core development and documentation tools with:

.. code-block:: console

   python -m pip install -e ".[dev,docs]"

The deterministic core suite does not launch provider executables:

.. code-block:: console

   python -m pytest -q -m core
   python -m ruff check --no-fix .
   python -m ruff format --check .
   python -m mypy harnessbridge
   python -m sphinx -W -b html docs build/docs

The ``integration`` tests and ``scripts/release_check.py`` require the complete
seven-repository workspace. See :doc:`release` for its layout, setup, and
release gates. Provider checks that need live executables, credentials, or
network access are explicit environment-specific tests and are not part of
normal core CI.
