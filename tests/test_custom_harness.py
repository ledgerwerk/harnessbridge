from __future__ import annotations

import json

from typer.testing import CliRunner

from harnessbridge.adapters.custom import CustomHarness
from harnessbridge.adapters.custom_support import CustomRuntimeConfig
from harnessbridge.config import ResolvedProvider
from harnessbridge.runtime._internal_cli_root import app
from harnessbridge.runtime._internal_supervisor import build_preview

runner = CliRunner()


def test_custom_harness_builds_prompt_as_single_argv_element() -> None:
    prompt = 'hello"; rm -rf / # $(cat ~/.ssh/id_rsa)'
    harness = CustomHarness()
    command = harness.build_command(
        prompt,
        model="fast",
        extensions=ResolvedProvider(
            name="custom",
            config=CustomRuntimeConfig(
                profile="local",
                command="my-agent",
                model=None,
                args=("run",),
                prompt_mode="arg",
                prompt_arg="--prompt",
                model_arg="--model",
                structured_output="none",
                availability_arg=None,
            ),
        ),
    )

    assert command == ["my-agent", "run", "--model", "fast", "--prompt", prompt]


def test_custom_preview_uses_config_profile(tmp_path) -> None:
    config = tmp_path / "config.toml"
    (tmp_path / "profiles").mkdir()
    config.write_text(
        """
default_harness = "custom"

[default_profile]
custom = "work"
""".strip(),
        encoding="utf-8",
    )
    (tmp_path / "profiles" / "work.toml").write_text(
        """
[harness.custom]
profile = "local"

[harness.custom.profiles.local]
command = "my-agent"
args = ["run"]
prompt_arg = "--prompt"
model_arg = "--model"
model = "fast"
""".strip(),
        encoding="utf-8",
    )

    preview = build_preview(
        "hi",
        harness="custom",
        config_file=str(config),
    )

    assert preview.command == ["my-agent", "run", "--model", "fast", "--prompt", "hi"]
    assert preview.resolved_model == "fast"


def test_custom_cli_dry_run_json_has_safe_argv(tmp_path) -> None:
    config = tmp_path / "config.toml"
    (tmp_path / "profiles").mkdir()
    config.write_text(
        """
default_harness = "custom"

[default_profile]
custom = "work"
""".strip(),
        encoding="utf-8",
    )
    (tmp_path / "profiles" / "work.toml").write_text(
        """
[harness.custom]

[harness.custom.profiles.local]
command = "my-agent"
args = ["run"]
prompt_arg = "--prompt"
""".strip(),
        encoding="utf-8",
    )
    prompt = 'hello"; rm -rf / # $(cat ~/.ssh/id_rsa)'

    result = runner.invoke(
        app,
        [
            "--config-file",
            str(config),
            "custom",
            "run",
            "--custom-profile",
            "local",
            prompt,
            "--dry-run",
            "--output",
            "json",
        ],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["command"]["argv"][-1] == prompt
