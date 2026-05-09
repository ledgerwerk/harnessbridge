from __future__ import annotations

from harnessbridge.rendering.presentation_models import (
    PresentationDocument,
    PresentationSection,
)


def render_presentation_markdown(
    document: PresentationDocument,
    *,
    heading_level: int = 1,
) -> str:
    lines = [f"{'#' * heading_level} {document.heading}"]
    for section in document.sections:
        rendered = _render_section(section, level=heading_level + 1)
        if rendered:
            lines.extend(["", *rendered])
    return "\n".join(lines).rstrip() + "\n"


def _render_section(
    section: PresentationSection,
    *,
    level: int,
) -> list[str]:
    lines = [f"{'#' * level} {section.title}"]
    lines.extend(f"- **{row.label}:** {row.value}" for row in section.rows)
    for line in section.lines:
        lines.append(line if line.startswith("- ") else f"- {line}")
    if section.body is not None:
        if section.rows or section.lines:
            lines.append("")
        language = section.code_language or "text"
        lines.extend(["```" + language, section.body.rstrip(), "```"])
    return lines
