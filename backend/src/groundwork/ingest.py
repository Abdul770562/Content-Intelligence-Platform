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
    return Extracted("text", text, passages)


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
        blocks = [text for block in document.iter_inner_content() for text in _block_texts(block)]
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
    for number, block in enumerate((b for b in blocks if b.strip()), start=1):
        passages += split_passages(block, len(text), paragraph=number)
        text += block + "\n\n"
    if not passages:
        raise IngestError("The document has no text.")
    details: dict[str, Any] = {"metadata": {k: v for k, v in metadata.items() if v}}
    if tracked:
        details["warning"] = "Has tracked changes. Inserted text that isn't accepted is missing."
    return Extracted("docx", text, passages, details)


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
