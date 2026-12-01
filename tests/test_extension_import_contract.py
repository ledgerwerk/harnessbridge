from __future__ import annotations

import importlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_documented_extension_import_modules_are_importable() -> None:
    documentation = (ROOT / "docs" / "extending" / "adapters.rst").read_text(
        encoding="utf-8"
    )
    contract = documentation.split("0.1.x extension import contract", maxsplit=1)[1]
    modules = set(
        re.findall(
            r"^   (harnessbridge(?:\.[A-Za-z_]\w*)*)$",
            contract,
            re.MULTILINE,
        )
    )

    assert modules
    for module in modules:
        importlib.import_module(module)
