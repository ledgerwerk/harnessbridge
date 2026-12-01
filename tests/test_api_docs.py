from __future__ import annotations

import ast
import re
from pathlib import Path


def _table_cells(line: str) -> list[str]:
    text = line.strip()
    if not text.startswith("|") or not text.endswith("|"):
        return []
    cells: list[str] = []
    current: list[str] = []
    escape = False
    for char in text[1:]:
        if escape:
            current.append(char)
            escape = False
            continue
        if char == "\\":
            escape = True
            continue
        if char == "|":
            cells.append("".join(current).strip())
            current = []
            continue
        current.append(char)
    return cells


def _is_separator_row(cells: list[str]) -> bool:
    if not cells:
        return False
    for cell in cells:
        stripped = cell.replace("-", "").replace(":", "").strip()
        if stripped:
            return False
    return True


def test_api_markdown_tables_have_consistent_column_counts() -> None:
    lines = Path("API.md").read_text(encoding="utf-8").splitlines()
    index = 0

    while index < len(lines) - 1:
        header_cells = _table_cells(lines[index])
        if not header_cells:
            index += 1
            continue
        separator_cells = _table_cells(lines[index + 1])
        if not _is_separator_row(separator_cells):
            index += 1
            continue

        expected_cols = len(header_cells)
        assert len(separator_cells) == expected_cols

        row = index + 2
        while row < len(lines):
            cells = _table_cells(lines[row])
            if not cells:
                break
            assert len(cells) == expected_cols
            row += 1
        index = row


def test_api_docs_include_spec_and_metadata_contracts() -> None:
    api_md = Path("API.md").read_text(encoding="utf-8")

    assert "HarnessRunSpec" in api_md
    assert "runtime_kwargs_from_spec" in api_md
    assert "ToolPolicy" in api_md
    assert "ExtensionPolicy" in api_md
    assert "HarnessClient.from_spec(spec)" in api_md
    assert "HarnessClient.run_spec(spec, prompt)" in api_md
    assert "`RunRequest.metadata` and `HarnessRunSpec.metadata`" in api_md
    assert "`metadata`" in api_md and "`usage_raw`" in api_md
    assert "to_prompt_completion_dict()" in api_md


def _top_level_public_exports() -> set[str]:
    init_tree = ast.parse(Path("harnessbridge/__init__.py").read_text(encoding="utf-8"))
    exported: list[str] | None = None
    for node in init_tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == "__all__":
                exported = ast.literal_eval(node.value)
    assert exported is not None
    return set(exported) - {"__version__"}


def test_top_level_exports_are_classified_in_api_and_sphinx_reference() -> None:
    exported = _top_level_public_exports()

    api_md = Path("API.md").read_text(encoding="utf-8")
    markdown_inventory = api_md.split("Stable top-level symbols:", 1)[1]
    markdown_inventory = markdown_inventory.lstrip("\n").split("\n\n", 1)[0]
    markdown_symbols = re.findall(
        r"^\|\s*`([^`]+)`\s*\|", markdown_inventory, re.MULTILINE
    )

    sphinx_index = Path("docs/api/index.rst").read_text(encoding="utf-8")
    sphinx_symbols = re.findall(r"^\s+\* - ``([^`]+)``\s*$", sphinx_index, re.MULTILINE)

    for label, symbols in (
        ("API.md", markdown_symbols),
        ("Sphinx API reference", sphinx_symbols),
    ):
        assert len(symbols) == len(set(symbols)), f"duplicate {label} exports"
        assert set(symbols) == exported, (
            f"{label} export mismatch: "
            f"missing={sorted(exported - set(symbols))}, "
            f"extra={sorted(set(symbols) - exported)}"
        )


def test_readme_public_import_list_matches_all() -> None:
    init_tree = ast.parse(Path("harnessbridge/__init__.py").read_text(encoding="utf-8"))
    exported: list[str] | None = None
    for node in init_tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == "__all__":
                exported = ast.literal_eval(node.value)

    assert exported is not None

    readme = Path("README.md").read_text(encoding="utf-8")
    match = re.search(
        r"Stable imports for application code:\n\n```python\n"
        r"from harnessbridge import \(\n(?P<body>.*?)\)\n```",
        readme,
        re.DOTALL,
    )
    assert match is not None

    documented = [
        line.strip().rstrip(",")
        for line in match.group("body").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert documented == exported
