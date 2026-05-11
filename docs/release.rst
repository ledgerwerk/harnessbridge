Release process
===============

Release checklist:

- Fixtures present
- ``pytest -q``
- ``ruff check .``
- ``ruff format --check .``
- ``mypy harnessbridge``
- ``python -m build``
- ``twine check dist/*``
- ``sphinx-build -W -b html docs docs/_build/html``
- README examples manually verified
- ``hbridge doctor`` manually verified
- ``hbridge <provider> run --dry-run`` manually verified for each provider
- Version tag created
- GitHub release notes written

The repository root ``RELEASE.md`` tracks the same list in checkbox form.

