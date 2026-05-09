from __future__ import annotations

from dataclasses import dataclass

from harnessbridge.cli.cli_options import LiveStyle
from harnessbridge.rendering.cli import LivePresentationRenderer, LiveRenderer


@dataclass(slots=True, frozen=True)
class LiveRenderOptions:
    hide_stdout: bool = False
    live_style: LiveStyle = "plain"
    live_max_steps: int = 12
    live_include_stdout: bool = False


def build_live_renderer(
    *,
    options: LiveRenderOptions,
    live_view: str,
    structured_output: bool,
    runtime_harness: str | None,
    runtime_model: str | None,
    output_mode: str | None,
    event_filter: frozenset[str] | None,
) -> LiveRenderer | LivePresentationRenderer:
    json_output = output_mode in {"json", "jsonl"}
    if live_view == "presentation" and structured_output:
        return LivePresentationRenderer(
            structured_output=True,
            json_output=json_output,
            harness=runtime_harness,
            model=runtime_model,
            hide_stdout=options.hide_stdout,
            event_filter=event_filter,
            live_style=options.live_style,
            live_max_steps=options.live_max_steps,
            live_include_stdout=options.live_include_stdout,
        )
    if live_view == "events" and structured_output:
        return LiveRenderer(
            structured_output=True,
            json_output=json_output,
            mode="events",
            harness=runtime_harness,
            model=runtime_model,
            hide_stdout=options.hide_stdout,
            event_filter=event_filter,
        )
    return LiveRenderer(
        structured_output=structured_output,
        json_output=json_output,
        mode="spinner",
        harness=runtime_harness,
        model=runtime_model,
        hide_stdout=options.hide_stdout,
        event_filter=event_filter,
    )


__all__ = ["LiveRenderOptions", "build_live_renderer"]
