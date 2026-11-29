from __future__ import annotations

from harnessbridge import HarnessClient, HarnessError, RunStatus


def main() -> int:
    client = HarnessClient(
        harness="pi",
        cwd=".",
        model="openai/gpt-5.1",
        session_mode="harnessbridge",
    )

    try:
        result = client.run(
            "Run pytest. If one test fails, fix only the first failure.",
            timeout=600,
            disable_extensions=True,
            collect_events=True,
            provider_options={
                "provider": "openai",
                "thinking": "high",
                "tools": ("shell",),
            },
        )
        result.raise_for_status()
    except HarnessError as exc:
        print(f"harnessbridge failed: {exc}")
        return 1

    print(result.summary_line)
    if result.usage and result.usage.total_tokens is not None:
        print(f"tokens: {result.usage.total_tokens}")
    if result.best_text:
        print(result.best_text)

    return 0 if result.status is RunStatus.SUCCEEDED else 1


if __name__ == "__main__":
    raise SystemExit(main())
