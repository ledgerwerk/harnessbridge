from __future__ import annotations

from pathlib import Path
from typing import Any

from harnessbridge.config.discovery import (
    custom_config_root_from_env as _custom_config_root_from_env,
)
from harnessbridge.config.discovery import (
    discover_profiles as _discover_profiles,
)
from harnessbridge.config.discovery import (
    load_merged_config as _load_merged_config,
)
from harnessbridge.config.discovery import local_config_root as _local_config_root
from harnessbridge.config.discovery import merge_config_layers
from harnessbridge.config.discovery import PROFILE_DIR_NAME
from harnessbridge.config.discovery import validate_profile_name
from harnessbridge.config.models import (
    ConfigLayer,
    HarnessExtensions,
    MergedConfig,
    ProfileInfo,
    ResolvedRuntimeContext,
    RuntimeConfig,
)
from harnessbridge.config.resolver import (
    provider_settings_payload,
    resolve_runtime_config,
)
from harnessbridge.config.resolver import resolve_runtime_context, value_source_to_dict

DEFAULT_CONFIG_ROOT = Path("~/.config/harnessbridge").expanduser()
DEFAULT_CONFIG_FILE = DEFAULT_CONFIG_ROOT / "config.toml"
CUSTOM_CONFIG_DIR_ENV = "HARNESSBRIDGE_CONFIG_DIR"
LOCAL_CONFIG_DIR_NAME = ".harnessbridge"


def default_global_config_root() -> Path:
    return DEFAULT_CONFIG_ROOT


def custom_config_root_from_env() -> Path | None:
    return _custom_config_root_from_env(custom_config_dir_env=CUSTOM_CONFIG_DIR_ENV)


def local_config_root(cwd: Path) -> Path | None:
    return _local_config_root(cwd, local_config_dir_name=LOCAL_CONFIG_DIR_NAME)


def load_config(config_file: str | None = None) -> dict[str, Any]:
    return load_merged_config(config_file).data


def load_merged_config(
    config_file: str | None = None,
    *,
    config_profile: str | None = None,
    harness: str | None = None,
) -> MergedConfig:
    return _load_merged_config(
        config_file,
        default_config_file=DEFAULT_CONFIG_FILE,
        default_config_root=DEFAULT_CONFIG_ROOT,
        custom_config_dir_env=CUSTOM_CONFIG_DIR_ENV,
        local_config_dir_name=LOCAL_CONFIG_DIR_NAME,
        config_profile=config_profile,
        harness=harness,
    )


def discover_profiles(*, config_file: str | None = None) -> tuple[ProfileInfo, ...]:
    return _discover_profiles(
        config_file=config_file,
        default_config_file=DEFAULT_CONFIG_FILE,
        default_config_root=DEFAULT_CONFIG_ROOT,
        custom_config_dir_env=CUSTOM_CONFIG_DIR_ENV,
        local_config_dir_name=LOCAL_CONFIG_DIR_NAME,
    )


__all__ = [
    "CUSTOM_CONFIG_DIR_ENV",
    "ConfigLayer",
    "DEFAULT_CONFIG_FILE",
    "DEFAULT_CONFIG_ROOT",
    "HarnessExtensions",
    "LOCAL_CONFIG_DIR_NAME",
    "MergedConfig",
    "PROFILE_DIR_NAME",
    "ProfileInfo",
    "ResolvedRuntimeContext",
    "RuntimeConfig",
    "custom_config_root_from_env",
    "default_global_config_root",
    "discover_profiles",
    "load_config",
    "load_merged_config",
    "local_config_root",
    "merge_config_layers",
    "provider_settings_payload",
    "resolve_runtime_config",
    "resolve_runtime_context",
    "validate_profile_name",
    "value_source_to_dict",
]
