from __future__ import annotations

import subprocess
import sys
import venv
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
    (
        "core-cli-all",
        ("core", "cli", "pi", "codex", "opencode", "copilot", "custom"),
        ("code", "codex", "copilot", "custom", "opencode", "pi"),
    ),
)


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
    return wheels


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
    help_text = subprocess.run(
        [str(hbridge), "--help"], check=True, capture_output=True, text=True
    ).stdout.lower()
    for provider in ("pi", "codex", "opencode", "copilot", "custom"):
        assert (provider in help_text) == (provider in expected_providers), (
            name,
            provider,
            help_text,
        )

    if name == "core-cli-pi":
        pi_help = subprocess.run(
            [str(hbridge), "pi", "run", "--help"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.lower()
        for flag in ("--provider", "--thinking", "--tool", "--offline"):
            assert flag in pi_help, (flag, pi_help)
        for flag in (
            "--permission-preset",
            "--disable-autocompact",
            "--custom-profile",
            "--codex-profile",
        ):
            assert flag not in pi_help, (flag, pi_help)


def main() -> None:
    with TemporaryDirectory(prefix="harnessbridge-install-matrix-") as temp:
        temp_root = Path(temp)
        wheel_dir = temp_root / "wheels"
        wheel_dir.mkdir()
        wheels = build_wheels(wheel_dir)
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
