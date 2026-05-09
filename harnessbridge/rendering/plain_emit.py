from __future__ import annotations

from typing import Literal

from harnessbridge.config import RuntimeConfig
from harnessbridge.models import RunResult
from harnessbridge.rendering.live import LiveRenderer
from harnessbridge.rendering.live_presentation import LivePresentationRenderer
from harnessbridge.rendering.plain_helpers import (
    emit_final_message_result as _emit_final_message_result,
)
from harnessbridge.rendering.plain_helpers import (
    emit_human_result as _emit_human_result,
)
from harnessbridge.rendering.plain_helpers import emit_raw_result as _emit_raw_result


def emit_human_result(
    result: RunResult,
    runtime_config: RuntimeConfig,
    *,
    live_renderer: LiveRenderer | LivePresentationRenderer | None,
    structured_output: bool,
    show_events: bool = False,
    event_filter: frozenset[str] | None = None,
    hide_stdout: bool = False,
    use_rich: bool = False,
    verbosity: Literal["compact", "normal", "verbose"] = "normal",
    extra_notices: list[str] | None = None,
) -> None:
    _emit_human_result(
        result,
        runtime_config,
        live_renderer=live_renderer,
        structured_output=structured_output,
        show_events=show_events,
        event_filter=event_filter,
        hide_stdout=hide_stdout,
        use_rich=use_rich,
        verbosity=verbosity,
        extra_notices=extra_notices,
    )


def emit_raw_result(
    result: RunResult,
    live_renderer: LiveRenderer | LivePresentationRenderer | None,
    *,
    hide_stdout: bool = False,
) -> None:
    _emit_raw_result(result, live_renderer, hide_stdout=hide_stdout)


def emit_final_message_result(
    result: RunResult,
    live_renderer: LiveRenderer | LivePresentationRenderer | None,
    *,
    hide_stdout: bool = False,
) -> None:
    _emit_final_message_result(result, live_renderer, hide_stdout=hide_stdout)
