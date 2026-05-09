from __future__ import annotations

import importlib
from copy import deepcopy
from pathlib import Path
from typing import Any

from harnessbridge.config.models import ConfigLayer, MergedConfig
from harnessbridge.config.schema import validate_config_data as _validate_config_data
from harnessbridge.errors import LaunchError

try:
    tomllib = importlib.import_module("tomllib")
except ModuleNotFoundError:  # pragma: no cover - exercised on Python 3.10
    tomllib = importlib.import_module("tomli")


def custom_config_root_from_env(*, custom_config_dir_env: str) -> Path | None:
    import os

    config_dir = os.environ.get(custom_config_dir_env)
    if not config_dir:
        return None
    candidate = Path(config_dir).expanduser()
    if not candidate.exists() or not candidate.is_dir():
        return None
    return candidate.resolve()


def local_config_root(cwd: Path, *, local_config_dir_name: str) -> Path | None:
    candidate = cwd / local_config_dir_name
    if not candidate.exists() or not candidate.is_dir():
        return None
    return candidate.resolve()


def load_merged_config(
    config_file: str | None,
    *,
    default_config_file: Path,
    default_config_root: Path,
    custom_config_dir_env: str,
    local_config_dir_name: str,
) -> MergedConfig:
    launch_cwd = Path.cwd().resolve()
    global_root = default_config_root.resolve()
    custom_root = custom_config_root_from_env(
        custom_config_dir_env=custom_config_dir_env
    )
    project_root = local_config_root(
        launch_cwd, local_config_dir_name=local_config_dir_name
    )
    layers: list[ConfigLayer] = []

    if default_config_file.exists():
        layers.append(_load_config_layer("global", global_root, default_config_file))

    if custom_root is not None:
        custom_file = custom_root / "config.toml"
        if custom_file.exists():
            layers.append(_load_config_layer("custom", custom_root, custom_file))

    if project_root is not None:
        local_file = project_root / "config.toml"
        if local_file.exists():
            layers.append(_load_config_layer("local", project_root, local_file))

    explicit_config_path: Path | None = None
    if config_file is not None:
        explicit_config_path = Path(config_file).expanduser().resolve()
        layers.append(
            _load_config_layer(
                "explicit",
                explicit_config_path.parent,
                explicit_config_path,
            )
        )

    primary_root = _determine_primary_root(
        explicit_config_path=explicit_config_path,
        local_root=project_root,
        custom_root=custom_root,
        global_root=global_root,
    )
    return merge_config_layers(layers, primary_root=primary_root)


def merge_config_layers(
    layers: list[ConfigLayer] | tuple[ConfigLayer, ...],
    *,
    primary_root: Path | None,
) -> MergedConfig:
    merged_data: dict[str, Any] = {}
    source_map: dict[tuple[str, ...], Path] = {}
    for layer in layers:
        merged_data = _merge_dicts(
            merged_data,
            layer.data,
            source_map=source_map,
            source=layer.config_file,
        )
    return MergedConfig(
        data=merged_data,
        layers=tuple(layers),
        primary_root=primary_root,
        source_map=source_map,
    )


def _determine_primary_root(
    *,
    explicit_config_path: Path | None,
    local_root: Path | None,
    custom_root: Path | None,
    global_root: Path,
) -> Path:
    if explicit_config_path is not None:
        return explicit_config_path.parent.resolve()
    if local_root is not None:
        return local_root
    if custom_root is not None:
        return custom_root
    return global_root


def _load_config_layer(name: str, root: Path, config_path: Path) -> ConfigLayer:
    if not config_path.exists():
        raise LaunchError(f"Config file does not exist: {config_path}")
    try:
        contents = config_path.read_text(encoding="utf-8")
        data = tomllib.loads(contents)
    except tomllib.TOMLDecodeError as exc:
        raise LaunchError(f"Failed to parse config file {config_path}: {exc}") from exc
    except OSError as exc:
        raise LaunchError(f"Failed to read config file {config_path}: {exc}") from exc

    if not isinstance(data, dict):
        raise LaunchError(f"Config file must contain a TOML table: {config_path}")
    _validate_config_data(data, config_path)
    return ConfigLayer(
        name=name,
        root=root.resolve(),
        config_file=config_path.resolve(),
        data=data,
    )


def _merge_dicts(
    base: dict[str, Any],
    override: dict[str, Any],
    *,
    source_map: dict[tuple[str, ...], Path],
    source: Path,
    prefix: tuple[str, ...] = (),
) -> dict[str, Any]:
    result = deepcopy(base)
    for key, override_value in override.items():
        path = prefix + (key,)
        existing_value = result.get(key)
        if isinstance(existing_value, dict) and isinstance(override_value, dict):
            result[key] = _merge_dicts(
                existing_value,
                override_value,
                source_map=source_map,
                source=source,
                prefix=path,
            )
            continue
        if isinstance(override_value, dict):
            copied_value = deepcopy(override_value)
            result[key] = copied_value
            _record_source_paths(
                copied_value,
                path=path,
                source_map=source_map,
                source=source,
            )
            continue
        result[key] = override_value
        source_map[path] = source
    return result


def _record_source_paths(
    value: Any,
    *,
    path: tuple[str, ...],
    source_map: dict[tuple[str, ...], Path],
    source: Path,
) -> None:
    if isinstance(value, dict):
        for entry_key, entry_value in value.items():
            _record_source_paths(
                entry_value,
                path=path + (entry_key,),
                source_map=source_map,
                source=source,
            )
        return
    source_map[path] = source
