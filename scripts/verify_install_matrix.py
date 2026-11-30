from __future__ import annotations

import ast
import subprocess
import sys
import venv
import zipfile
from email.parser import Parser
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
DISTRIBUTIONS = {
    "core": ("harnessbridge", ROOT),
    "cli": ("harnessbridge-cli", ROOT.parent / "harnessbridge-cli"),
    "pi": ("harnessbridge-pi", ROOT.parent / "harnessbridge-pi"),
    "codex": ("harnessbridge-codex", ROOT.parent / "harnessbridge-codex"),
    "opencode": ("harnessbridge-opencode", ROOT.parent / "harnessbridge-opencode"),
    "copilot": ("harnessbridge-copilot", ROOT.parent / "harnessbridge-copilot"),
    "custom": ("harnessbridge-custom", ROOT.parent / "harnessbridge-custom"),
}
MATRIX = (
    ("core-only", ("core",), ()),
    ("core-pi", ("core", "pi"), ("pi",)),
    ("core-codex", ("core", "codex"), ("code", "codex")),
    ("core-opencode", ("core", "opencode"), ("opencode",)),
    ("core-copilot", ("core", "copilot"), ("copilot",)),
    ("core-custom", ("core", "custom"), ("custom",)),
    (
        "core-all",
        ("core", "pi", "codex", "opencode", "copilot", "custom"),
        ("code", "codex", "copilot", "custom", "opencode", "pi"),
    ),
    ("core-cli", ("core", "cli"), ()),
    ("core-cli-pi", ("core", "cli", "pi"), ("pi",)),
    ("core-cli-codex", ("core", "cli", "codex"), ("code", "codex")),
    ("core-cli-opencode", ("core", "cli", "opencode"), ("opencode",)),
    ("core-cli-copilot", ("core", "cli", "copilot"), ("copilot",)),
    ("core-cli-custom", ("core", "cli", "custom"), ("custom",)),
    (
        "core-cli-all",
        ("core", "cli", "pi", "codex", "opencode", "copilot", "custom"),
        ("code", "codex", "copilot", "custom", "opencode", "pi"),
    ),
    ("core-pi-broken-plugin", ("core", "pi", "broken"), ("pi",)),
)


RETIRED_CORE_MODULES = (
    "harnessbridge/adapters/code.py",
    "harnessbridge/adapters/codex.py",
    "harnessbridge/adapters/codex_support.py",
    "harnessbridge/adapters/copilot.py",
    "harnessbridge/adapters/copilot_sessions.py",
    "harnessbridge/adapters/copilot_support.py",
    "harnessbridge/adapters/custom.py",
    "harnessbridge/adapters/custom_support.py",
    "harnessbridge/adapters/opencode.py",
    "harnessbridge/adapters/opencode_sessions.py",
    "harnessbridge/adapters/opencode_support.py",
    "harnessbridge/adapters/pi.py",
    "harnessbridge/adapters/pi_events.py",
    "harnessbridge/adapters/pi_support.py",
    "harnessbridge/cli/__init__.py",
    "harnessbridge/cli/cli_artifacts.py",
    "harnessbridge/cli/cli_config.py",
    "harnessbridge/cli/cli_env.py",
    "harnessbridge/cli/cli_io_common.py",
    "harnessbridge/cli/cli_options.py",
    "harnessbridge/cli/cli_param_defs.py",
    "harnessbridge/cli/cli_preview.py",
    "harnessbridge/cli/cli_prompts.py",
    "harnessbridge/cli/main.py",
    "harnessbridge/config/provider_codex.py",
    "harnessbridge/config/provider_copilot.py",
    "harnessbridge/config/provider_custom.py",
    "harnessbridge/config/provider_opencode.py",
    "harnessbridge/config/provider_pi.py",
    "harnessbridge/runtime/_internal_cli_root.py",
    "harnessbridge/runtime/cli_root_output.py",
    "harnessbridge/runtime/cli_root_registry.py",
    "harnessbridge/runtime/cli_root_sessions.py",
    "harnessbridge/runtime/cli_root_threads.py",
    "harnessbridge/runtime/doctor.py",
    "harnessbridge/runtime/pi_utility.py",
    "harnessbridge/runtime/provider_run_dispatch.py",
    "harnessbridge/runtime/run_services.py",
    "harnessbridge/shell/__init__.py",
    "harnessbridge/shell/commands.py",
    "harnessbridge/shell/completer.py",
    "harnessbridge/shell/parser.py",
    "harnessbridge/shell/rendering.py",
    "harnessbridge/shell/session.py",
    "harnessbridge/shell/state.py",
    "harnessbridge/shell/validator.py",
    "harnessbridge/thread_store.py",
)
PROVIDER_IMPLEMENTATION_CLASSES = {
    "CodeHarness",
    "CodexHarness",
    "CopilotHarness",
    "CustomHarness",
    "OpenCodeHarness",
    "PiHarness",
}

PROVIDER_ONLY_FLAGS = {
    "pi": (
        "--provider",
        "--thinking",
        "--tool",
        "--no-tools",
        "--session-dir",
        "--offline",
    ),
    "codex": ("--sandbox", "--codex-profile"),
    "opencode": ("--disable-autocompact",),
    "copilot": ("--permission-preset",),
    "custom": ("--custom-profile",),
}
PROVIDER_COMMAND_NAMES = {"code", "codex", "copilot", "custom", "opencode", "pi"}


def build_broken_provider_wheel(wheel_dir: Path) -> Path:
    source_dir = wheel_dir.parent / "broken-provider-source"
    package_dir = source_dir / "broken_provider"
    package_dir.mkdir(parents=True)
    (source_dir / "pyproject.toml").write_text(
        """[build-system]
requires = ["setuptools>=61"]
build-backend = "setuptools.build_meta"

[project]
name = "harnessbridge-broken-provider-fixture"
version = "0.0.1"

[project.entry-points.\"harnessbridge.providers\"]
broken-fixture = "broken_provider:broken_provider"

[tool.setuptools.packages.find]
where = ["."]
""",
        encoding="utf-8",
    )
    (package_dir / "__init__.py").write_text(
        "def broken_provider():\n"
        "    raise RuntimeError('fixture provider factory failed')\n",
        encoding="utf-8",
    )
    subprocess.run(
        [
            sys.executable,
            "-m",
            "build",
            "--wheel",
            "--outdir",
            str(wheel_dir),
            str(source_dir),
        ],
        check=True,
    )
    return next(wheel_dir.glob("harnessbridge_broken_provider_fixture-*.whl"))


def build_wheels(wheel_dir: Path) -> dict[str, Path]:
    wheels: dict[str, Path] = {}
    for key, (distribution, source_dir) in DISTRIBUTIONS.items():
        subprocess.run(
            [
                sys.executable,
                "-m",
                "build",
                "--wheel",
                "--outdir",
                str(wheel_dir),
                str(source_dir),
            ],
            check=True,
        )
        prefix = distribution.replace("-", "_") + "-"
        wheels[key] = next(
            path for path in wheel_dir.glob("*.whl") if path.name.startswith(prefix)
        )
    wheels["broken"] = build_broken_provider_wheel(wheel_dir)
    return wheels


def verify_core_wheel_contents(wheel_path: Path) -> None:
    with zipfile.ZipFile(wheel_path) as wheel:
        members = set(wheel.namelist())
        assert "harnessbridge/py.typed" in members
        license_files = [
            member
            for member in members
            if member.endswith(".dist-info/licenses/LICENSE")
        ]
        assert len(license_files) == 1, license_files
        assert "harnessbridge/_version.py" in members, (
            "generated SCM version module is missing"
        )
        metadata_files = [
            member for member in members if member.endswith(".dist-info/METADATA")
        ]
        assert len(metadata_files) == 1, metadata_files
        metadata = Parser().parsestr(wheel.read(metadata_files[0]).decode("utf-8"))
        version = metadata.get("Version", "")
        version_module = ast.parse(
            wheel.read("harnessbridge/_version.py").decode("utf-8")
        )
        generated_version = next(
            (
                node.value.value
                for node in version_module.body
                if isinstance(node, ast.Assign)
                and any(
                    isinstance(target, ast.Name) and target.id == "__version__"
                    for target in node.targets
                )
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)
            ),
            None,
        )
        assert generated_version == version, (generated_version, version)
        empty_modules = [
            member
            for member in members
            if member.endswith(".py") and not wheel.read(member).strip()
        ]
        assert not empty_modules, f"Empty Python modules in core wheel: {empty_modules}"
        provider_packages = (
            "harnessbridge_pi/",
            "harnessbridge_codex/",
            "harnessbridge_copilot/",
            "harnessbridge_custom/",
            "harnessbridge_opencode/",
        )
        unexpected_packages = [
            member for member in members if member.startswith(provider_packages)
        ]
        assert not unexpected_packages, (
            f"Provider implementation packages leaked into core wheel: "
            f"{unexpected_packages}"
        )

        for member in RETIRED_CORE_MODULES:
            if member in members:
                source = wheel.read(member).decode("utf-8")
                assert "raise ImportError(" in source, (
                    f"Retired core module is not an explicit compatibility error: "
                    f"{member}"
                )

        found_implementations: set[str] = set()
        for member in members:
            if not member.endswith(".py"):
                continue
            module = ast.parse(wheel.read(member).decode("utf-8"), filename=member)
            found_implementations.update(
                node.name
                for node in ast.walk(module)
                if isinstance(node, ast.ClassDef)
                and node.name in PROVIDER_IMPLEMENTATION_CLASSES
            )
        assert not found_implementations, (
            f"Provider harness implementations leaked into core wheel: "
            f"{found_implementations}"
        )


def _venv_python(env_dir: Path) -> Path:
    if sys.platform == "win32":
        return env_dir / "Scripts" / "python.exe"
    return env_dir / "bin" / "python"


def verify_case(
    temp_root: Path,
    wheels: dict[str, Path],
    name: str,
    package_keys: tuple[str, ...],
    expected_providers: tuple[str, ...],
) -> None:
    env_dir = temp_root / name
    venv.EnvBuilder(with_pip=True).create(env_dir)
    python = _venv_python(env_dir)
    selected_wheels = [str(wheels[key]) for key in package_keys]
    subprocess.run(
        [str(python), "-m", "pip", "install", "--quiet", *selected_wheels],
        check=True,
    )
    provider_check = (
        "from harnessbridge.plugins.registry import installed_harnesses; "
        f"assert tuple(sorted(installed_harnesses())) == "
        f"{tuple(sorted(expected_providers))!r}"
    )
    subprocess.run([str(python), "-c", provider_check], check=True)

    if "broken" in package_keys:
        failure_check = (
            "from harnessbridge.plugins.registry import load_failures; "
            "failures = load_failures(); "
            "assert len(failures) == 1; "
            "failure = failures[0]; "
            "assert failure.name == 'broken-fixture'; "
            "assert failure.error_type == 'RuntimeError'; "
            "assert 'fixture provider factory failed' in failure.message"
        )
        subprocess.run([str(python), "-c", failure_check], check=True)
    if name == "core-only":
        api_check = (
            "import sys, harnessbridge; "
            "from harnessbridge import HarnessClient, Runner, RunRequest, RunResult, "
            "PreviewResult, RunStreamItem, RunStatus; "
            "assert 'harnessbridge_custom' not in sys.modules; "
            "assert 'typer' not in sys.modules"
        )
        subprocess.run([str(python), "-c", api_check], check=True)

    if "cli" not in package_keys:
        return

    hbridge = python.parent / ("hbridge.exe" if sys.platform == "win32" else "hbridge")
    subprocess.run([str(hbridge), "--help"], check=True, capture_output=True, text=True)
    root_check = (
        "from typer.main import get_command; "
        "from harnessbridge_cli.main import app; "
        "commands = set(get_command(app).commands); "
        f"provider_names = set({tuple(sorted(PROVIDER_COMMAND_NAMES))!r}); "
        f"expected = set({tuple(sorted(expected_providers))!r}); "
        "generic = {'doctor', 'harnesses', 'config', 'preview'}; "
        "assert provider_names & commands == expected, "
        "(provider_names & commands, expected); "
        "assert generic <= commands, (generic, commands)"
    )
    subprocess.run([str(python), "-c", root_check], check=True)
    if name == "core-cli-all":
        cli_providers = tuple(PROVIDER_ONLY_FLAGS)
    elif name.startswith("core-cli-"):
        cli_providers = (name.removeprefix("core-cli-"),)
    else:
        cli_providers = ()

    for provider in cli_providers:
        if provider not in PROVIDER_ONLY_FLAGS:
            continue
        subprocess.run(
            [str(hbridge), provider, "run", "--help"],
            check=True,
            capture_output=True,
            text=True,
        )
        expected_flags = set(PROVIDER_ONLY_FLAGS[provider])
        foreign_flags = tuple(
            sorted(
                flag
                for other_provider, flags in PROVIDER_ONLY_FLAGS.items()
                if other_provider != provider
                for flag in flags
            )
        )
        option_check = (
            "from typer.main import get_command; "
            "from harnessbridge_cli.main import app; "
            "root = get_command(app); "
            f"command = root.commands[{provider!r}].commands['run']; "
            "options = {option for param in command.params for option in param.opts}; "
            f"expected = set({tuple(sorted(expected_flags))!r}); "
            f"foreign = set({foreign_flags!r}); "
            "assert expected <= options, (expected, options); "
            "assert foreign.isdisjoint(options), (foreign, options)"
        )
        subprocess.run([str(python), "-c", option_check], check=True)


def main() -> None:
    with TemporaryDirectory(prefix="harnessbridge-install-matrix-") as temp:
        temp_root = Path(temp)
        wheel_dir = temp_root / "wheels"
        wheel_dir.mkdir()
        wheels = build_wheels(wheel_dir)
        verify_core_wheel_contents(wheels["core"])
        print("passed core wheel contents")
        for name, package_keys, expected_providers in MATRIX:
            verify_case(
                temp_root,
                wheels,
                name,
                package_keys,
                expected_providers,
            )
            print(f"passed {name}")


if __name__ == "__main__":
    main()
