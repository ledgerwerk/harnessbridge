from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from types import TracebackType
from typing import Any

from harnessbridge.client import HarnessClient
from harnessbridge.models import RunResult, SessionMode


@dataclass(slots=True)
class WindowResult:
    runs: list[RunResult] = field(default_factory=list)
    duration_seconds: float = 0.0
    timed_out: bool = False


class CodingWindow:
    def __init__(
        self,
        client: HarnessClient,
        *,
        duration: timedelta,
        session_mode: SessionMode = "native",
        title: str | None = None,
    ) -> None:
        self._client = client
        self._duration = duration
        self._session_mode = session_mode
        self._title = title
        self._runs: list[RunResult] = []
        self._result: WindowResult | None = None

    def run(self, prompt: str, **overrides: Any) -> RunResult:
        remaining = self._remaining_timeout()
        if remaining is not None:
            overrides.setdefault("timeout", remaining)
        result = self._client.run(prompt, **overrides)
        self._runs.append(result)
        return result

    @property
    def runs(self) -> list[RunResult]:
        return list(self._runs)

    @property
    def result(self) -> WindowResult | None:
        return self._result

    def _remaining_timeout(self) -> float | None:
        if not self._runs:
            return self._duration.total_seconds()
        elapsed = sum(r.duration_seconds for r in self._runs)
        remaining = self._duration.total_seconds() - elapsed
        return max(0.0, remaining)

    def __enter__(self) -> CodingWindow:  # noqa: PYI034
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        total_duration = sum(r.duration_seconds for r in self._runs)
        self._result = WindowResult(
            runs=list(self._runs),
            duration_seconds=total_duration,
            timed_out=(
                (remaining := self._remaining_timeout()) is not None and remaining <= 0
            ),
        )
