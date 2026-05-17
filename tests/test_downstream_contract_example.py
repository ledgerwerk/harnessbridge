from __future__ import annotations

from datetime import datetime, timezone

import pytest

from harnessbridge import (
    AccessPolicy,
    HarnessRunSpec,
    Runner,
    RunResult,
    RunStatus,
    TokenCost,
    TokenUsage,
    result_from_dict,
)


@pytest.fixture
def sample_result() -> RunResult:
    timestamp = datetime(2026, 4, 28, tzinfo=timezone.utc)
    return RunResult(
        harness="pi",
        status=RunStatus.SUCCEEDED,
        prompt="fix tests",
        cwd="/tmp/project",
        command=["pi", "run", "fix tests"],
        returncode=0,
        pid=123,
        started_at=timestamp,
        finished_at=timestamp,
        duration_seconds=1.0,
        completion_method="process_exit",
        stdout="done\n",
        stderr="",
        done_file=None,
        usage=TokenUsage(
            input_tokens=12,
            output_tokens=4,
            reasoning_tokens=2,
            total_tokens=18,
            cost=TokenCost(total=0.5),
        ),
        usage_raw={"total_tokens": 18},
        usage_source="message_end",
    )


def test_downstream_can_store_and_restore_result(sample_result: RunResult) -> None:
    payload = sample_result.to_dict()
    restored = result_from_dict(payload)

    assert restored.status is RunStatus.SUCCEEDED
    assert restored.to_dict()["status"] == "succeeded"


def test_downstream_can_type_usage_without_internal_imports(
    sample_result: RunResult,
) -> None:
    usage = sample_result.usage
    assert (
        usage is None
        or usage.total_tokens is None
        or isinstance(usage.total_tokens, int)
    )
    assert usage is None or usage.cost is None or isinstance(usage.cost.total, float)
    assert (
        usage is None
        or usage.prompt_tokens is None
        or isinstance(usage.prompt_tokens, int)
    )
    assert (
        usage is None
        or usage.completion_tokens is None
        or isinstance(usage.completion_tokens, int)
    )


def test_downstream_can_configure_runner_without_internal_imports() -> None:
    runner = Runner(harness="pi", model="github-copilot/gpt-5-mini", timeout=300)
    assert runner.harness == "pi"


def test_downstream_can_construct_access_policy_run_spec() -> None:
    spec = HarnessRunSpec(
        harness="codex",
        env={"AGENTROOM": "1"},
        read_roots=(),
        write_roots=(),
        access=AccessPolicy(sandbox="read-only", approval="on-request"),
    )
    assert spec.access is not None
    assert spec.access.sandbox == "read-only"
