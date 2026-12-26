"""What a source and a piece of evidence look like everywhere in the application."""

from typing import Any, Literal

from pydantic import BaseModel, Field

Ownership = Literal["mine", "someone_else"]
EvidenceKind = Literal["text", "speech", "visible_text", "ai_description"]


class Source(BaseModel):
    id: str
    title: str
    kind: str = "text"
    ownership: Ownership
    file_name: str | None = None
    sha256: str = ""
    details: dict[str, Any] = Field(default_factory=dict)


class Window(BaseModel):
    """Context shown with a passage (D-035), never stored and never evidence. `before` and `after`
    are (evidence ID, text) pairs of neighbouring units."""

    location: str | None = None
    note: str | None = None
    before: list[tuple[str, str]] = Field(default_factory=list)
    after: list[tuple[str, str]] = Field(default_factory=list)
    trimmed: bool = False


class EvidenceUnit(BaseModel):
    """A passage and where it came from. `char_start` and `char_end` index the source's text.

    `section` (numbered from 1 within the source), `heading` and `header` are set only when
    contextual chunks are on (D-035); `window` is the context attached for one question.
    """

    id: str
    source_id: str
    position: int
    text: str
    kind: EvidenceKind = "text"
    page: int | None = None
    paragraph: int | None = None
    char_start: int | None = None
    char_end: int | None = None
    start_seconds: float | None = None
    end_seconds: float | None = None
    section: int | None = None
    heading: str | None = None
    header: str | None = None
    window: Window | None = Field(default=None, exclude=True)
