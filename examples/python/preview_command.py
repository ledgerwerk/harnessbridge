from __future__ import annotations

import json

from harnessbridge import HarnessClient


def main() -> None:
    client = HarnessClient(harness="codex", cwd=".")
    preview = client.preview(
        "Fix failing tests without editing unrelated files.",
        model="gpt-5.1-codex",
        disable_extensions=True,
        provider_options={
            "sandbox": "workspace-write",
            "add_dirs": ("../shared",),
            "config_overrides": {"sandbox_policy.network_access": "enabled"},
        },
    )

    print(preview.summary_line)
    print(preview.command_display)
    print(json.dumps(preview.value_sources, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
