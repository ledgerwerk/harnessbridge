from __future__ import annotations

from harnessbridge import Runner, RunStatus


def main() -> int:
    runner = Runner(
        harness="opencode",
        cwd=".",
        model="github-copilot/gpt-5-mini",
        agent_name="build",
        session_mode="harnessbridge",
        disable_extensions=True,
        opencode_auto_title=True,
        opencode_title_prefix="hb-demo",
        collect_events=True,
    )

    final_status: RunStatus | None = None

    for item in runner.stream("Run lint and fix the first failure.", timeout=600):
        if item.kind == "stdout" and item.text:
            print(item.text, end="")
        elif item.kind == "stderr" and item.text:
            print(item.text, end="")
        elif item.kind == "event" and item.event:
            event_type = item.event.get("type") or item.event.get("event")
            print(f"[event] {event_type}")
        elif item.kind == "state" and item.state:
            print(f"[state] {item.state}")
        elif item.kind == "result" and item.result:
            final_status = item.result.status
            print(item.result.summary_line)

    return 0 if final_status is RunStatus.SUCCEEDED else 1


if __name__ == "__main__":
    raise SystemExit(main())
