from __future__ import annotations

from typing import Literal

from harnessbridge.config import RuntimeConfig
from harnessbridge.models import RunResult
from harnessbridge.rendering.live import LiveRenderer
from harnessbridge.rendering.live_presentation import LivePresentationRenderer
from harnessbridge.rendering.plain_helpers import (
    build_result_document as _build_result_document,
)
from harnessbridge.rendering.plain_helpers import (
    render_result_body as _render_result_body,
)
from harnessbridge.rendering.plain_helpers import (
    render_result_markdown as _render_result_markdown,
)
from harnessbridge.rendering.plain_helpers import (
    render_result_summary as _render_result_summary,
)
from harnessbridge.rendering.presentation_models import PresentationDocument


def render_result_markdown(
    result: RunResult,
    runtime_config: RuntimeConfig,
    *,
    live_renderer: LiveRenderer | LivePresentationRenderer | None,
    structured_output: bool,
    show_events: bool = False,
    event_filter: frozenset[str] | None = None,
    hide_stdout: bool = False,
    verbosity: Literal["compact", "normal", "verbose"] = "normal",
    extra_notices: list[str] | None = None,
) -> str:
    return _render_result_markdown(
        result,
        runtime_config,
        live_renderer=live_renderer,
        structured_output=structured_output,
        show_events=show_events,
        event_filter=event_filter,
        hide_stdout=hide_stdout,
        verbosity=verbosity,
        extra_notices=extra_notices,
    )


def build_result_document(
    result: RunResult,
    runtime_config: RuntimeConfig,
    *,
    live_renderer: LiveRenderer | LivePresentationRenderer | None,
    structured_output: bool,
    show_events: bool,
    event_filter: frozenset[str] | None,
    hide_stdout: bool,
    verbosity: Literal["compact", "normal", "verbose"],
    extra_notices: list[str] | None,
) -> tuple[PresentationDocument, str | None]:
    return _build_result_document(
        result,
        runtime_config,
        live_renderer=live_renderer,
        structured_output=structured_output,
        show_events=show_events,
        event_filter=event_filter,
        hide_stdout=hide_stdout,
        verbosity=verbosity,
        extra_notices=extra_notices,
    )


def render_result_summary(result: RunResult, runtime_config: RuntimeConfig) -> str:
    return _render_result_summary(result, runtime_config)


def render_result_body(
    result: RunResult,
    live_renderer: LiveRenderer | LivePresentationRenderer | None,
    *,
    hide_stdout: bool,
) -> str | None:
    return _render_result_body(result, live_renderer, hide_stdout=hide_stdout)
