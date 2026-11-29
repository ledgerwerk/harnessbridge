from __future__ import annotations

from pathlib import Path

import pytest
from harnessbridge_pi.utility import prepare_pi_interactive_command

import harnessbridge.config as config_module
from harnessbridge.config import (
    DEFAULT_CONFIG_FILE,
    HARNESSBRIDGE_HOME_ENV,
    LOCAL_CONFIG_DIR_NAME,
    discover_profiles,
    load_config,
    resolve_runtime_config,
    resolve_runtime_context,
)
from harnessbridge.errors import LaunchError
from harnessbridge.paths import HARNESSBRIDGE_SESSION_LEDGER_ENV


@pytest.fixture(autouse=True)
def _isolate_config_discovery(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    global_root = tmp_path / "global-config"
    monkeypatch.setenv(HARNESSBRIDGE_HOME_ENV, str(global_root))
    monkeypatch.setattr(config_module, "DEFAULT_CONFIG_ROOT", global_root)
    monkeypatch.setattr(
        config_module,
        "DEFAULT_CONFIG_FILE",
        global_root / "config.toml",
    )
    monkeypatch.chdir(tmp_path)


def _write_root_config(
    root: Path,
    *,
    default_harness: str | None = None,
    default_profiles: dict[str, str] | None = None,
    extra: str | None = None,
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    if default_harness is not None:
        lines.append(f'default_harness = "{default_harness}"')
    if default_profiles:
        if lines:
            lines.append("")
        lines.append("[default_profile]")
        for harness, profile in default_profiles.items():
            lines.append(f'{harness} = "{profile}"')
    if extra:
        if lines:
            lines.append("")
        lines.append(extra.strip())
    content = "\n".join(lines)
    path = root / "config.toml"
    path.write_text(f"{content}\n" if content else "", encoding="utf-8")
    return path


def _write_profile(root: Path, profile: str, body: str) -> Path:
    profile_dir = root / "profiles"
    profile_dir.mkdir(parents=True, exist_ok=True)
    path = profile_dir / f"{profile}.toml"
    path.write_text(f"{body.strip()}\n", encoding="utf-8")
    return path


def _write_profiled_config(
    root: Path,
    *,
    harness: str,
    profile: str,
    profile_body: str,
    extra: str | None = None,
) -> tuple[Path, Path]:
    config_file = _write_root_config(
        root,
        default_harness=harness,
        default_profiles={harness: profile},
        extra=extra,
    )
    profile_file = _write_profile(root, profile, profile_body)
    return config_file, profile_file


def test_load_config_returns_empty_when_default_file_missing(monkeypatch) -> None:
    missing_path = DEFAULT_CONFIG_FILE.parent / "missing-config.toml"
    monkeypatch.setattr("harnessbridge.config.DEFAULT_CONFIG_FILE", missing_path)

    assert load_config() == {}


def test_load_config_fails_when_explicit_file_missing(tmp_path) -> None:
    missing_path = tmp_path / "config.toml"

    with pytest.raises(LaunchError, match="Config file does not exist"):
        load_config(str(missing_path))


def test_load_config_rejects_root_harness_sections(tmp_path) -> None:
    config_file = _write_root_config(
        tmp_path,
        default_harness="codex",
        extra='[harness.codex]\nmodel = "gpt-5"\n',
    )

    with pytest.raises(
        LaunchError,
        match=r"Move run settings to profiles/<profile>\.toml",
    ):
        load_config(str(config_file))


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ('harness = "pi"\n', "Use 'default_harness' instead"),
        ('[harnesses.pi]\nmodel = "gpt-5"\n', r"\[harnesses\].*no longer supported"),
        ("[project]\n", r"Config section \[project\] is no longer supported"),
        (
            "[ingest]\nquestion_limit = 4\n",
            r"Config section \[ingest\] is no longer supported",
        ),
        ('code = "nope"\n', r"Config section \[code\] is no longer supported"),
        ('opencode = "nope"\n', r"Config section \[opencode\] is no longer supported"),
    ],
)
def test_load_config_rejects_removed_root_contracts(
    tmp_path: Path, content: str, message: str
) -> None:
    config_file = _write_root_config(tmp_path, extra=content)

    with pytest.raises(LaunchError, match=message):
        load_config(str(config_file))


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ('model = "gpt-5"\n', r"Move it to \[harness\.<name>\]\.model"),
        ('variant = "high"\n', r"Move it to \[harness\.<name>\]\.variant"),
        (
            'prompt_template_file = "templates/review.md"\n',
            r"Move it to \[harness\.<name>\]\.prompt_template_file",
        ),
    ],
)
def test_load_config_rejects_root_runtime_keys(
    tmp_path: Path, content: str, message: str
) -> None:
    config_file = _write_root_config(tmp_path, extra=content)

    with pytest.raises(LaunchError, match=message):
        load_config(str(config_file))


def test_resolve_runtime_config_uses_default_harness_and_profile(
    tmp_path: Path,
) -> None:
    config_file, profile_file = _write_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        model = "codex-config-model"
        agent_name = "review"
        variant = "high"
        cwd = "/tmp/codex"
        timeout = 60
        done_file = "/tmp/codex.done"
        prompt_template_file = "/tmp/codex-template.md"
        poll_interval_seconds = 0.5
        terminate_grace_seconds = 7
        kill_grace_seconds = 8
        thread_join_timeout_seconds = 9
        json = false

        [harness.codex.env]
        AGENT = "agent"
        SHARED = "agent"
        TOP = "top"
        """,
    )

    resolved = resolve_runtime_config(config_file=str(config_file))
    context = resolve_runtime_context(config_file=str(config_file))

    assert resolved.harness == "codex"
    assert resolved.model == "codex-config-model"
    assert resolved.agent_name == "review"
    assert resolved.variant == "high"
    assert resolved.cwd == "/tmp/codex"
    assert resolved.timeout == 60
    assert resolved.done_file == "/tmp/codex.done"
    assert resolved.prompt_template_file == "/tmp/codex-template.md"
    assert resolved.poll_interval_seconds == 0.5
    assert resolved.terminate_grace_seconds == 7.0
    assert resolved.kill_grace_seconds == 8.0
    assert resolved.thread_join_timeout_seconds == 9.0
    assert resolved.env == {"AGENT": "agent", "SHARED": "agent", "TOP": "top"}
    assert resolved.json_output is False
    assert context.merged_config.selected_profile == "review"
    assert context.discovered_config_files == (
        config_file.resolve(),
        profile_file.resolve(),
    )


def test_resolve_runtime_config_prefers_cli_values_over_profile_config(
    tmp_path: Path,
) -> None:
    config_file, _ = _write_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        model = "codex-config-model"
        agent_name = "review"
        variant = "low"
        cwd = "/tmp/codex"
        timeout = 60
        done_file = "/tmp/codex.done"
        prompt_template_file = "/tmp/codex-template.md"

        [harness.codex.env]
        AGENT = "agent"
        SHARED = "agent"
        TOP = "top"
        """,
    )

    resolved = resolve_runtime_config(
        harness="codex",
        model="gpt-4",
        agent_name="build",
        variant="high",
        cwd="/tmp/cli",
        timeout=10,
        done_file="/tmp/cli.done",
        prompt_template_file="/tmp/cli-template.md",
        env={"CLI": "cli", "SHARED": "cli"},
        json_output=False,
        config_file=str(config_file),
    )

    assert resolved.harness == "codex"
    assert resolved.model == "gpt-4"
    assert resolved.agent_name == "build"
    assert resolved.variant == "high"
    assert resolved.cwd == "/tmp/cli"
    assert resolved.timeout == 10
    assert resolved.done_file == "/tmp/cli.done"
    assert resolved.prompt_template_file == "/tmp/cli-template.md"
    assert resolved.env == {
        "AGENT": "agent",
        "CLI": "cli",
        "SHARED": "cli",
        "TOP": "top",
    }
    assert resolved.json_output is False


def test_resolve_runtime_context_explicit_profile_overrides_default_profile(
    tmp_path: Path,
) -> None:
    config_file = _write_root_config(
        tmp_path,
        default_harness="codex",
        default_profiles={"codex": "review"},
    )
    review_file = _write_profile(
        tmp_path,
        "review",
        """
        [harness.codex]
        model = "gpt-5-review"
        """,
    )
    strict_file = _write_profile(
        tmp_path,
        "strict",
        """
        [harness.codex]
        model = "gpt-5-strict"
        """,
    )

    resolved = resolve_runtime_context(
        harness="codex",
        config_profile="strict",
        config_file=str(config_file),
    )

    assert resolved.runtime_config.model == "gpt-5-strict"
    assert resolved.merged_config.selected_profile == "strict"
    assert resolved.value_source_for("config_profile") is not None
    assert resolved.value_source_for("config_profile").origin == "cli"
    assert resolved.discovered_config_files == (
        config_file.resolve(),
        strict_file.resolve(),
    )
    assert review_file.resolve() not in resolved.discovered_config_files


def test_resolve_runtime_context_tracks_default_profile_source(tmp_path: Path) -> None:
    config_file, profile_file = _write_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        model = "gpt-5"
        """,
    )

    context = resolve_runtime_context(config_file=str(config_file))

    profile_source = context.value_source_for("config_profile")
    model_source = context.value_source_for("model")

    assert profile_source is not None
    assert profile_source.origin == "config"
    assert profile_source.path == config_file.resolve()
    assert profile_source.section == "default_profile"

    assert model_source is not None
    assert model_source.origin == "config"
    assert model_source.path == profile_file.resolve()
    assert model_source.section == "harness.codex"


def test_resolve_runtime_context_rejects_missing_profile_file(tmp_path: Path) -> None:
    config_file = _write_root_config(
        tmp_path,
        default_harness="codex",
        default_profiles={"codex": "review"},
    )

    with pytest.raises(LaunchError, match="Config profile 'review' was not found"):
        resolve_runtime_context(config_file=str(config_file))


def test_resolve_runtime_context_rejects_profile_without_selected_harness(
    tmp_path: Path,
) -> None:
    config_file = _write_root_config(
        tmp_path,
        default_harness="codex",
        default_profiles={"codex": "review"},
    )
    _write_profile(
        tmp_path,
        "review",
        """
        [harness.pi]
        model = "openai/gpt-5"
        """,
    )

    with pytest.raises(
        LaunchError,
        match=r"Config profile 'review' does not define \[harness\.codex\]",
    ):
        resolve_runtime_context(config_file=str(config_file))


def test_discover_profiles_lists_supported_harnesses(tmp_path: Path) -> None:
    config_file = _write_root_config(tmp_path, default_harness="codex")
    review_file = _write_profile(
        tmp_path,
        "review",
        """
        [harness.codex]
        model = "gpt-5"

        [harness.pi]
        model = "openai/gpt-5"
        provider = "openai"
        """,
    )
    _write_profile(
        tmp_path,
        "readonly",
        """
        [harness.copilot]
        model = "gpt-5"
        """,
    )

    profiles = discover_profiles(config_file=str(config_file))

    assert [profile.name for profile in profiles] == ["readonly", "review"]
    assert profiles[1].files == (review_file.resolve(),)
    assert profiles[1].harnesses == ("codex", "pi")


def test_resolve_runtime_context_merges_profile_layers_by_root_precedence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    global_root = tmp_path / "global"
    project_root = tmp_path / "project"
    explicit_root = tmp_path / "explicit"
    local_root = project_root / LOCAL_CONFIG_DIR_NAME

    global_config = _write_root_config(
        global_root,
        default_harness="codex",
        default_profiles={"codex": "review"},
    )
    _write_profile(global_root, "review", '[harness.codex]\nmodel = "global"\n')

    local_config = _write_root_config(
        local_root,
        default_profiles={"codex": "review"},
    )
    _write_profile(local_root, "review", '[harness.codex]\nmodel = "local"\n')

    explicit_config = _write_root_config(
        explicit_root,
        default_profiles={"codex": "review"},
    )
    explicit_profile = _write_profile(
        explicit_root,
        "review",
        '[harness.codex]\nmodel = "explicit"\n',
    )

    monkeypatch.setenv(HARNESSBRIDGE_HOME_ENV, str(global_root.resolve()))
    monkeypatch.setattr(config_module, "DEFAULT_CONFIG_ROOT", global_root.resolve())
    monkeypatch.setattr(config_module, "DEFAULT_CONFIG_FILE", global_config.resolve())
    monkeypatch.chdir(project_root)

    context = resolve_runtime_context(
        harness="codex",
        config_file=str(explicit_config),
    )

    assert context.runtime_config.model == "explicit"
    assert context.value_source_for("model") is not None
    assert context.value_source_for("model").path == explicit_profile.resolve()
    assert context.discovered_config_files == (
        global_config.resolve(),
        local_config.resolve(),
        explicit_config.resolve(),
        (global_root / "profiles" / "review.toml").resolve(),
        (local_root / "profiles" / "review.toml").resolve(),
        explicit_profile.resolve(),
    )


def test_resolve_runtime_config_reads_env_policy_keys_from_profile(
    tmp_path: Path,
) -> None:
    config_file, _ = _write_profiled_config(
        tmp_path,
        harness="pi",
        profile="readonly",
        profile_body="""
        [harness.pi]
        env_policy = "allowlist"
        pass_env = ["PATH"]
        unset_env = ["OPENAI_API_KEY"]
        """,
    )

    resolved = resolve_runtime_config(harness="pi", config_file=str(config_file))

    assert resolved.env_policy == "allowlist"
    assert resolved.pass_env == ("PATH",)
    assert resolved.unset_env == ("OPENAI_API_KEY",)


def test_resolve_runtime_context_defaults_copilot_permissions_on(
    tmp_path: Path,
) -> None:
    config_file = _write_root_config(tmp_path, default_harness="copilot")

    resolved = resolve_runtime_context(config_file=str(config_file))

    assert resolved.provider.config is not None
    assert resolved.provider.config.permission_preset == "allow-all-tools"


def test_resolve_runtime_context_uses_copilot_provider_precedence_from_profile(
    tmp_path: Path,
) -> None:
    config_file, _ = _write_profiled_config(
        tmp_path,
        harness="copilot",
        profile="review",
        profile_body="""
        [harness.copilot]
        title_prefix = "base"
        permission_preset = "allow-all"
        allow_tools = ["shell(ls)"]
        add_dirs = ["../shared"]
        allow_all_paths = true
        """,
    )

    resolved = resolve_runtime_context(
        harness="copilot",
        provider_options={
            "permission_preset": "default",
            "allow_urls": ("github.com",),
        },
        config_file=str(config_file),
    )

    assert resolved.provider.config is not None
    assert resolved.provider.config.title_prefix == "base"
    assert resolved.provider.config.permission_preset is None
    assert resolved.provider.config.add_dirs == ("../shared",)
    assert resolved.provider.config.allow_all_paths is True
    assert resolved.provider.config.allow_tools == ("shell(ls)",)
    assert resolved.provider.config.allow_urls == ("github.com",)


def test_resolve_runtime_context_rejects_codex_ephemeral_config(
    tmp_path: Path,
) -> None:
    config_file, _ = _write_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        ephemeral = true
        """,
    )

    with pytest.raises(
        LaunchError,
        match="Config key 'ephemeral' is no longer supported",
    ):
        resolve_runtime_context(
            harness="codex",
            config_file=str(config_file),
        )


def test_resolve_runtime_context_rejects_code_ephemeral_config(tmp_path: Path) -> None:
    config_file, _ = _write_profiled_config(
        tmp_path,
        harness="code",
        profile="review",
        profile_body="""
        [harness.code]
        ephemeral = true
        """,
    )

    with pytest.raises(
        LaunchError,
        match="Config key 'ephemeral' is no longer supported",
    ):
        resolve_runtime_context(
            harness="code",
            config_file=str(config_file),
        )


def test_resolve_runtime_context_codex_profile_explicit() -> None:
    resolved = resolve_runtime_context(
        harness="codex",
        provider_options={"profile": "strict"},
    )

    assert resolved.provider.config is not None
    assert resolved.provider.config.profile == "strict"


def test_resolve_runtime_context_code_uses_codex_profile_explicit() -> None:
    resolved = resolve_runtime_context(
        harness="code",
        provider_options={"profile": "strict"},
    )

    assert resolved.provider.config is not None
    assert resolved.provider.config.profile == "strict"


def test_resolve_runtime_context_codex_sandbox_from_profile(tmp_path: Path) -> None:
    config_file, _ = _write_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        sandbox = "read-only"
        """,
    )

    resolved = resolve_runtime_context(
        harness="codex",
        config_file=str(config_file),
    )

    assert resolved.provider.config is not None
    assert resolved.provider.config.sandbox == "read-only"


def test_resolve_runtime_context_code_sandbox_from_profile(tmp_path: Path) -> None:
    config_file, _ = _write_profiled_config(
        tmp_path,
        harness="code",
        profile="review",
        profile_body="""
        [harness.code]
        sandbox = "read-only"
        """,
    )

    resolved = resolve_runtime_context(
        harness="code",
        config_file=str(config_file),
    )

    assert resolved.provider.config is not None
    assert resolved.provider.config.sandbox == "read-only"


def test_resolve_runtime_context_rejects_codex_options_without_codex_harness() -> None:
    with pytest.raises(
        LaunchError,
        match="Unsupported Pi provider option",
    ):
        resolve_runtime_context(
            harness="pi",
            provider_options={"sandbox": "network-disabled"},
        )


def test_resolve_runtime_context_accepts_codex_options_with_code_harness() -> None:
    resolved = resolve_runtime_context(
        harness="code",
        provider_options={
            "sandbox": "workspace-write",
            "add_dirs": ("../shared",),
            "config_overrides": {"sandbox_policy.network_access": "enabled"},
        },
    )

    assert resolved.runtime_config.harness == "code"
    assert resolved.provider.config is not None
    assert resolved.provider.config.sandbox == "workspace-write"
    assert resolved.provider.config.add_dirs == ("../shared",)
    assert resolved.provider.config.config_overrides == {
        "sandbox_policy.network_access": "enabled"
    }


def test_provider_settings_payload_returns_codex_payload_for_code() -> None:
    resolved = resolve_runtime_context(
        harness="code",
        provider_options={"sandbox": "workspace-write", "profile": "strict"},
    )

    assert config_module.provider_settings_payload(
        "code", extensions=resolved.extensions
    ) == {
        "ephemeral": True,
        "sandbox": "workspace-write",
        "profile": "strict",
    }


def test_resolve_runtime_context_uses_disable_extensions_precedence_from_profile(
    tmp_path: Path,
) -> None:
    config_file, _ = _write_profiled_config(
        tmp_path,
        harness="pi",
        profile="readonly",
        profile_body="""
        [harness.pi]
        disable_extensions = true
        """,
    )

    resolved_from_config = resolve_runtime_context(config_file=str(config_file))
    resolved_explicit = resolve_runtime_context(
        harness="pi",
        disable_extensions=False,
        config_file=str(config_file),
    )

    assert resolved_from_config.runtime_config.disable_extensions is True
    assert resolved_from_config.provider.disable_extensions is True
    assert resolved_explicit.runtime_config.disable_extensions is False
    assert resolved_explicit.provider.disable_extensions is False


def test_resolve_runtime_context_uses_shared_session_mode_precedence_from_profile(
    tmp_path: Path,
) -> None:
    config_file, _ = _write_profiled_config(
        tmp_path,
        harness="codex",
        profile="review",
        profile_body="""
        [harness.codex]
        session_mode = "harnessbridge"
        """,
    )

    resolved_from_config = resolve_runtime_context(
        harness="codex",
        config_file=str(config_file),
    )
    resolved_explicit = resolve_runtime_context(
        harness="codex",
        session_mode="native",
        config_file=str(config_file),
    )

    assert resolved_from_config.runtime_config.session_mode == "harnessbridge"
    assert resolved_from_config.provider.config is not None
    assert resolved_from_config.provider.config.ephemeral is True
    assert resolved_explicit.runtime_config.session_mode == "native"
    assert resolved_explicit.provider.config is not None
    assert resolved_explicit.provider.config.ephemeral is False


def test_resolve_runtime_context_rejects_pi_no_session_config(
    tmp_path: Path,
) -> None:
    config_file, _ = _write_profiled_config(
        tmp_path,
        harness="pi",
        profile="readonly",
        profile_body="""
        [harness.pi]
        no_session = true
        """,
    )

    with pytest.raises(
        LaunchError,
        match="Config key 'no_session' is no longer supported",
    ):
        resolve_runtime_context(
            harness="pi",
            config_file=str(config_file),
        )


def test_resolve_runtime_context_canonicalizes_pi_provider_model_from_profile(
    tmp_path: Path,
) -> None:
    config_file, _ = _write_profiled_config(
        tmp_path,
        harness="pi",
        profile="readonly",
        profile_body="""
        [harness.pi]
        model = "gpt-5"
        provider = "openai"
        """,
    )

    resolved = resolve_runtime_context(
        harness="pi",
        config_file=str(config_file),
    )

    assert resolved.runtime_config.model == "openai/gpt-5"
    assert resolved.provider.config is not None
    assert resolved.provider.config.provider == "openai"
    assert resolved.provider.config.resolved_model == "openai/gpt-5"


def test_resolve_runtime_context_rejects_conflicting_pi_provider_and_model() -> None:
    with pytest.raises(LaunchError, match="Explicit provider conflicts"):
        resolve_runtime_context(
            harness="pi",
            model="openai/gpt-5",
            provider_options={"provider": "anthropic"},
        )


def test_resolve_runtime_context_uses_pi_continue_precedence_from_cli() -> None:
    resolved = resolve_runtime_context(
        harness="pi",
        provider_options={"continue": True},
    )

    assert resolved.runtime_config.session_mode == "native"
    assert resolved.provider.config is not None
    assert resolved.provider.config.continue_last is True


def test_resolve_runtime_context_rejects_harnessbridge_with_pi_native_selector() -> (
    None
):
    with pytest.raises(
        LaunchError,
        match='Native session options require session_mode = "native"',
    ):
        resolve_runtime_context(
            harness="pi",
            session_mode="harnessbridge",
            provider_options={"resume": "session-1"},
        )


def test_resolve_runtime_context_infers_native_from_copilot_resume_selector() -> None:
    resolved = resolve_runtime_context(
        harness="copilot",
        provider_options={"resume": "session-1"},
    )

    assert resolved.runtime_config.session_mode == "native"
    assert resolved.provider.config is not None
    assert resolved.provider.config.resume == "session-1"


def test_resolve_ctx_rejects_hbridge_with_copilot_native_selector() -> None:
    with pytest.raises(
        LaunchError,
        match='Native session options require session_mode = "native"',
    ):
        resolve_runtime_context(
            harness="copilot",
            session_mode="harnessbridge",
            provider_options={"continue": True},
        )


def test_prepare_pi_interactive_command_uses_configured_session_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_file, _ = _write_profiled_config(
        tmp_path,
        harness="pi",
        profile="readonly",
        profile_body="""
        [harness.pi]
        session_dir = "/tmp/pi-sessions"
        provider = "openai"
        """,
    )
    monkeypatch.setattr(
        "harnessbridge_pi.harness.PiHarness.is_available",
        lambda self: True,
    )

    prepared = prepare_pi_interactive_command(
        messages=("/login",),
        config_file=str(config_file),
        config_profile=None,
        cwd=None,
        env=None,
        model=None,
        variant=None,
        session_mode=None,
        disable_extensions=None,
        provider=None,
        thinking=None,
        tools=None,
        no_tools=None,
        session_dir=None,
        continue_last=None,
        resume=None,
        offline=None,
    )

    assert prepared.argv == [
        "pi",
        "--provider",
        "openai",
        "--session-dir",
        "/tmp/pi-sessions",
        "/login",
    ]
    assert "--no-session" not in prepared.argv


def test_resolve_runtime_context_reads_session_ledger_settings(tmp_path: Path) -> None:
    config_file = _write_root_config(
        tmp_path,
        default_harness="codex",
        extra="""
        [session_ledger]
        enabled = false
        store_prompts = false
        store_assistant_text = false
        """,
    )

    context = resolve_runtime_context(config_file=str(config_file))

    assert context.session_ledger.enabled is False
    assert context.session_ledger.store_prompts is False
    assert context.session_ledger.store_assistant_text is False


def test_session_ledger_rejects_removed_scope_key(tmp_path: Path) -> None:
    removed_key = "toktrail_scope"
    config_file = _write_root_config(
        tmp_path,
        default_harness="codex",
        extra=f"""
        [session_ledger]
        {removed_key} = "all"
        """,
    )

    with pytest.raises(LaunchError) as excinfo:
        resolve_runtime_context(config_file=str(config_file))
    assert removed_key in str(excinfo.value)


def test_session_ledger_rejects_removed_export_key(tmp_path: Path) -> None:
    removed_key = "export_for_toktrail"
    config_file = _write_root_config(
        tmp_path,
        default_harness="codex",
        extra=f"""
        [session_ledger]
        {removed_key} = true
        """,
    )

    with pytest.raises(LaunchError) as excinfo:
        resolve_runtime_context(config_file=str(config_file))
    assert removed_key in str(excinfo.value)


def test_session_ledger_env_override_controls_enablement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config_file = _write_root_config(
        tmp_path,
        default_harness="codex",
        extra="""
        [session_ledger]
        enabled = true
        """,
    )
    monkeypatch.setenv(HARNESSBRIDGE_SESSION_LEDGER_ENV, "0")

    context = resolve_runtime_context(config_file=str(config_file))

    assert context.session_ledger.enabled is False


def test_profile_config_rejects_session_ledger_section(tmp_path: Path) -> None:
    config_file = _write_root_config(
        tmp_path,
        default_harness="codex",
        default_profiles={"codex": "review"},
    )
    _write_profile(
        tmp_path,
        "review",
        """
        [session_ledger]
        enabled = false
        """,
    )

    with pytest.raises(LaunchError, match=r"\[session_ledger\].*not supported"):
        resolve_runtime_context(config_file=str(config_file))
