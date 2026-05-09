from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path
from typing import Any

from harnessbridge.client import HarnessClient


@dataclass(slots=True, frozen=True)
class Scenario:
    id: str
    prompt: str
    cwd: Path | None = None
    expected_checks: tuple[str, ...] = ()
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass(slots=True, frozen=True)
class SetupProfile:
    id: str
    env: dict[str, str] = field(default_factory=dict)
    disable_extensions: bool = False
    clean_session: bool = True
    isolated_home: bool = True


@dataclass(slots=True, frozen=True)
class BenchmarkCase:
    scenario: Scenario
    client: HarnessClient
    setup: SetupProfile


@dataclass(slots=True)
class BenchmarkCaseResult:
    scenario_id: str
    harness: str
    setup_id: str
    status: str
    duration_seconds: float
    result: Any = None
    error: str | None = None


@dataclass(slots=True)
class BenchmarkReport:
    results: list[BenchmarkCaseResult] = field(default_factory=list)

    def write_json(self, path: str | Path) -> None:
        data = {
            "results": [
                {
                    "scenario_id": r.scenario_id,
                    "harness": r.harness,
                    "setup_id": r.setup_id,
                    "status": r.status,
                    "duration_seconds": r.duration_seconds,
                    "error": r.error,
                }
                for r in self.results
            ]
        }
        Path(path).write_text(
            json.dumps(data, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )


@dataclass(slots=True)
class BenchmarkMatrix:
    scenarios: list[Scenario] = field(default_factory=list)
    harnesses: list[HarnessClient] = field(default_factory=list)
    setups: list[SetupProfile] = field(default_factory=list)

    def run(
        self, *, timeout_per_case: float | None = None
    ) -> BenchmarkReport:
        if not self.setups:
            setups = [SetupProfile(id="default")]
        else:
            setups = self.setups

        report = BenchmarkReport()
        for scenario in self.scenarios:
            for client in self.harnesses:
                for setup in setups:
                    result = self._run_case(
                        scenario, client, setup, timeout_per_case
                    )
                    report.results.append(result)
        return report

    def _run_case(
        self,
        scenario: Scenario,
        client: HarnessClient,
        setup: SetupProfile,
        timeout_per_case: float | None,
    ) -> BenchmarkCaseResult:
        try:
            kwargs: dict[str, Any] = {}
            if timeout_per_case is not None:
                kwargs["timeout"] = timeout_per_case
            if scenario.cwd is not None:
                kwargs["cwd"] = str(scenario.cwd)

            result = client.run(scenario.prompt, **kwargs)
            return BenchmarkCaseResult(
                scenario_id=scenario.id,
                harness=client.harness,
                setup_id=setup.id,
                status=result.status.value,
                duration_seconds=result.duration_seconds,
                result=result,
            )
        except Exception as exc:
            return BenchmarkCaseResult(
                scenario_id=scenario.id,
                harness=client.harness,
                setup_id=setup.id,
                status="error",
                duration_seconds=0.0,
                error=str(exc),
            )
