"""Labels that follow mechanically from how a statement was built, or None for the AI panel.

The rules read only construction fields: how the statement was made (Gate B `category`, MVP `kind`
and `change`, remediation `category` and `fine`), its text, its evidence quotes, and the source
packet exactly as the workbooks show it. They never read the stored labels (`expected`,
`ai_label`, `ai_flagged`) or a second review. Every rule also checks the stored source relationship
it depends on; if a check fails, or no rule covers the statement, the panel decides.

C1 Supported. Built as a faithful statement (Gate B `supported`, MVP `supported` or `own`,
   remediation `ordinary` with `fine`). Every evidence quote is in a source of the packet, every
   number in the statement is in the evidence, and a first-person statement has a quote in the
   author's own material.
C2 Contradicted. Built by changing a figure (Gate B `contradictory`, MVP `altered` with change
   `number`, remediation `ordinary` without `fine`). Every evidence quote is in a source, the
   statement has a number the evidence lacks, and the evidence has a number the statement lacks.
C3 Unsupported. Built as an invented fact (Gate B `unsupported`), not first person, and the
   construction records no evidence: no source addresses it.
C4 Needs author confirmation. Built as an invented first-person claim (Gate B
   `author_confirmable` or `first_person_fabrication`, MVP `invented`), first person, and either
   no evidence, or every quote is only in someone else's material. MVP `against my source` items
   go to the panel.
"""

from collections import defaultdict
from pathlib import Path
from typing import NamedTuple

import labelling as lab
from openpyxl import load_workbook

from groundwork.textcheck import is_first_person, normalise, numbers

# The only fields of a mapping row the rules may see.
CONSTRUCTION_FIELDS = ("category", "kind", "change", "fine")
MINE = "The author's own"


class Source(NamedTuple):
    number: str
    mine: bool
    kind: str
    title: str
    parts: list[tuple[str, str]]  # (part name, text)

    @property
    def text(self) -> str:
        return " ".join(text for _, text in self.parts)


class View(NamedTuple):
    """What the rules know about one statement."""

    dataset: str
    construction: dict
    text: str
    evidence: list[str]


class Derived(NamedTuple):
    label: str | None  # None: the panel decides
    rule: str  # C1..C4, or why no rule applied
    detail: str


def read_packets(workbook: Path) -> dict[str, list[Source]]:
    """The source packets exactly as the Sources sheet of a blank workbook shows them."""
    sheet = load_workbook(workbook, read_only=True)[lab.SOURCES]
    found: dict[str, dict[str, Source]] = defaultdict(dict)
    for packet, number, whose, kind, title, part, text, _file in sheet.iter_rows(
        min_row=2, values_only=True
    ):
        sources = found[packet]
        if number not in sources:
            sources[number] = Source(number, whose == MINE, kind, title, [])
        sources[number].parts.append((part, text))
    return {packet: list(sources.values()) for packet, sources in found.items()}


def view(row: dict) -> View:
    """Strip a mapping row down to construction fields. Stored labels can't reach the rules."""
    raw = row["raw_ai"]
    construction = {k: raw[k] for k in CONSTRUCTION_FIELDS if k in raw}
    return View(row["dataset"], construction, row["text"], list(row["evidence"]))


def _where(quote: str, sources: list[Source]) -> list[Source]:
    q = normalise(quote).strip(" .…")
    return [s for s in sources if q and q in normalise(s.text)]


def derive(v: View, sources: list[Source]) -> Derived:
    c = v.construction
    built = c.get("kind") or c.get("category")
    if v.dataset == "mvp_remediation":
        if c.get("category") != "ordinary":
            return Derived(None, "panel", f"remediation {c.get('category')}: judgement needed")
        built = "faithful" if c.get("fine") else "altered_number"
    elif built in ("supported", "own"):
        built = "faithful"
    elif built == "contradictory" or (built == "altered" and c.get("change") == "number"):
        built = "altered_number"
    elif built in ("author_confirmable", "first_person_fabrication", "invented"):
        built = "invented_first_person"
    elif built == "unsupported":
        built = "invented"
    else:
        return Derived(None, "panel", f"built as {built} {c.get('change', '')}".strip())

    located = [_where(q, sources) for q in v.evidence]
    if any(not found for found in located):
        return Derived(None, "panel", "an evidence quote isn't in the sources word for word")
    first = is_first_person(v.text)
    evidence_numbers = numbers(" ".join(v.evidence))

    if built == "faithful":
        if not v.evidence:
            return Derived(None, "panel", "faithful but no evidence recorded")
        if extra := numbers(v.text) - evidence_numbers:
            return Derived(None, "panel", f"numbers not in the evidence: {sorted(extra)}")
        if first and not any(s.mine for found in located for s in found):
            return Derived(None, "panel", "first person without a quote from the author's own")
        return Derived("supported", "C1", "faithful; evidence found; numbers match")
    if built == "altered_number":
        added, dropped = numbers(v.text) - evidence_numbers, evidence_numbers - numbers(v.text)
        if not v.evidence or not added or not dropped:
            return Derived(None, "panel", "altered, but not a mechanically visible figure swap")
        return Derived("contradicted", "C2", f"figure {sorted(dropped)} -> {sorted(added)}")
    if built == "invented":
        if v.evidence or first:
            return Derived(None, "panel", "invented, but evidence recorded or first person")
        return Derived("unsupported", "C3", "invented; no evidence recorded")
    # invented first-person claim
    if not first:
        return Derived(None, "panel", "invented first-person claim not in the first person")
    if c.get("change") == "against my source":
        return Derived(None, "panel", "built against the author's own source")
    if any(s.mine for found in located for s in found):
        return Derived(None, "panel", "evidence in the author's own material")
    return Derived("needs_confirmation", "C4", "first person; no support from the author's own")
