from __future__ import annotations

from datetime import timedelta

from harnessbridge import CodingWindow, HarnessClient

client = HarnessClient(harness="opencode", cwd=".", session_mode="persistent")

with CodingWindow(
    client, duration=timedelta(minutes=20), title="docs-refresh"
) as window:
    first = window.run("Review README.md and identify missing examples.")
    if first.ok:
        window.run("Apply the smallest README example improvement and run docs checks.")

summary = window.result
if summary is not None:
    print(f"runs: {len(summary.runs)}")
    print(f"duration: {summary.duration_seconds:.1f}s")
    print(f"timed out: {summary.timed_out}")
