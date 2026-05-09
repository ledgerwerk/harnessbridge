from __future__ import annotations

from harnessbridge.rendering.live_events import new_live_presentation_state
from harnessbridge.rendering.live_presentation import (
    live_compact_line,
    render_live_presentation,
)


def test_render_live_presentation_includes_sections() -> None:
    state = new_live_presentation_state(harness="codex", model="gpt-5")
    state.session_title = "rtd:123: fix tests"
    state.active_step = "Running tests"
    state.active_tool = "bash"
    state.active_command = "pytest tests/test_cli.py"
    state.recent_messages.extend(["Investigating failure", "Applying fix"])
    state.recent_output.extend(["collected 4 items", ".... [100%]"])
    state.completed_steps.extend(["tool finished"])
    state.warnings.extend(["stderr: warning"])
    state.event_count = 5

    lines = render_live_presentation(
        state,
        elapsed_seconds=1.2,
        max_steps=12,
        include_stdout=True,
        style="plain",
    )

    text = "\n".join(lines)
    assert "RUN  codex/gpt-5" in text
    assert "Current step:" in text
    assert "Active tool:" in text
    assert "Active command:" in text
    assert "Recent messages:" in text
    assert "Recent output:" in text
    assert "Completed:" in text
    assert "Warnings:" in text


def test_live_compact_line_prefers_active_command() -> None:
    state = new_live_presentation_state(harness="codex", model=None)
    state.status = "running"
    state.active_command = "pytest tests/test_cli.py"

    line = live_compact_line(state, elapsed_seconds=2.5)

    assert line.startswith("[live] 2.5s codex running:")
    assert "pytest tests/test_cli.py" in line
