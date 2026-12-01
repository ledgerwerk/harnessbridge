from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from harnessbridge.config import load_config, resolve_runtime_context
from harnessbridge.errors import LaunchError


def test_config_loader_reads_default_harness_and_profile_without_extension(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        'default_harness = "fake"\n\n[default_profile]\nfake = "review"\n',
        encoding="utf-8",
    )
    profiles = tmp_path / "profiles"
    profiles.mkdir()
    (profiles / "review.toml").write_text(
        '[harness.fake]\nmodel = "fixture-model"\ntimeout = 30\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "harnessbridge.config.resolver.get_plugin",
        lambda name: SimpleNamespace(config=None),
    )

    resolved = resolve_runtime_context(config_file=str(config_file))

    assert resolved.runtime_config.harness == "fake"
    assert resolved.runtime_config.model == "fixture-model"
    assert resolved.runtime_config.timeout == 30
    assert resolved.merged_config.selected_profile == "review"
    assert resolved.discovered_config_files == (
        config_file.resolve(),
        (profiles / "review.toml").resolve(),
    )


def test_explicit_missing_config_file_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(LaunchError, match="Config file does not exist"):
        load_config(str(tmp_path / "missing.toml"))


def test_removed_root_runtime_config_key_is_rejected(tmp_path: Path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text('model = "fixture-model"\n', encoding="utf-8")

    with pytest.raises(LaunchError, match=r"Move it to \[harness\.<name>\]\.model"):
        load_config(str(config_file))
