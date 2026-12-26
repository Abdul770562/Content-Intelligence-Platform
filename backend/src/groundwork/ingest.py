"""Turns text, PDF and DOCX files into passages that keep their exact location."""

import hashlib
import io
import re
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import PurePath
from typing import Any

import docx
import pypdfium2 as pdfium
from docx.oxml.ns import qn
from docx.table import Table

from groundwork.sources import EvidenceKind

MAX_FILE_BYTES = 20_000_000
MAX_UNPACKED_BYTES = 200_000_000
MAX_PDF_PAGES = 20
MAX_CHARS = 100_000
MAX_PASSAGE_CHARS = 600

# A sentence ends at . ! or ? before a space and a capital, digit or opening quote,
# but not after a common abbreviation or a list number such as "2.".
_SENTENCE_END = re.compile(
    r"(?<!\bMr\.)(?<!\bMrs\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bProf\.)(?<!\bSt\.)(?<!\bvs\.)"
    r"(?<!\be\.g\.)(?<!\bi\.e\.)(?<!\b\d\.)(?<!\b\d\d\.)(?<=[.!?])[\"'”’)]*\s+(?=[A-Z0-9\"'“‘(])"
)
_BLANK_LINE = re.compile(r"\n[^\S\n]*\n")
# Headings in plain text and PDFs (D-035): a short line on its own, without final punctuation.
_HEADING_MAX_CHARS = 80
_HEADING_MAX_WORDS = 10
_NUMBERING = re.compile(r"^(?:\d+(?:\.\d+)*\.\s+|\d+(?:\.\d+)+\s+)")
_MARKDOWN_HEADING = re.compile(r"^#{1,6}\s+")


class IngestError(Exception):
    """The file can't be used. The message is written for the author."""


@dataclass
class Passage:
    """`text` has single spaces. `start` and `end` give its exact place in the source's text."""

    text: str
    start: int
    end: int
    page: int | None = None
    paragraph: int | None = None
    kind: EvidenceKind = "text"
    start_seconds: float | None = None
    end_seconds: float | None = None
    section: int | None = None  # numbered from 1 within the source (D-035)
    heading: str | None = None


@dataclass
class Extracted:
    kind: str
    text: str
    passages: list[Passage]
    details: dict[str, Any] = field(default_factory=dict)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def extract(data: bytes, file_name: str) -> Extracted:
    """Read a file by its extension, and reject content that doesn't match."""
    extension = PurePath(file_name).suffix.lower()
    readers = {".txt": _read_text, ".md": _read_text, ".pdf": _read_pdf, ".docx": _read_docx}
    if extension not in readers:
        kind = extension or "A file without an extension"
        raise IngestError(f"{kind} can't be read. Use {', '.join(readers)}.")
    if not data:
        raise IngestError("The file is empty.")
    if len(data) > MAX_FILE_BYTES:
        raise IngestError(f"The file is larger than {MAX_FILE_BYTES // 1_000_000} MB.")
    result = readers[extension](data)
    if len(result.text) > MAX_CHARS:
        raise IngestError(f"The file has more than {MAX_CHARS:,} characters of text.")
    return result


def extract_text(text: str) -> Extracted:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    passages = split_passages(text)
    if not passages:
        raise IngestError("There is no text to read.")
    assign_sections(passages, line_headings(text))
    return Extracted("text", text, passages)


def line_headings(text: str) -> list[tuple[int, str]]:
    """(offset, heading) of each line that looks like a heading: at most 80 characters and 10
    words, starting with a letter (after a Markdown # or a numbering such as "2." or "2.1"), with
    no final punctuation, after a blank line, the start or a finished sentence, and followed by a
    line of body text that starts a sentence. Anything doubtful is not a heading."""
    lines, offset = [], 0
    for line in text.replace("\f", "\n").split("\n"):
        lines.append((offset, line))
        offset += len(line) + 1
    found = []
    for index, (offset, line) in enumerate(lines):
        title = _NUMBERING.sub("", _MARKDOWN_HEADING.sub("", line.strip()))
        if (
            not title
            or len(line.strip()) > _HEADING_MAX_CHARS
            or len(title.split()) > _HEADING_MAX_WORDS
            or not title[0].isalpha()
            or title[-1] in ".,;:!?-|"
        ):
            continue
        previous = lines[index - 1][1].strip() if index else ""
        if previous and previous[-1] not in ".!?":
            continue
        following = next((t.strip() for _, t in lines[index + 1 :] if t.strip()), "")
        if not following or not (following[0].isupper() or following[0].isdigit()):
            continue
        if not (re.search(r"[.!?]", following) or len(following) > _HEADING_MAX_CHARS):
            continue
        found.append((offset + len(line) - len(line.lstrip()), title))
    return found


def assign_sections(passages: list[Passage], headings: list[tuple[int, str]]) -> None:
    """Give each passage the section that the last heading at or before it starts. Text before
    the first heading is a section without a heading. Sections are numbered from 1 in order."""
    starts = [offset for offset, _ in headings]
    numbers: dict[int, int] = {}
    for passage in passages:
        raw = sum(start <= passage.start for start in starts)
        passage.section = numbers.setdefault(raw, len(numbers) + 1)
        passage.heading = headings[raw - 1][1] if raw else None


def split_passages(
    text: str, offset: int = 0, page: int | None = None, paragraph: int | None = None
) -> list[Passage]:
    """One passage per sentence. A blank line always ends one, and very long ones are cut."""
    ends = {m.end() for m in _SENTENCE_END.finditer(text)}
    ends |= {m.end() for m in _BLANK_LINE.finditer(text)}
    passages = []
    start = 0
    for end in sorted(ends | {len(text)}):
        for a, b in _cut(text, start, end):
            raw = text[a:b]
            if flat := " ".join(raw.split()):
                a += len(raw) - len(raw.lstrip())
                b -= len(raw) - len(raw.rstrip())
                passages.append(Passage(flat, offset + a, offset + b, page, paragraph))
        start = end
    return passages


def sentences(text: str) -> list[str]:
    """Split a draft's text, so that each sentence gets its own check. Quotations stay whole."""
    parts = []
    start = 0
    for match in _SENTENCE_END.finditer(text):
        part = text[start : match.end()]
        if (part.count('"') + part.count("\u201c") + part.count("\u201d")) % 2 == 0:
            parts.append(part.strip())
            start = match.end()
    return [p for p in [*parts, text[start:].strip()] if p]


def _cut(text: str, start: int, end: int) -> Iterator[tuple[int, int]]:
    while end - start > MAX_PASSAGE_CHARS:
        limit = start + MAX_PASSAGE_CHARS
        space = max(text.rfind(c, start + 1, limit) for c in " \n")
        middle = space if space > start else limit
        yield start, middle
        start = middle
    yield start, end


def _read_text(data: bytes) -> Extracted:
    encoding = "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    try:
        text = data.decode(encoding)
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    if "\x00" in text or text.count("�") > len(text) / 100:
        raise IngestError("This isn't a text file.")
    return extract_text(text)


def _read_pdf(data: bytes) -> Extracted:
    try:
        pdf = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as error:
        if "password" in str(error).lower():
            raise IngestError("The PDF is password-protected.") from error
        raise IngestError("The PDF is damaged or isn't a PDF.") from error
    try:
        count = len(pdf)
        if count > MAX_PDF_PAGES:
            raise IngestError(f"The PDF has {count} pages. The limit is {MAX_PDF_PAGES}.")
        text = ""
        passages: list[Passage] = []
        without_text = []
        for number in range(1, count + 1):
            try:
                content = pdf[number - 1].get_textpage().get_text_bounded()
            except pdfium.PdfiumError as error:
                raise IngestError(f"Page {number} of the PDF is damaged.") from error
            content = content.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
            # PDFium marks a hyphen that splits a word across two lines.
            content = re.sub("[\x02￾]\n?", "", content)
            found = split_passages(content, len(text), page=number)
            if not found:
                without_text.append(number)
            passages += found
            text += content + "\f"
        metadata = dict(pdf.get_metadata_dict(skip_empty=True))
    finally:
        pdf.close()
    if not passages:
        raise IngestError("The PDF has no selectable text. Scanned pages aren't supported.")
    assign_sections(passages, line_headings(text))
    details: dict[str, Any] = {"pages": count, "metadata": metadata}
    if without_text:
        details["pages_without_text"] = without_text
    return Extracted("pdf", text, passages, details)


def _read_docx(data: bytes) -> Extracted:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(f.file_size for f in archive.infolist()) > MAX_UNPACKED_BYTES:
                raise IngestError("The document is too large when unpacked.")
        document = docx.Document(io.BytesIO(data))
        blocks = [
            (text, _is_heading(block))
            for block in document.iter_inner_content()
            for text in _block_texts(block)
        ]
        properties = document.core_properties
        metadata = {
            "title": properties.title,
            "author": properties.author,
            "created": properties.created.isoformat() if properties.created else "",
        }
        tracked = next(document.element.iter(qn("w:ins"), qn("w:del")), None) is not None
    except IngestError:
        raise
    except Exception as error:  # python-docx raises many types for damaged files
        raise IngestError("The document is damaged or isn't a DOCX file.") from error
    text = ""
    passages: list[Passage] = []
    headings: list[tuple[int, str]] = []  # from the heading styles only (D-035)
    for number, (block, heading) in enumerate(((b, h) for b, h in blocks if b.strip()), start=1):
        if heading:
            headings.append((len(text), " ".join(block.split())))
        passages += split_passages(block, len(text), paragraph=number)
        text += block + "\n\n"
    if not passages:
        raise IngestError("The document has no text.")
    assign_sections(passages, headings)
    details: dict[str, Any] = {"metadata": {k: v for k, v in metadata.items() if v}}
    if tracked:
        details["warning"] = "Has tracked changes. Inserted text that isn't accepted is missing."
    return Extracted("docx", text, passages, details)


def _is_heading(block: Any) -> bool:
    """A paragraph with a Title or Heading style. Table rows never are."""
    if isinstance(block, Table):
        return False
    try:
        name = block.style.name or ""
    except Exception:  # a style the document doesn't define
        return False
    return name == "Title" or name.startswith("Heading")


def _block_texts(block: Any) -> list[str]:
    """A paragraph, or one text per table row."""
    if not isinstance(block, Table):
        return [block.text]
    rows = []
    for row in block.rows:
        # A merged cell is returned once for every column it covers.
        cells = {cell._tc: " ".join(cell.text.split()) for cell in row.cells}
        rows.append(" | ".join(t for t in cells.values() if t))
    return rows
