from __future__ import annotations

from pathlib import Path

from harnessbridge import BenchmarkMatrix, HarnessClient, Scenario, SetupProfile

matrix = BenchmarkMatrix(
    scenarios=[
        Scenario(
            id="docs-review",
            prompt="Review README.md and suggest three concrete improvements.",
            cwd=Path("."),
        ),
        Scenario(
            id="tests-plan",
            prompt="Inspect tests and identify the weakest missing coverage.",
            cwd=Path("."),
        ),
    ],
    harnesses=[
        HarnessClient(harness="pi", cwd=".", session_mode="harnessbridge"),
        HarnessClient(harness="codex", cwd=".", session_mode="harnessbridge"),
    ],
    setups=[
        SetupProfile(id="extensions-off", disable_extensions=True),
    ],
)

report = matrix.run(timeout_per_case=600)
report.write_json(".hbridge/benchmark-report.json")
