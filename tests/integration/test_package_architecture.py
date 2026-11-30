from __future__ import annotations

import ast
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


def _imports(source_root: Path) -> set[str]:
    imported: set[str] = set()
    for source in source_root.rglob("*.py"):
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(
                    alias.name.split(".", maxsplit=1)[0] for alias in node.names
                )
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".", maxsplit=1)[0])
    return imported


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
        source_root = package_root / module
        legacy_source_root = package_root / "src" / module
        assert source_root.is_dir()
        assert not legacy_source_root.exists()
        metadata = _package_metadata(package_root)["project"]
        assert metadata["name"] == distribution
        assert "harnessbridge" in " ".join(metadata.get("dependencies", ()))
        provider_entrypoints = metadata["entry-points"]["harnessbridge.providers"]
        assert provider in provider_entrypoints
        assert provider in metadata["entry-points"]["harnessbridge.cli"]

        imports = _imports(source_root)
        assert not (imports & (PROVIDER_MODULES - {module}))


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
