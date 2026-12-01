from __future__ import annotations

import py_compile
from pathlib import Path


def test_python_examples_compile() -> None:
    root = Path(__file__).resolve().parents[1] / "examples"
    for path in sorted(root.rglob("*.py")):
        py_compile.compile(str(path), doraise=True)
