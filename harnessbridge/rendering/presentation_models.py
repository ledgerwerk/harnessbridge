from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True, frozen=True)
class PresentationRow:
    label: str
    value: str


@dataclass(slots=True, frozen=True)
class PresentationSection:
    title: str
    rows: tuple[PresentationRow, ...] = ()
    lines: tuple[str, ...] = ()
    body: str | None = None
    code_language: str | None = None


@dataclass(slots=True, frozen=True)
class PresentationDocument:
    heading: str
    sections: tuple[PresentationSection, ...] = ()
