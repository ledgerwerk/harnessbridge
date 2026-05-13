from __future__ import annotations

from pathlib import Path

from harnessbridge.adapters.codex import CodexHarness


class CodeHarness(CodexHarness):
    name = "code"
    executable = "code"

    def completion_hint(self) -> str | None:
        return "code exec exits after one-shot completion"

    def config_env(self, *, primary_config_root: Path | None) -> dict[str, str]:
        if primary_config_root is None:
            return {}
        harness_root = primary_config_root / "harnesses" / self.name
        if not harness_root.exists() or not harness_root.is_dir():
            return {}
        return {"CODE_HOME": str(harness_root)}
