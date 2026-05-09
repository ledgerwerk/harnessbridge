from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def ensure_package_src_on_path(package_name: str) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    package_src = repo_root / "packages" / package_name / "src"
    package_src_text = str(package_src)
    matrix_payload = os.environ.get("RUNTILDONE_INSTALL_MATRIX")
    if matrix_payload:
        selected_paths = {
            str(Path(item).resolve())
            for item in json.loads(matrix_payload).get("sys_path", [])
        }
        if str(package_src.resolve()) not in selected_paths:
            return
    if package_src.is_dir() and package_src_text not in sys.path:
        sys.path.insert(0, package_src_text)
