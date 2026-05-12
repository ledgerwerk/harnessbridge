from __future__ import annotations

from pathlib import Path

import pytest

from harnessbridge.config import (
    DEFAULT_CONFIG_FILE,
    load_config,
    load_merged_config,
    resolve_runtime_config,
    resolve_runtime_context,
)
from harnessbridge.errors import LaunchError


def test_load_config_returns_empty_when_default_file_missing(monkeypatch) -> None:
    missing_path = DEFAULT_CONFIG_FILE.parent / "missing-config.toml"
    monkeypatch.setattr("harnessbridge.config.DEFAULT_CONFIG_FILE", missing_path)

    assert load_config() == {}


def test_load_config_fails_when_explicit_file_missing(tmp_path) -> None:
    missing_path = tmp_path / "config.toml"

    with pytest.raises(LaunchError, match="Config file does not exist"):
        load_config(str(missing_path))


def test_resolve_runtime_config_prefers_cli_values_over_config(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "copilot"',
                "",
                "[harness.codex]",
                'model = "codex-config-model"',
                'agent_name = "review"',
                'variant = "low"',
                'cwd = "/tmp/codex"',
                "timeout = 60",
                'done_file = "/tmp/codex.done"',
                'prompt_template_file = "/tmp/codex-template.md"',
                "poll_interval_seconds = 0.5",
                "terminate_grace_seconds = 7",
                "kill_grace_seconds = 8",
                "thread_join_timeout_seconds = 9",
                'env = { AGENT = "agent", SHARED = "agent", TOP = "top" }',
                "json = false",
            ]
        ),
        encoding="utf-8",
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
        poll_interval_seconds=1.0,
        terminate_grace_seconds=11.0,
        kill_grace_seconds=12.0,
        thread_join_timeout_seconds=13.0,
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
    assert resolved.poll_interval_seconds == 1.0
    assert resolved.terminate_grace_seconds == 11.0
    assert resolved.kill_grace_seconds == 12.0
    assert resolved.thread_join_timeout_seconds == 13.0
    assert resolved.env == {
        "AGENT": "agent",
        "CLI": "cli",
        "SHARED": "cli",
        "TOP": "top",
    }
    assert resolved.json_output is False


def test_resolve_runtime_config_reads_env_policy_keys(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        """
[harness.pi]
env_policy = "allowlist"
pass_env = ["PATH"]
unset_env = ["OPENAI_API_KEY"]
""".strip(),
        encoding="utf-8",
    )

    resolved = resolve_runtime_config(harness="pi", config_file=str(config_file))

    assert resolved.env_policy == "allowlist"
    assert resolved.pass_env == ("PATH",)
    assert resolved.unset_env == ("OPENAI_API_KEY",)


def test_runtime_config_rejects_ingest_section(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                "[ingest]",
                "question_limit = 4",
            ]
        ),
        encoding="utf-8",
    )

    with pytest.raises(
        LaunchError,
        match=r"Config section \[ingest\] is no longer supported in harnessbridge",
    ):
        resolve_runtime_config(config_file=str(config_file))


def test_runtime_config_rejects_project_section(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text("[project]\n", encoding="utf-8")

    with pytest.raises(
        LaunchError,
        match=r"Config section \[project\] is no longer supported in harnessbridge",
    ):
        resolve_runtime_config(config_file=str(config_file))


def test_resolve_runtime_config_uses_agent_specific_model(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "codex"',
                "[harness.codex]",
                'model = "codex-config-model"',
                'agent_name = "review"',
                'variant = "high"',
                'cwd = "/tmp/codex"',
                "timeout = 60",
                'done_file = "/tmp/codex.done"',
                'prompt_template_file = "/tmp/codex-template.md"',
                "poll_interval_seconds = 0.5",
                "terminate_grace_seconds = 7",
                "kill_grace_seconds = 8",
                "thread_join_timeout_seconds = 9",
                'env = { AGENT = "agent", SHARED = "agent", TOP = "top" }',
                "json = false",
            ]
        ),
        encoding="utf-8",
    )

    resolved = resolve_runtime_config(config_file=str(config_file))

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


def test_resolve_runtime_config_rejects_top_level_model_when_set(
    tmp_path,
) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "opencode"',
                'model = "top-level-model"',
            ]
        ),
        encoding="utf-8",
    )

    with pytest.raises(LaunchError, match="Move it to \\[harness\\.<name>\\]\\.model"):
        resolve_runtime_config(config_file=str(config_file))


def test_resolve_runtime_config_prefers_cli_prompt_template_file_over_config(
    tmp_path,
) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "codex"',
                "[harness.codex]",
                'prompt_template_file = "/tmp/agent-template.md"',
            ]
        ),
        encoding="utf-8",
    )

    resolved = resolve_runtime_config(
        harness="codex",
        prompt_template_file="/tmp/cli-template.md",
        config_file=str(config_file),
    )

    assert resolved.prompt_template_file == "/tmp/cli-template.md"


def test_resolve_runtime_config_uses_agent_specific_prompt_template_file(
    tmp_path,
) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "codex"',
                "[harness.codex]",
                'prompt_template_file = "/tmp/agent-template.md"',
            ]
        ),
        encoding="utf-8",
    )

    resolved = resolve_runtime_config(config_file=str(config_file))

    assert resolved.prompt_template_file == "/tmp/agent-template.md"


def test_resolve_runtime_config_rejects_top_level_prompt_template_file(
    tmp_path,
) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "codex"',
                'prompt_template_file = "/tmp/default-template.md"',
            ]
        ),
        encoding="utf-8",
    )

    with pytest.raises(
        LaunchError,
        match="Move it to \\[harness\\.<name>\\]\\.prompt_template_file",
    ):
        resolve_runtime_config(config_file=str(config_file))


def test_resolve_runtime_context_canonicalizes_pi_provider_model() -> None:
    resolved = resolve_runtime_context(
        harness="pi",
        model="gpt-5",
        pi_provider="openai",
    )

    assert resolved.runtime_config.model == "openai/gpt-5"
    assert resolved.extensions.pi is not None
    assert resolved.extensions.pi.provider == "openai"
    assert resolved.extensions.pi.resolved_model == "openai/gpt-5"


def test_resolve_runtime_context_rejects_conflicting_pi_provider_and_model() -> None:
    with pytest.raises(LaunchError, match="Explicit provider conflicts"):
        resolve_runtime_context(
            harness="pi",
            model="openai/gpt-5",
            pi_provider="anthropic",
        )


def test_resolve_runtime_context_uses_pi_model_suffix_for_variant() -> None:
    resolved = resolve_runtime_context(
        harness="pi",
        model="openai/gpt-5:high",
    )

    assert resolved.runtime_config.model == "openai/gpt-5:high"
    assert resolved.runtime_config.variant == "high"


def test_resolve_runtime_config_rejects_removed_agent_alias(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text('default_harness = "codex"', encoding="utf-8")

    with pytest.raises(TypeError):
        resolve_runtime_config(
            agent="codex",
            harness="copilot",
            config_file=str(config_file),
        )


def test_load_config_rejects_invalid_types(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text("default_harness = 1", encoding="utf-8")

    with pytest.raises(LaunchError, match="must be a string"):
        load_config(str(config_file))


def test_load_config_rejects_removed_harness_scalar(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text('harness = "pi"', encoding="utf-8")

    with pytest.raises(LaunchError, match="Use 'default_harness' instead"):
        load_config(str(config_file))


def test_load_config_rejects_removed_harnesses_table(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text('[harnesses.pi]\nmodel = "gpt-5"\n', encoding="utf-8")

    with pytest.raises(LaunchError, match=r"\[harnesses\].*no longer supported"):
        load_config(str(config_file))


def test_resolve_runtime_config_uses_default_harness_and_harness_table(
    tmp_path,
) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "pi"',
                "[harness.pi]",
                'model = "deepseek-v4-flash"',
                'variant = "high"',
            ]
        ),
        encoding="utf-8",
    )

    resolved = resolve_runtime_config(config_file=str(config_file))

    assert resolved.harness == "pi"
    assert resolved.model == "deepseek-v4-flash"
    assert resolved.variant == "high"


def test_resolve_runtime_context_tracks_default_harness_source(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text('default_harness = "codex"\n', encoding="utf-8")

    context = resolve_runtime_context(config_file=str(config_file))

    source = context.value_source_for("harness")
    assert source is not None
    assert source.origin == "config"
    assert source.path == config_file.resolve()
    assert source.section == "top-level"


def test_load_config_rejects_invalid_timeout_type(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text("[harness.codex]\ntimeout = true", encoding="utf-8")

    with pytest.raises(LaunchError, match="must be a number"):
        load_config(str(config_file))


def test_load_config_rejects_invalid_variant_type(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text("variant = 1", encoding="utf-8")

    with pytest.raises(
        LaunchError,
        match="Move it to \\[harness\\.<name>\\]\\.variant",
    ):
        load_config(str(config_file))


def test_load_config_rejects_conflicting_pi_variant_and_thinking(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                "[harness.pi]",
                'variant = "high"',
                'thinking = "low"',
            ]
        ),
        encoding="utf-8",
    )

    with pytest.raises(LaunchError, match="variant' and 'thinking' conflict"):
        load_config(str(config_file))


def test_load_config_rejects_invalid_json_type(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text('[harness.codex]\njson = "yes"', encoding="utf-8")

    with pytest.raises(LaunchError, match="must be a boolean"):
        load_config(str(config_file))


def test_load_config_rejects_invalid_disable_extensions_type(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "[harness.codex]\ndisable_extensions = 'yes'\n",
        encoding="utf-8",
    )

    with pytest.raises(LaunchError, match="disable_extensions"):
        load_config(str(config_file))


def test_load_config_rejects_invalid_env_table_type(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text('[harness.codex]\nenv = "nope"', encoding="utf-8")

    with pytest.raises(LaunchError, match="must be a table"):
        load_config(str(config_file))


def test_load_config_rejects_invalid_prompt_template_type(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text("prompt_template_file = 1", encoding="utf-8")

    with pytest.raises(
        LaunchError,
        match="Move it to \\[harness\\.<name>\\]\\.prompt_template_file",
    ):
        load_config(str(config_file))


def test_load_config_rejects_invalid_agent_name_type_in_harness_section(
    tmp_path,
) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "[harness.opencode]\nagent_name = false\n",
        encoding="utf-8",
    )

    with pytest.raises(LaunchError, match="must be a string"):
        load_config(str(config_file))


def test_load_config_rejects_invalid_top_level_opencode_section(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text('opencode = "nope"\n', encoding="utf-8")

    with pytest.raises(
        LaunchError,
        match="Config section \\[opencode\\] is no longer supported",
    ):
        load_config(str(config_file))


def test_load_config_rejects_invalid_top_level_copilot_section(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text('copilot = "nope"\n', encoding="utf-8")

    with pytest.raises(
        LaunchError,
        match="Config section \\[copilot\\] is no longer supported",
    ):
        load_config(str(config_file))


def test_load_config_rejects_invalid_copilot_string_list(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                "[harness.copilot]",
                'allow_tools = ["shell(ls)", false]',
            ]
        ),
        encoding="utf-8",
    )

    with pytest.raises(LaunchError, match="list of strings"):
        load_config(str(config_file))


def test_resolve_runtime_context_uses_copilot_provider_precedence(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "copilot"',
                "",
                "[harness.copilot]",
                'title_prefix = "base"',
                'permission_preset = "allow-all"',
                'allow_tools = ["shell(ls)"]',
                'add_dirs = ["../shared"]',
                "allow_all_paths = true",
            ]
        ),
        encoding="utf-8",
    )

    resolved = resolve_runtime_context(
        harness="copilot",
        copilot_permission_preset="default",
        copilot_allow_urls=("github.com",),
        config_file=str(config_file),
    )

    assert resolved.extensions.copilot is not None
    assert resolved.extensions.copilot.title_prefix == "base"
    assert resolved.extensions.copilot.permission_preset is None
    assert resolved.extensions.copilot.add_dirs == ("../shared",)
    assert resolved.extensions.copilot.allow_all_paths is True
    assert resolved.extensions.copilot.allow_tools == ("shell(ls)",)
    assert resolved.extensions.copilot.allow_urls == ("github.com",)


def test_resolve_runtime_context_defaults_copilot_permissions_on(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text('default_harness = "copilot"\n', encoding="utf-8")

    resolved = resolve_runtime_context(config_file=str(config_file))

    assert resolved.extensions.copilot is not None
    assert resolved.extensions.copilot.permission_preset == "allow-all-tools"


def test_resolve_runtime_context_rejects_copilot_options_without_copilot_harness() -> (
    None
):
    with pytest.raises(
        LaunchError,
        match="Copilot-specific options require --harness copilot",
    ):
        resolve_runtime_context(
            harness="codex",
            copilot_allow_tools=("shell(ls)",),
        )


def test_resolve_runtime_context_rejects_codex_options_without_codex_harness() -> None:
    with pytest.raises(
        LaunchError,
        match="Codex-specific options require --harness codex",
    ):
        resolve_runtime_context(
            harness="pi",
            codex_ephemeral=True,
        )


def test_resolve_runtime_context_uses_codex_ephemeral_precedence(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "codex"',
                "[harness.codex]",
                "ephemeral = true",
            ]
        ),
        encoding="utf-8",
    )

    resolved_from_config = resolve_runtime_context(
        harness="codex",
        config_file=str(config_file),
    )
    assert resolved_from_config.extensions.codex is not None
    assert resolved_from_config.extensions.codex.ephemeral is True

    resolved_explicit = resolve_runtime_context(
        harness="codex",
        codex_ephemeral=False,
        config_file=str(config_file),
    )
    assert resolved_explicit.extensions.codex is not None
    assert resolved_explicit.extensions.codex.ephemeral is False


def test_resolve_runtime_context_codex_sandbox_explicit(tmp_path) -> None:
    """Explicit codex_sandbox is forwarded to CodexRuntimeConfig."""
    resolved = resolve_runtime_context(
        harness="codex",
        codex_sandbox="network-disabled",
    )
    assert resolved.extensions.codex is not None
    assert resolved.extensions.codex.sandbox == "network-disabled"


def test_resolve_runtime_context_codex_sandbox_from_config(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "codex"',
                "[harness.codex]",
                'sandbox = "read-only"',
            ]
        ),
        encoding="utf-8",
    )
    resolved = resolve_runtime_context(
        harness="codex",
        config_file=str(config_file),
    )
    assert resolved.extensions.codex is not None
    assert resolved.extensions.codex.sandbox == "read-only"


def test_resolve_runtime_context_codex_profile_explicit() -> None:
    resolved = resolve_runtime_context(
        harness="codex",
        codex_profile="strict",
    )
    assert resolved.extensions.codex is not None
    assert resolved.extensions.codex.profile == "strict"


def test_resolve_runtime_context_codex_add_dirs_explicit() -> None:
    resolved = resolve_runtime_context(
        harness="codex",
        codex_add_dirs=("/dir1", "/dir2"),
    )
    assert resolved.extensions.codex is not None
    assert resolved.extensions.codex.add_dirs == ("/dir1", "/dir2")


def test_resolve_runtime_context_codex_config_overrides_explicit() -> None:
    resolved = resolve_runtime_context(
        harness="codex",
        codex_config_overrides={"key": "value"},
    )
    assert resolved.extensions.codex is not None
    assert resolved.extensions.codex.config_overrides == {"key": "value"}


def test_resolve_runtime_context_codex_dangerous_bypass_explicit() -> None:
    resolved = resolve_runtime_context(
        harness="codex",
        codex_dangerously_bypass_approvals_and_sandbox=True,
    )
    assert resolved.extensions.codex is not None
    assert resolved.extensions.codex.dangerously_bypass_approvals_and_sandbox is True


def test_resolve_runtime_context_rejects_codex_options_for_wrong_harness() -> None:
    import pytest

    from harnessbridge.errors import LaunchError

    with pytest.raises(
        LaunchError, match="Codex-specific options require --harness codex"
    ):
        resolve_runtime_context(harness="pi", codex_sandbox="network-disabled")


def test_resolve_runtime_context_uses_disable_extensions_precedence(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "pi"',
                "[harness.pi]",
                "disable_extensions = true",
            ]
        ),
        encoding="utf-8",
    )

    resolved_from_config = resolve_runtime_context(config_file=str(config_file))
    assert resolved_from_config.runtime_config.disable_extensions is True
    assert resolved_from_config.extensions.disable_extensions is True

    resolved_explicit = resolve_runtime_context(
        harness="pi",
        disable_extensions=False,
        config_file=str(config_file),
    )
    assert resolved_explicit.runtime_config.disable_extensions is False
    assert resolved_explicit.extensions.disable_extensions is False


def test_resolve_runtime_context_defaults_session_mode_to_transient() -> None:
    resolved = resolve_runtime_context(harness="codex")

    assert resolved.runtime_config.session_mode == "transient"
    assert resolved.extensions.codex is not None
    assert resolved.extensions.codex.ephemeral is True


def test_resolve_runtime_context_uses_shared_session_mode_precedence(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "codex"',
                "[harness.codex]",
                'session_mode = "transient"',
            ]
        ),
        encoding="utf-8",
    )

    resolved_from_config = resolve_runtime_context(
        harness="codex",
        config_file=str(config_file),
    )
    assert resolved_from_config.runtime_config.session_mode == "transient"
    assert resolved_from_config.extensions.codex is not None
    assert resolved_from_config.extensions.codex.ephemeral is True

    resolved_explicit = resolve_runtime_context(
        harness="codex",
        session_mode="persistent",
        config_file=str(config_file),
    )
    assert resolved_explicit.runtime_config.session_mode == "persistent"
    assert resolved_explicit.extensions.codex is not None
    assert resolved_explicit.extensions.codex.ephemeral is False


def test_resolve_runtime_context_maps_pi_legacy_no_session_to_session_mode(
    tmp_path,
) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "pi"',
                "",
                "[harness.pi]",
                "no_session = true",
            ]
        ),
        encoding="utf-8",
    )

    resolved = resolve_runtime_context(
        harness="pi",
        config_file=str(config_file),
    )

    assert resolved.runtime_config.session_mode == "transient"
    assert resolved.extensions.pi is not None
    assert resolved.extensions.pi.no_session is True


def test_resolve_runtime_context_rejects_conflicting_codex_session_controls(
    tmp_path,
) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "codex"',
                "",
                "[harness.codex]",
                'session_mode = "persistent"',
                "ephemeral = true",
            ]
        ),
        encoding="utf-8",
    )

    with pytest.raises(LaunchError, match="Conflicting session settings for codex"):
        resolve_runtime_context(
            harness="codex",
            config_file=str(config_file),
        )


def test_resolve_runtime_context_rejects_conflicting_pi_session_controls() -> None:
    with pytest.raises(LaunchError, match="Conflicting session settings for pi"):
        resolve_runtime_context(
            harness="pi",
            session_mode="persistent",
            pi_no_session=True,
        )


def test_resolve_runtime_context_pi_session_dir_implies_persistent_session(
    tmp_path,
) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "pi"',
                "",
                "[harness.pi]",
                'session_dir = "/tmp/pi-sessions"',
            ]
        ),
        encoding="utf-8",
    )

    resolved = resolve_runtime_context(
        harness="pi",
        config_file=str(config_file),
    )

    assert resolved.runtime_config.session_mode == "persistent"
    assert resolved.extensions.pi is not None
    assert resolved.extensions.pi.no_session is False
    assert resolved.extensions.pi.session_dir == "/tmp/pi-sessions"


def test_resolve_runtime_context_pi_session_dir_rejects_configured_no_session_true(
    tmp_path,
) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "pi"',
                "",
                "[harness.pi]",
                "no_session = true",
                'session_dir = "/tmp/pi-sessions"',
            ]
        ),
        encoding="utf-8",
    )

    with pytest.raises(LaunchError, match="configured no_session=false"):
        resolve_runtime_context(
            harness="pi",
            config_file=str(config_file),
        )


def test_resolve_runtime_context_uses_pi_provider_precedence(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "pi"',
                "[harness.pi]",
                'provider = "anthropic"',
                'thinking = "high"',
                'tools = ["read", "grep"]',
                "offline = true",
                "no_session = true",
            ]
        ),
        encoding="utf-8",
    )

    resolved = resolve_runtime_context(
        harness="pi",
        pi_provider="openai",
        pi_resume="session-123",
        pi_no_session=False,
        config_file=str(config_file),
    )

    assert resolved.extensions.pi is not None
    assert resolved.extensions.pi.provider == "openai"
    assert resolved.runtime_config.variant == "high"
    assert resolved.extensions.pi.variant == "high"
    assert resolved.extensions.pi.thinking == "high"
    assert resolved.extensions.pi.tools == ("read", "grep")
    assert resolved.extensions.pi.resume == "session-123"
    assert resolved.extensions.pi.no_session is False
    assert resolved.extensions.pi.offline is True


def test_resolve_runtime_context_uses_harness_scoped_variant_for_pi(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "pi"',
                "[harness.pi]",
                'provider = "anthropic"',
                'variant = "medium"',
            ]
        ),
        encoding="utf-8",
    )

    resolved = resolve_runtime_context(
        harness="pi",
        config_file=str(config_file),
    )

    assert resolved.extensions.pi is not None
    assert resolved.runtime_config.variant == "medium"
    assert resolved.extensions.pi.variant == "medium"
    assert resolved.extensions.pi.thinking == "medium"


def test_resolve_runtime_context_rejects_conflicting_pi_variant_and_thinking() -> None:
    with pytest.raises(LaunchError, match="--variant and --pi-thinking conflict"):
        resolve_runtime_context(
            harness="pi",
            variant="high",
            pi_thinking="low",
        )


def test_resolve_runtime_context_pi_no_tools_overrides_configured_tools(
    tmp_path,
) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "pi"',
                "[harness.pi]",
                'tools = ["read", "grep"]',
            ]
        ),
        encoding="utf-8",
    )

    resolved = resolve_runtime_context(
        harness="pi",
        config_file=str(config_file),
        pi_no_tools=True,
    )

    assert resolved.extensions.pi is not None
    assert resolved.extensions.pi.no_tools is True
    assert resolved.extensions.pi.tools == ()


def test_resolve_runtime_context_pi_tools_override_configured_no_tools(
    tmp_path,
) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "pi"',
                "[harness.pi]",
                "no_tools = true",
            ]
        ),
        encoding="utf-8",
    )

    resolved = resolve_runtime_context(
        harness="pi",
        config_file=str(config_file),
        pi_tools=("read",),
    )

    assert resolved.extensions.pi is not None
    assert resolved.extensions.pi.no_tools is None
    assert resolved.extensions.pi.tools == ("read",)


def test_resolve_runtime_context_rejects_explicit_pi_tool_conflict() -> None:
    with pytest.raises(LaunchError, match="--no-tools and --tool conflict"):
        resolve_runtime_context(
            harness="pi",
            pi_no_tools=True,
            pi_tools=("read",),
        )


def test_resolve_runtime_context_rejects_pi_options_without_pi_harness() -> None:
    with pytest.raises(
        LaunchError,
        match="PI-specific options require --harness pi",
    ):
        resolve_runtime_context(
            harness="codex",
            pi_tools=("read",),
        )


def test_resolve_runtime_config_uses_capture_settings_with_precedence(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "codex"',
                "[harness.codex]",
                'capture_strategy = "off"',
                "max_stdout_bytes = 444",
                "max_stderr_bytes = 555",
                "max_combined_output_bytes = 666",
                "collect_events = true",
                "collect_usage = true",
            ]
        ),
        encoding="utf-8",
    )

    resolved = resolve_runtime_config(
        harness="codex",
        capture_strategy="full",
        max_stdout_bytes=10,
        max_stderr_bytes=20,
        max_combined_output_bytes=30,
        collect_events=False,
        collect_usage=False,
        config_file=str(config_file),
    )

    assert resolved.capture_strategy == "full"
    assert resolved.max_stdout_bytes == 10
    assert resolved.max_stderr_bytes == 20
    assert resolved.max_combined_output_bytes == 30
    assert resolved.collect_events is False
    assert resolved.collect_usage is False

    resolved_from_config = resolve_runtime_config(
        harness="codex",
        config_file=str(config_file),
    )

    assert resolved_from_config.capture_strategy == "off"
    assert resolved_from_config.max_stdout_bytes == 444
    assert resolved_from_config.max_stderr_bytes == 555
    assert resolved_from_config.max_combined_output_bytes == 666
    assert resolved_from_config.collect_events is True
    assert resolved_from_config.collect_usage is True


def test_load_config_rejects_invalid_capture_strategy(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        '[harness.codex]\ncapture_strategy = "weird"',
        encoding="utf-8",
    )

    with pytest.raises(LaunchError, match="must be one of"):
        load_config(str(config_file))


def test_load_config_rejects_invalid_max_stdout_bytes_type(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        '[harness.codex]\nmax_stdout_bytes = "a lot"',
        encoding="utf-8",
    )

    with pytest.raises(LaunchError, match="must be an integer"):
        load_config(str(config_file))


def test_load_config_rejects_invalid_collect_events_type(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text('[harness.codex]\ncollect_events = "yes"', encoding="utf-8")

    with pytest.raises(LaunchError, match="must be a boolean"):
        load_config(str(config_file))


def test_load_config_rejects_invalid_collect_usage_type(tmp_path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text('[harness.codex]\ncollect_usage = "yes"', encoding="utf-8")

    with pytest.raises(LaunchError, match="must be a boolean"):
        load_config(str(config_file))


def test_load_merged_config_layers_merge_in_discovery_order(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    global_root = tmp_path / "global"
    custom_root = tmp_path / "custom"
    project_dir = tmp_path / "project"
    local_root = project_dir / ".harnessbridge"
    explicit_root = tmp_path / "explicit"
    for path in (global_root, custom_root, local_root, explicit_root):
        path.mkdir(parents=True, exist_ok=True)
    project_dir.mkdir(exist_ok=True)

    (global_root / "config.toml").write_text(
        "\n".join(
            [
                'default_harness = "codex"',
                "[harness.codex]",
                'model = "global-codex-model"',
                'env = { CODEX_GLOBAL = "1", SHARED = "global-harness" }',
            ]
        ),
        encoding="utf-8",
    )
    (custom_root / "config.toml").write_text(
        "\n".join(
            [
                "[harness.codex]",
                'variant = "medium"',
                'env = { CODEX_CUSTOM = "1", SHARED = "custom-harness" }',
            ]
        ),
        encoding="utf-8",
    )
    local_file = local_root / "config.toml"
    local_file.write_text(
        "\n".join(
            [
                "[harness.codex]",
                'model = "project-codex-model"',
                'env = { CODEX_PROJECT = "1" }',
            ]
        ),
        encoding="utf-8",
    )
    explicit_file = explicit_root / "config.toml"
    explicit_file.write_text(
        "\n".join(
            [
                "[harness.codex]",
                'variant = "high"',
                'env = { CODEX_EXPLICIT = "1", SHARED = "explicit-harness" }',
            ]
        ),
        encoding="utf-8",
    )

    _set_default_config_root(monkeypatch, global_root)
    monkeypatch.setenv("HARNESSBRIDGE_CONFIG_DIR", str(custom_root))
    monkeypatch.chdir(project_dir)

    merged = load_merged_config(str(explicit_file))

    assert [layer.name for layer in merged.layers] == [
        "global",
        "custom",
        "local",
        "explicit",
    ]
    assert merged.primary_root == explicit_root.resolve()

    resolved = resolve_runtime_config(harness="codex", config_file=str(explicit_file))

    assert resolved.model == "project-codex-model"
    assert resolved.variant == "high"
    assert resolved.env == {
        "CODEX_GLOBAL": "1",
        "CODEX_CUSTOM": "1",
        "CODEX_PROJECT": "1",
        "CODEX_EXPLICIT": "1",
        "SHARED": "explicit-harness",
    }


def test_load_merged_config_does_not_walk_parent_directories(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    global_root = tmp_path / "global"
    parent_dir = tmp_path / "repo"
    project_root = parent_dir / ".harnessbridge"
    child_dir = parent_dir / "child"
    project_root.mkdir(parents=True)
    child_dir.mkdir(parents=True)
    (project_root / "config.toml").write_text(
        'model = "parent-model"',
        encoding="utf-8",
    )

    _set_default_config_root(monkeypatch, global_root)
    monkeypatch.chdir(child_dir)

    merged = load_merged_config()

    assert merged.layers == ()


def test_resolve_runtime_context_tracks_path_sources(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    global_root = tmp_path / "global"
    project_dir = tmp_path / "project"
    project_root = project_dir / ".harnessbridge"
    project_root.mkdir(parents=True)
    config_file = project_root / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "codex"',
                "[harness.codex]",
                'cwd = "workspace"',
                'done_file = "artifacts/done.json"',
                'prompt_template_file = "templates/review.md"',
            ]
        ),
        encoding="utf-8",
    )

    _set_default_config_root(monkeypatch, global_root)
    monkeypatch.chdir(project_dir)

    context = resolve_runtime_context()

    assert context.primary_config_root == project_root.resolve()
    cwd_source = context.value_source_for("cwd")
    assert cwd_source is not None
    assert cwd_source.origin == "config"
    assert cwd_source.path == config_file.resolve()
    assert cwd_source.section == "harness.codex"
    assert context.source_for("cwd") == config_file.resolve()
    assert context.source_for("done_file") == config_file.resolve()
    assert context.source_for("prompt_template_file") == config_file.resolve()


def test_resolve_runtime_context_tracks_cli_and_default_sources(tmp_path: Path) -> None:
    config_file = tmp_path / "config.toml"
    config_file.write_text(
        "\n".join(
            [
                'default_harness = "codex"',
                "[harness.codex]",
                'variant = "high"',
            ]
        ),
        encoding="utf-8",
    )

    context = resolve_runtime_context(
        harness="codex",
        model="gpt-5",
        config_file=str(config_file),
    )

    harness_source = context.value_source_for("harness")
    assert harness_source is not None
    assert harness_source.origin == "cli"
    assert harness_source.path is None

    model_source = context.value_source_for("model")
    assert model_source is not None
    assert model_source.origin == "cli"
    assert model_source.path is None

    variant_source = context.value_source_for("variant")
    assert variant_source is not None
    assert variant_source.origin == "config"
    assert variant_source.path == config_file.resolve()
    assert variant_source.section == "harness.codex"
    agent_source = context.value_source_for("agent_name")
    assert agent_source is not None
    assert agent_source.origin == "default"
    assert agent_source.path is None
    assert agent_source.section is None


def test_load_merged_config_uses_project_root_without_config_as_primary_root(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    global_root = tmp_path / "global"
    project_dir = tmp_path / "project"
    project_root = project_dir / ".harnessbridge"
    project_root.mkdir(parents=True)

    _set_default_config_root(monkeypatch, global_root)
    monkeypatch.chdir(project_dir)

    merged = load_merged_config()

    assert merged.layers == ()
    assert merged.primary_root == project_root.resolve()


def test_load_merged_config_ignores_missing_custom_root(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    global_root = tmp_path / "global"
    missing_custom_root = tmp_path / "missing-custom"

    _set_default_config_root(monkeypatch, global_root)
    monkeypatch.setenv("HARNESSBRIDGE_CONFIG_DIR", str(missing_custom_root))

    merged = load_merged_config()

    assert merged.layers == ()
    assert merged.primary_root == global_root.resolve()


def _set_default_config_root(
    monkeypatch: pytest.MonkeyPatch,
    root: Path,
) -> None:
    monkeypatch.setattr("harnessbridge.config.DEFAULT_CONFIG_ROOT", root)
    monkeypatch.setattr(
        "harnessbridge.config.DEFAULT_CONFIG_FILE", root / "config.toml"
    )
