from __future__ import annotations

from pathlib import Path

from harnessbridge.paths import (
    HARNESSBRIDGE_HOME_ENV,
    commands_dir,
    config_file,
    display_path,
    harnessbridge_home,
    prompts_dir,
    session_index_path,
    session_runs_dir,
    sessions_dir,
)


def test_harnessbridge_home_defaults_to_dot_harnessbridge(monkeypatch) -> None:
    monkeypatch.delenv(HARNESSBRIDGE_HOME_ENV, raising=False)

    assert harnessbridge_home() == Path("~/.harnessbridge").expanduser()
    assert config_file() == Path("~/.harnessbridge/config.toml").expanduser()
    assert commands_dir() == Path("~/.harnessbridge/commands").expanduser()
    assert prompts_dir() == Path("~/.harnessbridge/prompts").expanduser()
    assert sessions_dir() == Path("~/.harnessbridge/sessions").expanduser()
    assert session_runs_dir() == Path("~/.harnessbridge/sessions/runs").expanduser()
    assert (
        session_index_path()
        == Path("~/.harnessbridge/sessions/index.jsonl").expanduser()
    )


def test_harnessbridge_home_honors_environment_override(
    monkeypatch, tmp_path: Path
) -> None:
    home = tmp_path / "custom-home"
    monkeypatch.setenv(HARNESSBRIDGE_HOME_ENV, str(home))

    assert harnessbridge_home() == home.resolve()
    assert config_file() == home.resolve() / "config.toml"
    assert prompts_dir() == home.resolve() / "prompts"
    assert sessions_dir() == home.resolve() / "sessions"


def test_display_path_prefers_tilde_for_home_relative_paths(monkeypatch) -> None:
    fake_home = Path("/tmp/fake-home")
    monkeypatch.setattr(Path, "home", staticmethod(lambda: fake_home))

    assert (
        display_path(fake_home / ".harnessbridge" / "sessions")
        == "~/.harnessbridge/sessions"
    )
    assert display_path("/var/tmp/harnessbridge") == "/var/tmp/harnessbridge"
