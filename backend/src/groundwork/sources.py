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


class EvidenceUnit(BaseModel):
    """A passage and where it came from. `char_start` and `char_end` index the source's text."""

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
