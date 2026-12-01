from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


ROOT = Path(__file__).resolve().parents[2]
PROVIDERS = {
    "pi": ("harnessbridge-pi", "harnessbridge_pi"),
    "codex": ("harnessbridge-codex", "harnessbridge_codex"),
    "opencode": ("harnessbridge-opencode", "harnessbridge_opencode"),
    "copilot": ("harnessbridge-copilot", "harnessbridge_copilot"),
    "custom": ("harnessbridge-custom", "harnessbridge_custom"),
}
PROVIDER_MODULES = {module for _, module in PROVIDERS.values()}
TERMINAL_MODULES = {"typer", "prompt_toolkit"}


def _import_modules(source_root: Path) -> set[str]:
    imported: set[str] = set()
    for source in source_root.rglob("*.py"):
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
    return imported


def _imports(source_root: Path) -> set[str]:
    return {module.split(".", maxsplit=1)[0] for module in _import_modules(source_root)}


def _provider_source_root(package_root: Path, module: str) -> Path:
    candidates = (package_root / module, package_root / "src" / module)
    source_roots = [candidate for candidate in candidates if candidate.is_dir()]
    assert len(source_roots) == 1
    return source_roots[0]


def _documented_extension_imports() -> set[str]:
    documentation = (ROOT / "docs" / "extending" / "adapters.rst").read_text(
        encoding="utf-8"
    )
    contract = documentation.split("0.1.x extension import contract", maxsplit=1)[1]
    return set(
        re.findall(
            r"^   (harnessbridge(?:\.[A-Za-z_]\w*)*)$",
            contract,
            re.MULTILINE,
        )
    )


def _package_metadata(path: Path) -> dict[str, object]:
    return tomllib.loads((path / "pyproject.toml").read_text(encoding="utf-8"))


def test_core_has_no_provider_or_terminal_imports() -> None:
    core_imports = _imports(ROOT / "harnessbridge")
    assert not (core_imports & PROVIDER_MODULES)
    assert not (ROOT / "harnessbridge" / "_packaged_owner.py").exists()
    assert not (core_imports & TERMINAL_MODULES)

    metadata = _package_metadata(ROOT)
    project = metadata["project"]
    dependencies = " ".join(project.get("dependencies", ())).lower()
    assert "typer" not in dependencies
    assert "prompt-toolkit" not in dependencies
    assert not any(
        distribution in dependencies for distribution, _ in PROVIDERS.values()
    )


def test_provider_distributions_have_independent_entrypoints_and_imports() -> None:
    for provider, (distribution, module) in PROVIDERS.items():
        package_root = ROOT.parent / distribution
        source_root = _provider_source_root(package_root, module)
        metadata = _package_metadata(package_root)["project"]
        assert metadata["name"] == distribution
        assert "harnessbridge" in " ".join(metadata.get("dependencies", ()))
        provider_entrypoints = metadata["entry-points"]["harnessbridge.providers"]
        assert provider in provider_entrypoints
        assert provider in metadata["entry-points"]["harnessbridge.cli"]

        imports = _imports(source_root)
        assert not (imports & (PROVIDER_MODULES - {module}))


def test_first_party_extensions_use_documented_core_imports() -> None:
    allowed_imports = _documented_extension_imports()
    assert allowed_imports

    for distribution, module in PROVIDERS.values():
        source_root = _provider_source_root(ROOT.parent / distribution, module)
        core_imports = {
            imported
            for imported in _import_modules(source_root)
            if imported == "harnessbridge" or imported.startswith("harnessbridge.")
        }
        assert core_imports <= allowed_imports, (
            f"{distribution}: {core_imports - allowed_imports}"
        )


def test_cli_mounts_registered_extensions_dynamically() -> None:
    cli_repository = ROOT.parent / "harnessbridge-cli"
    cli_root = cli_repository / "harnessbridge_cli"
    assert cli_root.is_dir()
    assert not (cli_repository / "src" / "harnessbridge_cli").exists()
    registry = (cli_root / "registry.py").read_text(encoding="utf-8")
    root_module = (cli_root / "root.py").read_text(encoding="utf-8")

    assert 'entry_points(group="harnessbridge.cli")' in registry
    assert "register_cli_extensions(app)" in root_module


def test_core_provider_dispatch_uses_registry_lookup() -> None:
    registry = (ROOT / "harnessbridge" / "plugins" / "registry.py").read_text(
        encoding="utf-8"
    )
    adapters = (ROOT / "harnessbridge" / "adapters" / "__init__.py").read_text(
        encoding="utf-8"
    )

    assert '"harnessbridge.providers"' in registry
    assert '"harnessbridge.adapters"' in registry
    assert "return get_plugin(name).harness_factory()" in registry
    assert "registry_get_harness(name)" in adapters
