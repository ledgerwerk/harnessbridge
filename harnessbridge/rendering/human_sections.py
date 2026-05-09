from __future__ import annotations

from harnessbridge.rendering.presentation_models import (
    PresentationDocument,
    PresentationSection,
)


def render_presentation_human(document: PresentationDocument) -> str:
    blocks = [document.heading]
    for section in document.sections:
        rendered = _render_section(section)
        if rendered:
            blocks.append(rendered)
    return "\n\n".join(blocks)


def _render_section(section: PresentationSection) -> str:
    lines = [f"{section.title}:"]
    lines.extend(f"- {row.label}: {row.value}" for row in section.rows)
    lines.extend(section.lines)
    if section.body is not None:
        if section.rows or section.lines:
            lines.append("")
        lines.append(section.body.rstrip())
    return "\n".join(lines)
