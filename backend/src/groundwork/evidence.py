"""The sources selected for one run. Nothing outside them can be reached through this."""

from collections.abc import Iterable

from groundwork.config import ContextSettings
from groundwork.db import Database
from groundwork.sources import EvidenceUnit, Ownership, Source


class EvidenceStore:
    def __init__(self, db: Database | None = None, source_ids: Iterable[str] = ()) -> None:
        self._db = db or Database()
        wanted = list(source_ids)
        self.sources: dict[str, Source] = {s.id: s for s in self._db.sources(wanted)}
        if missing := set(wanted) - self.sources.keys():
            raise ValueError(f"unknown sources: {', '.join(sorted(missing))}")
        self.units: dict[str, EvidenceUnit] = {u.id: u for u in self._db.evidence(self.sources)}
        # Section notes (D-035): context shown with passages, never evidence.
        self.notes: dict[tuple[str, int], str] = self._db.section_notes(self.sources)
        # The fact graph (D-046): values with their thing and occasion, never evidence alone.
        self.facts = self._db.facts(self.sources)

    @property
    def context(self) -> ContextSettings:
        return self._db.context

    def add_text(self, title: str, text: str, ownership: Ownership) -> Source:
        source = self._db.add_text(title, text, ownership)
        self.sources[source.id] = source
        self.units |= {u.id: u for u in self._db.evidence([source.id])}
        self.notes |= self._db.section_notes([source.id])
        return source

    def list_sources(self) -> list[Source]:
        return list(self.sources.values())

    def source_units(self, source_id: str) -> list[EvidenceUnit]:
        return [u for u in self.units.values() if u.source_id == source_id]

    def picture(self, source_id: str) -> bytes | None:
        """The original image behind a source, if it is one."""
        source = self.sources[source_id]
        return self._db.picture(source) if source.kind == "image" else None

    def search(
        self, query: str, source_id: str | None = None, limit: int = 5
    ) -> list[EvidenceUnit]:
        """Keyword search over these sources, or one of them."""
        wanted = [i for i in self.sources if source_id in (None, i)]
        return [self.units[i] for i in self._db.search(query, wanted, limit)]
