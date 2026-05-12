from __future__ import annotations

import importlib
import re
from collections.abc import Sequence
from copy import deepcopy
from pathlib import Path
from typing import Any

from harnessbridge.config.models import ConfigLayer, MergedConfig, ProfileInfo
from harnessbridge.config.schema import (
    validate_base_config_data as _validate_base_config_data,
)
from harnessbridge.config.schema import (
    validate_profile_config_data as _validate_profile_config_data,
)
from harnessbridge.config.validation import optional_string as _optional_string
from harnessbridge.errors import LaunchError

try:
    tomllib = importlib.import_module("tomllib")
except ModuleNotFoundError:  # pragma: no cover - exercised on Python 3.10
    tomllib = importlib.import_module("tomli")

PROFILE_DIR_NAME = "profiles"
PROFILE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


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


def validate_profile_name(profile: str) -> str:
    if PROFILE_NAME_RE.fullmatch(profile):
        return profile
    raise LaunchError(
        f"Invalid config profile name {profile!r}. "
        "Use letters, numbers, dot, underscore, or dash."
    )


def profile_file_for_root(root: Path, profile: str) -> Path:
    validated = validate_profile_name(profile)
    return root / PROFILE_DIR_NAME / f"{validated}.toml"


def load_merged_config(
    config_file: str | None,
    *,
    default_config_file: Path,
    default_config_root: Path,
    custom_config_dir_env: str,
    local_config_dir_name: str,
    config_profile: str | None = None,
    harness: str | None = None,
) -> MergedConfig:
    base_layers, primary_root, roots = load_base_config_layers(
        config_file,
        default_config_file=default_config_file,
        default_config_root=default_config_root,
        custom_config_dir_env=custom_config_dir_env,
        local_config_dir_name=local_config_dir_name,
    )
    base_merged = merge_config_layers(base_layers, primary_root=primary_root)
    selected_harness = harness or _optional_string(base_merged.data, "default_harness")
    selected_profile = _selected_profile_name(
        explicit_profile=config_profile,
        selected_harness=selected_harness,
        base_config=base_merged.data,
    )
    if selected_profile is None:
        return base_merged

    profile_layers = load_profile_layers(selected_profile, roots=roots)
    if not profile_layers:
        raise LaunchError(
            f"Config profile {selected_profile!r} was not found. Expected "
            f"{PROFILE_DIR_NAME}/{selected_profile}.toml under discovered config roots."
        )

    merged = merge_config_layers(
        [*base_layers, *profile_layers],
        primary_root=primary_root,
        selected_profile=selected_profile,
        profile_layers=tuple(profile_layers),
    )
    if (
        selected_harness is not None
        and not _profile_defines_harness(merged.data, selected_harness)
    ):
        raise LaunchError(
            f"Config profile {selected_profile!r} does not define "
            f"[harness.{selected_harness}]."
        )
    return merged


def load_base_config_layers(
    config_file: str | None,
    *,
    default_config_file: Path,
    default_config_root: Path,
    custom_config_dir_env: str,
    local_config_dir_name: str,
) -> tuple[list[ConfigLayer], Path | None, list[tuple[str, Path]]]:
    launch_cwd = Path.cwd().resolve()
    global_root = default_config_root.resolve()
    custom_root = custom_config_root_from_env(
        custom_config_dir_env=custom_config_dir_env
    )
    project_root = local_config_root(
        launch_cwd,
        local_config_dir_name=local_config_dir_name,
    )
    explicit_config_path: Path | None = None
    if config_file is not None:
        explicit_config_path = Path(config_file).expanduser().resolve()

    roots = _candidate_roots(
        global_root=global_root,
        custom_root=custom_root,
        local_root=project_root,
        explicit_root=(
            explicit_config_path.parent if explicit_config_path is not None else None
        ),
    )
    layers: list[ConfigLayer] = []

    if default_config_file.exists():
        layers.append(
            _load_base_config_layer("global", global_root, default_config_file)
        )

    if custom_root is not None:
        custom_file = custom_root / "config.toml"
        if custom_file.exists():
            layers.append(_load_base_config_layer("custom", custom_root, custom_file))

    if project_root is not None:
        local_file = project_root / "config.toml"
        if local_file.exists():
            layers.append(_load_base_config_layer("local", project_root, local_file))

    if explicit_config_path is not None:
        layers.append(
            _load_base_config_layer(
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
    return layers, primary_root, roots


def load_profile_layers(
    profile: str,
    *,
    roots: Sequence[tuple[str, Path]],
) -> list[ConfigLayer]:
    validated = validate_profile_name(profile)
    layers: list[ConfigLayer] = []
    for root_name, root_path in roots:
        config_path = profile_file_for_root(root_path, validated)
        if config_path.exists():
            layers.append(
                _load_profile_layer(
                    f"{root_name}:profile:{validated}",
                    root_path,
                    config_path,
                )
            )
    return layers


def discover_profiles(
    *,
    config_file: str | None,
    default_config_file: Path,
    default_config_root: Path,
    custom_config_dir_env: str,
    local_config_dir_name: str,
) -> tuple[ProfileInfo, ...]:
    _, _, roots = load_base_config_layers(
        config_file,
        default_config_file=default_config_file,
        default_config_root=default_config_root,
        custom_config_dir_env=custom_config_dir_env,
        local_config_dir_name=local_config_dir_name,
    )
    layers_by_profile: dict[str, list[ConfigLayer]] = {}
    for root_name, root_path in roots:
        profile_dir = root_path / PROFILE_DIR_NAME
        if not profile_dir.exists() or not profile_dir.is_dir():
            continue
        for profile_file in sorted(profile_dir.glob("*.toml")):
            try:
                profile_name = validate_profile_name(profile_file.stem)
            except LaunchError:
                continue
            layer = _load_profile_layer(
                f"{root_name}:profile:{profile_name}",
                root_path,
                profile_file,
            )
            layers_by_profile.setdefault(profile_name, []).append(layer)

    infos: list[ProfileInfo] = []
    for profile_name in sorted(layers_by_profile):
        layers = layers_by_profile[profile_name]
        merged = merge_config_layers(layers, primary_root=None)
        harnesses = merged.data.get("harness")
        supported_harnesses = (
            tuple(
                sorted(
                    name
                    for name in harnesses
                    if isinstance(name, str)
                )
            )
            if isinstance(harnesses, dict)
            else ()
        )
        infos.append(
            ProfileInfo(
                name=profile_name,
                files=tuple(layer.config_file for layer in layers),
                harnesses=supported_harnesses,
            )
        )
    return tuple(infos)


def merge_config_layers(
    layers: list[ConfigLayer] | tuple[ConfigLayer, ...],
    *,
    primary_root: Path | None,
    selected_profile: str | None = None,
    profile_layers: tuple[ConfigLayer, ...] = (),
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
        selected_profile=selected_profile,
        profile_layers=profile_layers,
    )


def _candidate_roots(
    *,
    global_root: Path,
    custom_root: Path | None,
    local_root: Path | None,
    explicit_root: Path | None,
) -> list[tuple[str, Path]]:
    roots: list[tuple[str, Path]] = []
    seen: set[Path] = set()

    def add_root(name: str, root: Path | None) -> None:
        if root is None or not root.exists() or not root.is_dir():
            return
        resolved = root.resolve()
        if resolved in seen:
            return
        seen.add(resolved)
        roots.append((name, resolved))

    add_root("global", global_root)
    add_root("custom", custom_root)
    add_root("local", local_root)
    add_root("explicit", explicit_root)
    return roots


def _selected_profile_name(
    *,
    explicit_profile: str | None,
    selected_harness: str | None,
    base_config: dict[str, Any],
) -> str | None:
    if explicit_profile is not None:
        return validate_profile_name(explicit_profile)
    if selected_harness is None:
        return None
    default_profiles = base_config.get("default_profile")
    if not isinstance(default_profiles, dict):
        return None
    selected_profile = default_profiles.get(selected_harness)
    if not isinstance(selected_profile, str):
        return None
    return validate_profile_name(selected_profile)


def _profile_defines_harness(data: dict[str, Any], harness: str) -> bool:
    harnesses = data.get("harness")
    if not isinstance(harnesses, dict):
        return False
    return isinstance(harnesses.get(harness), dict)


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


def _load_base_config_layer(name: str, root: Path, config_path: Path) -> ConfigLayer:
    data = _read_config_data(config_path)
    _validate_base_config_data(data, config_path)
    return ConfigLayer(
        name=name,
        root=root.resolve(),
        config_file=config_path.resolve(),
        data=data,
    )


def _load_profile_layer(name: str, root: Path, config_path: Path) -> ConfigLayer:
    data = _read_config_data(config_path)
    _validate_profile_config_data(data, config_path)
    return ConfigLayer(
        name=name,
        root=root.resolve(),
        config_file=config_path.resolve(),
        data=data,
    )


def _read_config_data(config_path: Path) -> dict[str, Any]:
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
    return data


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
