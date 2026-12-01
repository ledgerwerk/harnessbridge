from __future__ import annotations

import argparse
import configparser
import json
import shutil
import subprocess
import sys
import tarfile
import zipfile
from collections.abc import Mapping, Sequence
from email.parser import Parser
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import NoReturn

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
CORE_DISTRIBUTIONS = (("harnessbridge", ROOT),)
WORKSPACE_PACKAGE_NAMES = (
    "harnessbridge-cli",
    "harnessbridge-pi",
    "harnessbridge-codex",
    "harnessbridge-opencode",
    "harnessbridge-copilot",
    "harnessbridge-custom",
)
CORE_RELEASE_VERSION = "0.1.0"
CORE_RELEASE_TAG = "v0.1.0"


def _distributions_for_scope(scope: str) -> tuple[tuple[str, Path], ...]:
    if scope == "core":
        return CORE_DISTRIBUTIONS
    if scope == "workspace":
        return CORE_DISTRIBUTIONS + tuple(
            (package, WORKSPACE / package) for package in WORKSPACE_PACKAGE_NAMES
        )
    raise ValueError(f"unknown release scope {scope!r}; expected 'core' or 'workspace'")


EXPECTED_WHEEL_MODULES = {
    "harnessbridge-cli": "harnessbridge_cli/main.py",
    "harnessbridge-pi": "harnessbridge_pi/plugin.py",
    "harnessbridge-codex": "harnessbridge_codex/plugin.py",
    "harnessbridge-opencode": "harnessbridge_opencode/plugin.py",
    "harnessbridge-copilot": "harnessbridge_copilot/plugin.py",
    "harnessbridge-custom": "harnessbridge_custom/plugin.py",
}
PROVIDER_DISTRIBUTIONS = (
    ("pi", "harnessbridge-pi"),
    ("codex", "harnessbridge-codex"),
    ("opencode", "harnessbridge-opencode"),
    ("copilot", "harnessbridge-copilot"),
    ("custom", "harnessbridge-custom"),
)

EXPECTED_ENTRY_POINTS = {
    "harnessbridge-cli": {
        "console_scripts": {"hbridge": "harnessbridge_cli.main:cli_main"}
    },
    "harnessbridge-pi": {
        "harnessbridge.providers": {"pi": "harnessbridge_pi.plugin:get_plugin"},
        "harnessbridge.cli": {"pi": "harnessbridge_pi.cli:register_cli"},
    },
    "harnessbridge-codex": {
        "harnessbridge.providers": {
            "codex": "harnessbridge_codex.plugin:get_codex_plugin",
            "code": "harnessbridge_codex.plugin:get_code_plugin",
        },
        "harnessbridge.cli": {"codex": "harnessbridge_codex.cli:register_cli"},
    },
    "harnessbridge-opencode": {
        "harnessbridge.providers": {
            "opencode": "harnessbridge_opencode.plugin:get_plugin"
        },
        "harnessbridge.cli": {"opencode": "harnessbridge_opencode.cli:register_cli"},
    },
    "harnessbridge-copilot": {
        "harnessbridge.providers": {
            "copilot": "harnessbridge_copilot.plugin:get_plugin"
        },
        "harnessbridge.cli": {"copilot": "harnessbridge_copilot.cli:register_cli"},
    },
    "harnessbridge-custom": {
        "harnessbridge.providers": {"custom": "harnessbridge_custom.plugin:get_plugin"},
        "harnessbridge.cli": {"custom": "harnessbridge_custom.cli:register_cli"},
    },
}
EXPECTED_DEPENDENCIES = {
    "harnessbridge-cli": {"harnessbridge": ">=0.1.0,<0.2.0"},
    **{
        package: {
            "harnessbridge": ">=0.1.0,<0.2.0",
            "harnessbridge-cli": ">=0.1.0,<0.2.0",
        }
        for _, package in PROVIDER_DISTRIBUTIONS
    },
}
PYTHON_RELEASE_MATRIX = ("3.10", "3.11", "3.12", "3.13")


class ReleaseGateFailure(RuntimeError):
    pass


def run_gate(
    package: str,
    gate: str,
    command: Sequence[str],
    *,
    cwd: Path,
    capture_output: bool = False,
) -> subprocess.CompletedProcess[str]:
    label = f"{package} / {gate}"
    print(f"[RUN] {label}: {' '.join(command)}", flush=True)
    try:
        result = subprocess.run(
            list(command),
            cwd=cwd,
            check=True,
            text=True,
            capture_output=capture_output,
        )
    except FileNotFoundError as error:
        raise ReleaseGateFailure(
            f"[FAIL] {label}: executable {command[0]!r} was not found"
        ) from error
    except subprocess.CalledProcessError as error:
        detail = (error.stderr or error.stdout or "").strip()
        suffix = f": {detail.splitlines()[-1]}" if detail else ""
        raise ReleaseGateFailure(
            f"[FAIL] {label}: exited with status {error.returncode}{suffix}"
        ) from error
    print(f"[PASS] {label}", flush=True)
    return result


def _fail_gate(package: str, gate: str, detail: str) -> NoReturn:
    raise ReleaseGateFailure(f"[FAIL] {package} / {gate}: {detail}")


def _test_distributions(
    distributions: tuple[tuple[str, Path], ...], *, scope: str
) -> None:
    for package, directory in distributions:
        if package == "harnessbridge":
            run_gate(
                package,
                "core tests",
                [sys.executable, "-m", "pytest", "-q", "-m", "core"],
                cwd=directory,
            )
            if scope == "workspace":
                run_gate(
                    package,
                    "workspace integration tests",
                    [sys.executable, "-m", "pytest", "-q", "-m", "integration"],
                    cwd=directory,
                )
        else:
            run_gate(
                package,
                "tests",
                [sys.executable, "-m", "pytest", "-q"],
                cwd=directory,
            )


def _quality_gates(
    build_root: Path, distributions: tuple[tuple[str, Path], ...]
) -> None:
    for package, directory in distributions:
        run_gate(
            package,
            "Ruff lint",
            [
                sys.executable,
                "-m",
                "ruff",
                "check",
                "--no-fix",
                ".",
            ],
            cwd=directory,
        )
        run_gate(
            package,
            "Ruff format",
            [
                sys.executable,
                "-m",
                "ruff",
                "format",
                "--check",
                ".",
            ],
            cwd=directory,
        )

    run_gate(
        "harnessbridge",
        "mypy",
        [sys.executable, "-m", "mypy", "harnessbridge"],
        cwd=ROOT,
    )
    run_gate(
        "harnessbridge",
        "Sphinx warnings-as-errors",
        [
            sys.executable,
            "-m",
            "sphinx",
            "-W",
            "-b",
            "html",
            str(ROOT / "docs"),
            str(build_root / "sphinx"),
        ],
        cwd=ROOT,
    )


def _git_value(package: str, directory: Path, gate: str, *arguments: str) -> str:
    result = run_gate(
        package,
        gate,
        ["git", *arguments],
        cwd=directory,
        capture_output=True,
    )
    return (result.stdout or "").strip()


def _verify_git_worktree(
    package: str, directory: Path, *, expected_tag: str | None = None
) -> None:
    inside_worktree = _git_value(
        package, directory, "Git worktree", "rev-parse", "--is-inside-work-tree"
    )
    if inside_worktree != "true":
        _fail_gate(package, "Git worktree", "directory is not inside a Git worktree")
    shallow = _git_value(
        package, directory, "Git history", "rev-parse", "--is-shallow-repository"
    )
    if shallow != "false":
        _fail_gate(
            package, "Git history", "shallow checkouts do not provide release history"
        )
    head = _git_value(
        package, directory, "Git history", "rev-parse", "--verify", "HEAD"
    )
    if not head:
        _fail_gate(package, "Git history", "HEAD commit is unavailable")
    tags = _git_value(package, directory, "Git tags", "tag", "--list")
    if expected_tag is not None:
        current_tag = _git_value(
            package,
            directory,
            "release tag",
            "describe",
            "--exact-match",
            "--tags",
            "HEAD",
        )
        if current_tag != expected_tag:
            _fail_gate(
                package,
                "release tag",
                f"expected HEAD at {expected_tag!r}, "
                f"got {current_tag or 'no exact tag'}",
            )
    if not tags:
        _fail_gate(package, "Git tags", "no Git tags are available for SCM versioning")
    status = _git_value(
        package,
        directory,
        "clean worktree",
        "status",
        "--porcelain",
        "--untracked-files=all",
    )
    if status:
        _fail_gate(package, "clean worktree", f"worktree has changes:\n{status}")
    print(f"[PASS] {package} / full Git history and clean worktree", flush=True)


def _verify_worktrees(
    distributions: tuple[tuple[str, Path], ...], *, expected_tag: str | None = None
) -> None:
    for package, directory in distributions:
        if not directory.is_dir():
            _fail_gate(package, "workspace discovery", f"missing directory {directory}")
        _verify_git_worktree(
            package,
            directory,
            expected_tag=expected_tag if package == "harnessbridge" else None,
        )


def _build_artifacts(
    output_root: Path, distributions: tuple[tuple[str, Path], ...]
) -> dict[str, list[Path]]:
    artifacts: dict[str, list[Path]] = {}
    for package, directory in distributions:
        package_output = output_root / package
        package_output.mkdir(parents=True)
        run_gate(
            package,
            "wheel and sdist build",
            [
                sys.executable,
                "-m",
                "build",
                "--wheel",
                "--sdist",
                "--outdir",
                str(package_output),
                ".",
            ],
            cwd=directory,
            capture_output=True,
        )
        package_artifacts = sorted(package_output.iterdir())
        wheels = [path for path in package_artifacts if path.suffix == ".whl"]
        sdists = [path for path in package_artifacts if path.name.endswith(".tar.gz")]
        if len(wheels) != 1 or len(sdists) != 1:
            _fail_gate(
                package,
                "artifact build",
                f"expected one wheel and one sdist, found {package_artifacts}",
            )
        artifacts[package] = package_artifacts
    return artifacts


def _wheel_metadata(
    wheel_path: Path,
) -> tuple[set[str], str, str, str | None, list[str]]:
    with zipfile.ZipFile(wheel_path) as wheel:
        members = set(wheel.namelist())
        metadata_files = [
            member for member in members if member.endswith(".dist-info/METADATA")
        ]
        if len(metadata_files) != 1:
            _fail_gate(
                wheel_path.name,
                "artifact contents",
                f"expected one wheel METADATA file, found {metadata_files}",
            )
        metadata = Parser().parsestr(wheel.read(metadata_files[0]).decode("utf-8"))
        return (
            members,
            metadata.get("Name", ""),
            metadata.get("Version", ""),
            metadata.get("Requires-Python"),
            metadata.get_all("Requires-Dist", []),
        )


def _verify_wheel_metadata(package: str, wheel_path: Path) -> tuple[set[str], str]:
    from packaging.requirements import Requirement
    from packaging.specifiers import SpecifierSet
    from packaging.version import InvalidVersion, Version

    members, metadata_name, version, requires_python, dependency_texts = (
        _wheel_metadata(wheel_path)
    )
    if metadata_name.lower().replace("_", "-") != package:
        _fail_gate(
            package,
            "artifact metadata",
            f"wheel metadata names {metadata_name!r}",
        )
    try:
        Version(version)
    except InvalidVersion as error:
        _fail_gate(
            package,
            "artifact metadata",
            f"wheel version {version!r} is not PEP 440: {error}",
        )
    if requires_python != ">=3.10":
        _fail_gate(
            package,
            "artifact metadata",
            f"expected Requires-Python >=3.10, got {requires_python!r}",
        )

    parsed_requirements = [Requirement(value) for value in dependency_texts]
    dependency_map = {
        requirement.name.lower().replace("_", "-"): requirement
        for requirement in parsed_requirements
    }
    for dependency, expected in EXPECTED_DEPENDENCIES.get(package, {}).items():
        actual = dependency_map.get(dependency)
        if actual is None or actual.specifier != SpecifierSet(expected):
            _fail_gate(
                package,
                "artifact metadata",
                f"expected {dependency}{expected}, got {actual}",
            )
    for requirement in parsed_requirements:
        dependency = requirement.name.lower().replace("_", "-")
        if dependency.startswith("harnessbridge-") and dependency not in {
            "harnessbridge-cli",
        }:
            _fail_gate(
                package,
                "artifact metadata",
                f"unexpected sibling dependency {requirement}",
            )
    return members, version


def _verify_release_versions(versions: Mapping[str, str], *, scope: str) -> None:
    from packaging.specifiers import SpecifierSet
    from packaging.version import Version

    core_version_text = versions.get("harnessbridge")
    if core_version_text is None:
        _fail_gate(scope, "artifact versions", "harnessbridge wheel is missing")
    core_version = Version(core_version_text)
    if scope == "core":
        if core_version != Version(CORE_RELEASE_VERSION):
            _fail_gate(
                "harnessbridge",
                "release version",
                f"expected {CORE_RELEASE_VERSION}, got {core_version}",
            )
        print("[PASS] core / release version 0.1.0", flush=True)
        return

    for package, dependency_ranges in EXPECTED_DEPENDENCIES.items():
        if package not in versions:
            continue
        for dependency, expected_range in dependency_ranges.items():
            dependency_version = versions.get(dependency)
            if dependency_version is None:
                _fail_gate(
                    package,
                    "workspace compatibility",
                    f"required distribution {dependency!r} is missing",
                )
            if not SpecifierSet(expected_range).contains(
                Version(dependency_version), prereleases=True
            ):
                _fail_gate(
                    package,
                    "workspace compatibility",
                    f"{dependency} {dependency_version} is outside declared range "
                    f"{expected_range}",
                )
    print("[PASS] workspace / declared compatibility ranges", flush=True)


def _verify_artifacts(
    artifacts: dict[str, list[Path]], *, scope: str
) -> dict[str, Path]:
    from verify_install_matrix import verify_core_wheel_contents

    wheels: dict[str, Path] = {}
    versions: dict[str, str] = {}
    for package, package_artifacts in artifacts.items():
        wheel_path = next(path for path in package_artifacts if path.suffix == ".whl")
        sdist_path = next(
            path for path in package_artifacts if path.name.endswith(".tar.gz")
        )
        wheels[package] = wheel_path

        members, version = _verify_wheel_metadata(package, wheel_path)
        versions[package] = version
        license_files = [
            member
            for member in members
            if member.endswith(".dist-info/licenses/LICENSE")
        ]
        if len(license_files) != 1:
            _fail_gate(
                package,
                "artifact contents",
                f"expected one bundled license file, found {license_files}",
            )

        with zipfile.ZipFile(wheel_path) as wheel:
            empty_modules = [
                member
                for member in members
                if member.endswith(".py") and not wheel.read(member).strip()
            ]
            if empty_modules:
                _fail_gate(
                    package,
                    "artifact contents",
                    f"empty Python modules: {empty_modules}",
                )
            if any(
                "/tests/" in member or member.startswith("tests/") for member in members
            ):
                _fail_gate(
                    package,
                    "artifact contents",
                    "test sources are included in the wheel",
                )

            if package == "harnessbridge":
                entry_point_text = None
            else:
                expected_module = EXPECTED_WHEEL_MODULES[package]
                if expected_module not in members:
                    _fail_gate(
                        package,
                        "artifact contents",
                        f"missing provider/CLI module {expected_module}",
                    )
                entry_points = [
                    member
                    for member in members
                    if member.endswith(".dist-info/entry_points.txt")
                ]
                if len(entry_points) != 1:
                    _fail_gate(
                        package,
                        "artifact contents",
                        f"expected one entry_points.txt, found {entry_points}",
                    )
                entry_point_text = wheel.read(entry_points[0]).decode("utf-8")

        if package == "harnessbridge":
            verify_core_wheel_contents(wheel_path)
        else:
            entry_point_parser = configparser.ConfigParser()
            entry_point_parser.read_string(entry_point_text or "")
            for group, expected_entries in EXPECTED_ENTRY_POINTS[package].items():
                if not entry_point_parser.has_section(group):
                    _fail_gate(
                        package,
                        "artifact contents",
                        f"missing entry-point group {group!r}",
                    )
                for name, target in expected_entries.items():
                    actual = entry_point_parser.get(group, name, fallback=None)
                    if actual != target:
                        _fail_gate(
                            package,
                            "artifact contents",
                            f"expected {group} entry point {name}={target!r}, "
                            f"got {actual!r}",
                        )
        with tarfile.open(sdist_path, "r:gz") as archive:
            archive_members = archive.getmembers()
            source_names = {
                PurePosixPath(member.name).name for member in archive_members
            }
            package_info = [
                member
                for member in archive_members
                if PurePosixPath(member.name).name == "PKG-INFO"
            ]
            if len(package_info) != 1:
                _fail_gate(
                    package,
                    "sdist metadata",
                    f"expected one PKG-INFO file, found {len(package_info)}",
                )
            metadata_file = archive.extractfile(package_info[0])
            if metadata_file is None:
                _fail_gate(package, "sdist metadata", "PKG-INFO is unreadable")
            source_metadata = Parser().parsestr(metadata_file.read().decode("utf-8"))
            if (
                source_metadata.get("Name", "").lower().replace("_", "-") != package
                or source_metadata.get("Version") != version
            ):
                _fail_gate(
                    package,
                    "sdist metadata",
                    f"sdist metadata does not match wheel name/version "
                    f"{package!r}/{version!r}",
                )
        if not {"pyproject.toml", "README.md", "LICENSE"} <= source_names:
            _fail_gate(
                package,
                "sdist contents",
                "pyproject.toml, README.md, and LICENSE must be included",
            )
        run_gate(
            package,
            "twine check",
            [sys.executable, "-m", "twine", "check", *map(str, package_artifacts)],
            cwd=ROOT,
        )

    _verify_release_versions(versions, scope=scope)
    return wheels


def _venv_python(env_dir: Path) -> Path:
    if sys.platform == "win32":
        return env_dir / "Scripts" / "python.exe"
    return env_dir / "bin" / "python"


def _install_all_wheels(
    temp_root: Path,
    wheels: dict[str, Path],
    python_version: str,
    base_python: Path,
    distributions: tuple[tuple[str, Path], ...],
    *,
    scope: str,
) -> Path:
    env_dir = temp_root / f"{scope}-py{python_version}"
    expected_version = tuple(map(int, python_version.split(".")))
    version_check = f"import sys; assert sys.version_info[:2] == {expected_version!r}"
    run_gate(
        scope,
        f"Python {python_version} interpreter",
        [str(base_python), "-c", version_check],
        cwd=ROOT,
    )
    run_gate(
        scope,
        f"Python {python_version} clean wheel environment",
        [str(base_python), "-m", "venv", str(env_dir)],
        cwd=ROOT,
    )
    python = _venv_python(env_dir)
    run_gate(
        scope,
        f"install built wheels on Python {python_version}",
        [
            str(python),
            "-m",
            "pip",
            "install",
            "--quiet",
            *[str(wheels[package]) for package, _ in distributions],
        ],
        cwd=ROOT,
    )
    runtime_check = (
        "from importlib.metadata import version; "
        "import harnessbridge; "
        "from harnessbridge._version import __version__ as generated_version; "
        f"names = {tuple(package for package, _ in distributions)!r}; "
        "versions = {name: version(name) for name in names}; "
        "assert harnessbridge.__version__ == versions['harnessbridge'], "
        "(harnessbridge.__version__, versions); "
        "assert generated_version == harnessbridge.__version__, "
        "(generated_version, harnessbridge.__version__)"
    )
    run_gate(
        scope,
        f"Python {python_version} runtime and metadata version match",
        [str(python), "-c", runtime_check],
        cwd=ROOT,
    )
    return env_dir


def _provider_dry_runs(temp_root: Path, env_dir: Path, python_version: str) -> None:
    config_root = temp_root / "release-check-config"
    profiles_dir = config_root / "profiles"
    profiles_dir.mkdir(parents=True, exist_ok=True)
    config_path = config_root / "config.toml"
    config_path.write_text(
        'default_harness = "custom"\n\n[default_profile]\ncustom = "release-check"\n',
        encoding="utf-8",
    )
    profile_path = profiles_dir / "release-check.toml"
    profile_path.write_text(
        '[harness.custom]\nprofile = "release-check"\n\n'
        "[harness.custom.profiles.release-check]\n"
        'command = "hbridge-release-check-fixture"\n'
        'prompt_mode = "stdin"\n',
        encoding="utf-8",
    )
    hbridge_name = "Scripts/hbridge.exe" if sys.platform == "win32" else "bin/hbridge"
    hbridge = env_dir / hbridge_name
    for provider, package in PROVIDER_DISTRIBUTIONS:
        result = run_gate(
            package,
            f"provider dry-run (Python {python_version})",
            [
                str(hbridge),
                "--config-file",
                str(config_path),
                provider,
                "run",
                "Release readiness smoke check",
                "--dry-run",
                "--output",
                "json",
            ],
            cwd=ROOT,
            capture_output=True,
        )
        try:
            payload = json.loads(result.stdout or "")
        except json.JSONDecodeError as error:
            _fail_gate(package, "provider dry-run", f"stdout is not JSON: {error}")
        if payload.get("kind") != "dry_run":
            _fail_gate(package, "provider dry-run", f"unexpected payload: {payload}")
        if payload.get("summary", {}).get("harness") != provider:
            _fail_gate(
                package,
                "provider dry-run",
                f"unexpected harness in payload: {payload.get('summary')}",
            )


def run_release_check(scope: str) -> None:
    distributions = _distributions_for_scope(scope)
    expected_tag = CORE_RELEASE_TAG if scope == "core" else None
    _verify_worktrees(distributions, expected_tag=expected_tag)
    with TemporaryDirectory(
        prefix=f"harnessbridge-{scope}-release-check-"
    ) as temporary:
        temp_root = Path(temporary)
        build_root = temp_root / "build"
        build_root.mkdir()
        _test_distributions(distributions, scope=scope)
        _quality_gates(build_root, distributions)
        artifacts = _build_artifacts(temp_root / "artifacts", distributions)
        _verify_worktrees(distributions, expected_tag=expected_tag)
        wheels = _verify_artifacts(artifacts, scope=scope)
        run_gate(
            scope,
            "built-wheel install matrix",
            [
                sys.executable,
                str(ROOT / "scripts" / "verify_install_matrix.py"),
                "--scope",
                scope,
            ],
            cwd=ROOT,
        )
        _verify_worktrees(distributions, expected_tag=expected_tag)
        missing_python_versions: list[str] = []
        for python_version in PYTHON_RELEASE_MATRIX:
            python_name = f"python{python_version}"
            base_python = shutil.which(python_name)
            expected_version = tuple(map(int, python_version.split(".")))
            if base_python is None and sys.version_info[:2] == expected_version:
                base_python = sys.executable
            if base_python is None:
                missing_python_versions.append(python_name)
                print(
                    f"[PENDING] {scope} / Python {python_version}: "
                    f"interpreter {python_name!r} was not found",
                    flush=True,
                )
                continue
            env_dir = _install_all_wheels(
                temp_root,
                wheels,
                python_version,
                Path(base_python),
                distributions,
                scope=scope,
            )
            if scope == "workspace":
                _provider_dry_runs(temp_root, env_dir, python_version)
        if missing_python_versions:
            _fail_gate(
                scope,
                "supported Python wheel installation matrix",
                f"missing interpreters: {', '.join(missing_python_versions)}",
            )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run HarnessBridge release checks.")
    parser.add_argument(
        "--scope",
        choices=("core", "workspace"),
        required=True,
        help="release lane to certify",
    )
    arguments = parser.parse_args(argv)
    try:
        run_release_check(arguments.scope)
    except ReleaseGateFailure as error:
        print(str(error), file=sys.stderr, flush=True)
        return 1
    print("All local release gates passed. Human publication gates remain pending.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
