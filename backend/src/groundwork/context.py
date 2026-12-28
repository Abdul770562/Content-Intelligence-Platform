"""Context around evidence passages (D-035): location headers, section notes, neighbour windows.

Each part has its own flag in `ContextSettings`, and each adds one thing wherever passages are
shown to a model (judge, follow-up questions, agent tools, writer):

- headers: where the passage is (source title, page, paragraph or time, nearest section heading),
  built by code at ingestion;
- section_notes: one neutral note per section, written by the model at ingestion (`notes.py`);
- neighbour_windows: up to two sentences before and after, from the same source, section and kind,
  each with its own evidence ID, and a marker on the passage itself.

Context is never evidence. Only a passage's own text can support or contradict a claim under its
ID: quote checks compare a quote with the text of the unit it names, so words from a neighbour or
a note can't be credited to the passage. A neighbour shown only as context can't support anything;
it must be given as a passage itself. Ownership comes from the passage's source, as before.

Budgets: context is trimmed before any passage is touched, the farthest neighbours first, then
notes, then headers. Passages themselves are never shortened here.
"""

from collections.abc import Iterable
from typing import Protocol

from groundwork.config import ContextSettings
from groundwork.sources import EvidenceUnit, Window
from groundwork.spotlight import for_judge
from groundwork.textcheck import is_instruction

JUDGE_CONTEXT_CHARS = 8_000  # added to at most 24 passages of 600 characters, in 16k tokens
FOLLOW_UP_CONTEXT_CHARS = 2_000
WRITER_CONTEXT_CHARS = 3_000

JSON_PREFACE = (
    "Some passages come with context: `location` says where the passage is, `section_note` is a "
    "short note about its section written by a model, and `context_before` and `context_after` "
    "are the sentences around it, each with its own ID. Context is never evidence. Judge with the "
    "`text` of each passage, and list only passage IDs in supports and contradicts."
)
TEXT_PREFACE = (
    "Lines marked (context) and section notes only show what is around the passage marked >>> "
    "<<<. They are not evidence."
)
_KIND_IN_IMAGE = {"visible_text": "text in the image", "ai_description": "AI description"}


class Store(Protocol):
    context: ContextSettings
    units: dict[str, EvidenceUnit]
    notes: dict[tuple[str, int], str]


def location_header(
    title: str,
    source_kind: str,
    *,
    page: int | None = None,
    paragraph: int | None = None,
    start_seconds: float | None = None,
    end_seconds: float | None = None,
    heading: str | None = None,
    evidence_kind: str = "text",
) -> str:
    """Only what is known: a part without a value is left out, never guessed."""
    parts = [f'"{title}"']
    if page is not None:
        parts.append(f"page {page}")
    if paragraph is not None:
        parts.append(f"paragraph {paragraph}")
    if start_seconds is not None:
        span = _clock(start_seconds)
        if end_seconds is not None:
            span += f"–{_clock(end_seconds)}"
        parts.append(span)
    if source_kind == "image":
        parts.append(f"image, {_KIND_IN_IMAGE.get(evidence_kind, 'image')}")
    if heading:
        parts.append(f'section "{heading}"')
    return " · ".join(parts)


def _clock(seconds: float) -> str:
    whole = int(seconds)
    return f"{whole // 60}:{whole % 60:02d}"


def neighbours(
    unit: EvidenceUnit, units: dict[str, EvidenceUnit], count: int, skip: Iterable[str] = ()
) -> tuple[list[EvidenceUnit], list[EvidenceUnit]]:
    """Up to `count` units on each side: same source, same known section, same kind, consecutive.
    A unit without a section has no neighbours, and an instruction ends the window. Units in
    `skip` (shown as passages themselves) aren't repeated."""
    if unit.section is None:
        return [], []
    skipped = set(skip)

    def walk(step: int) -> list[EvidenceUnit]:
        found = []
        for k in range(1, count + 1):
            near = units.get(f"{unit.source_id}-{unit.position + step * k}")
            if (
                near is None
                or near.source_id != unit.source_id
                or near.section != unit.section
                or near.kind != unit.kind
                or is_instruction(near.text)
            ):
                break
            if near.id not in skipped:
                found.append(near)
        return found

    return list(reversed(walk(-1))), walk(1)


def attach(
    units: list[EvidenceUnit],
    store: Store,
    budget: int = JUDGE_CONTEXT_CHARS,
    with_neighbours: bool = True,
) -> list[EvidenceUnit]:
    """Copies of the units with their context, as far as the flags and the budget allow. With every
    flag off the units are returned as they are."""
    settings = store.context
    if not settings.active:
        return units
    shown = {u.id for u in units}
    noted: set[tuple[str, int]] = set()
    windows: dict[str, Window] = {}
    for unit in units:
        note = None
        if settings.section_notes and unit.section is not None:
            key = (unit.source_id, unit.section)
            if key not in noted:  # once per section in one question
                noted.add(key)
                note = store.notes.get(key)
        before, after = (
            neighbours(unit, store.units, settings.window_sentences, shown)
            if settings.neighbour_windows and with_neighbours
            else ([], [])
        )
        windows[unit.id] = Window(
            location=unit.header if settings.headers else None,
            note=note,
            before=[(u.id, u.text) for u in before],
            after=[(u.id, u.text) for u in after],
        )
    fit(list(windows.values()), budget)
    return [u.model_copy(update={"window": windows[u.id]}) for u in units]


def size(window: Window) -> int:
    pairs = window.before + window.after
    return (
        len(window.location or "")
        + len(window.note or "")
        + sum(len(i) + len(t) + 8 for i, t in pairs)
    )


def fit(windows: list[Window], budget: int) -> bool:
    """Trim context until it fits: the farthest neighbour of the widest window first, then notes,
    then headers. Marks every window as trimmed if anything was cut."""
    trimmed = False
    while windows and sum(map(size, windows)) > max(budget, 0):
        widest = max(windows, key=lambda w: len(w.before) + len(w.after))
        if widest.before or widest.after:
            if len(widest.before) >= len(widest.after):
                widest.before.pop(0)
            else:
                widest.after.pop()
        elif noted := [w for w in windows if w.note]:
            noted[-1].note = None
        elif located := [w for w in windows if w.location]:
            located[-1].location = None
        else:
            break
        trimmed = True
    if trimmed:
        for w in windows:
            w.trimmed = True
    return trimmed


def as_entry(unit: EvidenceUnit, text: str | None = None) -> dict:
    """A passage for a JSON question: `id` and `text`, then its context, if any. Source text
    given as `text` is shown as it is; the unit's own goes through `for_judge` (D-040)."""
    entry: dict = {"id": unit.id, "text": for_judge(unit.text) if text is None else text}
    window = unit.window
    if window is None:
        return entry
    if window.location:
        entry["location"] = window.location
    if window.note:
        entry["section_note"] = window.note
    if window.before:
        entry["context_before"] = [{"id": i, "text": for_judge(t)} for i, t in window.before]
    if window.after:
        entry["context_after"] = [{"id": i, "text": for_judge(t)} for i, t in window.after]
    return entry


def as_text(unit: EvidenceUnit, text: str | None = None) -> str:
    """A passage for a plain-text question. Without context it is just its text."""
    text = for_judge(unit.text) if text is None else text
    window = unit.window
    if window is None or not (window.location or window.note or window.before or window.after):
        return text
    lines = []
    if window.location:
        lines.append(f"Location: {window.location}")
    if window.note:
        lines.append(f"Section note (context, not evidence): {window.note}")
    lines += [f"[{i}] (context) {for_judge(t)}" for i, t in window.before]
    lines.append(f">>> [{unit.id}] {text} <<<")
    lines += [f"[{i}] (context) {for_judge(t)}" for i, t in window.after]
    return "\n".join(lines)


def has_context(units: Iterable[EvidenceUnit]) -> bool:
    return any(
        u.window and (u.window.location or u.window.note or u.window.before or u.window.after)
        for u in units
    )
