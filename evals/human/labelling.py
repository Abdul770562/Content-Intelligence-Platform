"""Shared parts of the human labelling: label schema, workbook files and agreement statistics.

Label schema. People choose one of four labels. They are the app's own status names
(`backend/src/groundwork/agent/records.py`, `CheckStatus`), shown in plain words:

    Supported                  supported
    Contradicted               contradicted
    Unsupported                unsupported
    Needs author confirmation  needs_confirmation

The app has two more statuses. `conflicting` (some sources support the sentence, another says
otherwise) is labelled Contradicted by people, with a note; `FROM_APP` maps it so. `not_checked`
(opinions, questions, calls to action) doesn't occur: every sampled statement is a claim.
"""

import io
import math
import zipfile
from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from openpyxl import Workbook, load_workbook

LABELS = {
    "Supported": "supported",
    "Contradicted": "contradicted",
    "Unsupported": "unsupported",
    "Needs author confirmation": "needs_confirmation",
}
CODES = list(LABELS.values())
NAMES = {code: name for name, code in LABELS.items()}
FROM_APP = {
    "supported": "supported",
    "contradicted": "contradicted",
    "conflicting": "contradicted",
    "unsupported": "unsupported",
    "needs_confirmation": "needs_confirmation",
}
# The numbered rules of LABELLING_GUIDE.md, for notes and adjudication.
RULES = ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "Other"]
WORKBOOKS = ("owner", "labeller-1", "labeller-2")
STATEMENTS = "Statements"
SOURCES = "Sources"
HEADERS = ["ID", "Statement", "Earlier in the post", "Sources", "Label", "Notes"]
FIXED_TIME = datetime(2026, 1, 1)


class Labels(NamedTuple):
    """What one person entered. `labels` has a code, or None for a missing or invalid label."""

    labels: dict[str, str | None]
    notes: dict[str, str]
    missing: list[str]
    invalid: dict[str, str]  # ID -> what was entered


def parse_label(value: object) -> str | None:
    """The label code for what a person entered, ignoring case and spaces. None if not a label."""
    text = " ".join(str(value).split()).lower()
    return next((code for name, code in LABELS.items() if name.lower() == text), None)


def read_labels(path: Path, expected_ids: Sequence[str]) -> Labels:
    """Read one filled workbook. Raises ValueError if its IDs aren't the expected ones."""
    sheet = load_workbook(path, read_only=True, data_only=True)[STATEMENTS]
    rows = list(sheet.iter_rows(values_only=True))
    if [str(h) for h in rows[0][: len(HEADERS)]] != HEADERS:
        raise ValueError(f"{path.name}: the columns were changed.")
    labels: dict[str, str | None] = {}
    notes: dict[str, str] = {}
    missing: list[str] = []
    invalid: dict[str, str] = {}
    for row in rows[1:]:
        if not row or row[0] is None:
            continue
        sid, value, note = str(row[0]), row[4], row[5]
        if sid in labels:
            raise ValueError(f"{path.name}: {sid} appears twice.")
        notes[sid] = "" if note is None else str(note).strip()
        if value is None or not str(value).strip():
            labels[sid] = None
            missing.append(sid)
        elif code := parse_label(value):
            labels[sid] = code
        else:
            labels[sid] = None
            invalid[sid] = str(value)
    if sorted(labels) != sorted(expected_ids):
        lost = sorted(set(expected_ids) - labels.keys())
        extra = sorted(labels.keys() - set(expected_ids))
        raise ValueError(f"{path.name}: statement IDs changed. Missing {lost}, unknown {extra}.")
    return Labels(labels, notes, missing, invalid)


def save_workbook(workbook: Workbook, path: Path) -> None:
    """Save so that the same content always gives the same bytes: no clock times inside."""
    workbook.properties.created = FIXED_TIME
    workbook.properties.modified = FIXED_TIME
    raw = io.BytesIO()
    workbook.save(raw)
    path.write_bytes(stable_zip(raw.getvalue(), fix_core=True))


def stable_zip(data: bytes, fix_core: bool = False) -> bytes:
    """The same archive with fixed file times, and fixed dates in an Office file's properties."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as old, zipfile.ZipFile(out, "w") as new:
        for item in old.infolist():
            body = old.read(item.filename)
            if fix_core and item.filename == "docProps/core.xml":
                body = _fixed_dates(body)
            info = zipfile.ZipInfo(item.filename, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            new.writestr(info, body)
    return out.getvalue()


def _fixed_dates(core: bytes) -> bytes:
    """openpyxl writes the time of saving as the modification date, whatever it is told."""
    import re

    stamp = FIXED_TIME.strftime("%Y-%m-%dT%H:%M:%SZ").encode()
    return re.sub(
        rb"(<dcterms:(?:created|modified)[^>]*>)[^<]*(<)", rb"\g<1>" + stamp + rb"\2", core
    )


# --- agreement


def cohen_kappa(a: Sequence[str], b: Sequence[str]) -> float:
    """Agreement of two people beyond chance. NaN if chance alone predicts full agreement."""
    if len(a) != len(b) or not a:
        raise ValueError("Two equally long, non-empty lists of labels are needed.")
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b, strict=True)) / n
    first, second = Counter(a), Counter(b)
    expected = sum(first[c] * second[c] for c in first.keys() | second.keys()) / n**2
    if expected == 1:
        return math.nan
    return (observed - expected) / (1 - expected)


def fleiss_kappa(counts: Sequence[Sequence[int]]) -> float:
    """Agreement of several people beyond chance.

    `counts[i][j]`: how many people gave item i the category j. Every item must have the same
    number of ratings, at least two.
    """
    if not counts:
        raise ValueError("No items.")
    raters = sum(counts[0])
    if raters < 2 or any(sum(row) != raters for row in counts):
        raise ValueError("Every item needs the same number of ratings, at least two.")
    items = len(counts)
    agreement = [(sum(c * c for c in row) - raters) / (raters * (raters - 1)) for row in counts]
    observed = sum(agreement) / items
    shares = [sum(row[j] for row in counts) / (items * raters) for j in range(len(counts[0]))]
    expected = sum(p * p for p in shares)
    if expected == 1:
        return math.nan
    return (observed - expected) / (1 - expected)


def eligible(rows: Sequence[dict]) -> tuple[dict[str, str], Counter]:
    """Reference labels a checker evaluation may score against, and what was left out, by reason.

    `rows` are the lines of a hybrid `dev_labels.csv`. Only `construction` and `panel_unanimous`
    labels count. Uncertain statements (disagreement, invalid, context_overflow) are never scored;
    report the returned counts beside every result.
    """
    usable, left_out = {}, Counter()
    for row in rows:
        if row["label_source"] in ("construction", "panel_unanimous") and row["label"] in CODES:
            usable[row["anon_id"]] = row["label"]
        else:
            left_out[row.get("uncertain_reason") or row["label_source"]] += 1
    return usable, left_out


def category_counts(
    ratings: Sequence[Sequence[str]], categories: Sequence[str] = CODES
) -> list[list[int]]:
    """Per item, how many people chose each category: the input of `fleiss_kappa`."""
    return [[row.count(c) for c in categories] for row in ratings]


def confusion(
    a: Sequence[str], b: Sequence[str], categories: Sequence[str] = CODES
) -> list[list[int]]:
    """Rows: the first person's label. Columns: the second person's."""
    matrix = [[0] * len(categories) for _ in categories]
    for x, y in zip(a, b, strict=True):
        matrix[categories.index(x)][categories.index(y)] += 1
    return matrix
