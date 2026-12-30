"""SQLite storage: sources, evidence, runs, steps, drafts and their verification."""

import re
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Annotated, Any, Literal

from pydantic import BaseModel, StringConstraints
from sqlalchemy import (
    DDL,
    JSON,
    CheckConstraint,
    Column,
    ForeignKey,
    Table,
    UniqueConstraint,
    create_engine,
    delete,
    event,
    func,
    select,
    text,
    update,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship
from sqlalchemy.pool import StaticPool

from groundwork.agent.records import (
    AuthorDecision,
    Revision,
    RunRecord,
    Sentence,
    SentenceCheck,
    Step,
    StoredSentence,
    asked_limits,
    check_length,
    outcome,
)
from groundwork.brief import Brief
from groundwork.config import (
    ContextSettings,
    InjectionSettings,
    WordLimits,
    context_settings_from_env,
    injection_settings_from_env,
)
from groundwork.context import location_header
from groundwork.facts import Fact, FactExtractor
from groundwork.ingest import Extracted, IngestError, extract, extract_text, sha256
from groundwork.injection import Batch, InjectionError
from groundwork.media import IMAGE_READING, IMAGES, MediaReader, prepare_image
from groundwork.niche import NicheProfile
from groundwork.notes import PROMPT_VERSION, SectionNotes
from groundwork.sources import EvidenceUnit, Ownership, Source
from groundwork.textcheck import count_words, mark_instructions
from groundwork.voice import Sample, VoiceProfile, check_sample

SCHEMA_VERSION = 2  # 2: word limits and author decisions

_STOPWORDS = frozenset(
    "a an and are as at be been but by did do does for from had has have how i if in into is it "
    "its many much my no not of on or our so than that the their them then there these they this "
    "to was we were what when where which who why will with you your".split()
)


class Base(DeclarativeBase):
    pass


class SourceRow(Base):
    __tablename__ = "source"
    __table_args__ = (
        CheckConstraint("ownership IN ('mine', 'someone_else')"),
        {"sqlite_autoincrement": True},  # an ID is never used again, so evidence IDs stay unique
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    kind: Mapped[str]
    ownership: Mapped[str]
    file_name: Mapped[str | None]
    sha256: Mapped[str] = mapped_column(unique=True)
    text: Mapped[str]
    details: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))


class EvidenceRow(Base):
    __tablename__ = "evidence"
    __table_args__ = (UniqueConstraint("source_id", "position"),)
    id: Mapped[str] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("source.id"))
    position: Mapped[int]
    text: Mapped[str]
    kind: Mapped[str]
    page: Mapped[int | None]
    paragraph: Mapped[int | None]
    char_start: Mapped[int | None]
    char_end: Mapped[int | None]
    start_seconds: Mapped[float | None]
    end_seconds: Mapped[float | None]
    # Contextual chunks (D-035). Empty in rows stored without them, until stored again.
    section: Mapped[int | None]
    heading: Mapped[str | None]
    header: Mapped[str | None]
    # Segments the injection classifier marked as instructions when the row was stored (D-040).
    marked: Mapped[list[str] | None] = mapped_column(JSON)


class ContextNoteRow(Base):
    """A section note (D-035). Never evidence: no evidence ID, not searchable, never cited."""

    __tablename__ = "context_note"
    __table_args__ = (UniqueConstraint("source_id", "section"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("source.id"))
    section: Mapped[int]
    kind: Mapped[str] = mapped_column(default="context_note")
    text: Mapped[str]
    section_sha256: Mapped[str]
    model: Mapped[str]
    prompt_version: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))


class FactRow(Base):
    """A value of a source with its thing and occasion (D-046). Context for checks, not evidence
    of its own: its passage is the evidence."""

    __tablename__ = "fact"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("source.id"))
    evidence_id: Mapped[str]
    value: Mapped[str]
    said: Mapped[str]
    thing: Mapped[str]
    occasion: Mapped[str]


class FactSourceRow(Base):
    """That a source's values were labelled, by which model and prompt, even if none was."""

    __tablename__ = "fact_source"
    source_id: Mapped[int] = mapped_column(ForeignKey("source.id"), primary_key=True)
    key: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))


for _statement in (
    "CREATE VIRTUAL TABLE evidence_fts USING fts5(id UNINDEXED, text, tokenize='porter unicode61')",
    "CREATE TRIGGER evidence_added AFTER INSERT ON evidence BEGIN "
    "INSERT INTO evidence_fts VALUES (new.id, new.text); END",
):
    event.listen(EvidenceRow.__table__, "after_create", DDL(_statement))

run_source = Table(
    "run_source",
    Base.metadata,
    Column("run_id", ForeignKey("run.id"), primary_key=True),
    Column("source_id", ForeignKey("source.id"), primary_key=True),
)

sentence_evidence = Table(
    "sentence_evidence",
    Base.metadata,
    Column("sentence_id", ForeignKey("sentence.id"), primary_key=True),
    Column("evidence_id", ForeignKey("evidence.id"), primary_key=True),
)


class RunRow(Base):
    __tablename__ = "run"
    id: Mapped[int] = mapped_column(primary_key=True)
    objective: Mapped[str]
    limits: Mapped[dict[str, Any]] = mapped_column(JSON)
    word_limits: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    brief: Mapped[dict[str, Any] | None] = mapped_column(JSON)  # empty before D-034
    model: Mapped[dict[str, Any]] = mapped_column(JSON)
    started_at: Mapped[datetime]
    seconds: Mapped[float] = mapped_column(default=0)
    stop_reason: Mapped[str | None]
    limit_hit: Mapped[str | None]
    error: Mapped[str | None]
    summary: Mapped[str] = mapped_column(default="")
    open_issues: Mapped[list[str]] = mapped_column(JSON, default=list)
    verification: Mapped[str] = mapped_column(default="not_run")
    sources: Mapped[list[SourceRow]] = relationship(secondary=run_source, order_by=SourceRow.id)
    steps: Mapped[list["StepRow"]] = relationship(order_by="StepRow.number")
    sentences: Mapped[list["SentenceRow"]] = relationship(order_by="SentenceRow.position")
    revisions: Mapped[list["RevisionRow"]] = relationship(order_by="RevisionRow.id")
    decisions: Mapped[list["DecisionRow"]] = relationship(order_by="DecisionRow.id")


class StepRow(Base):
    __tablename__ = "step"
    run_id: Mapped[int] = mapped_column(ForeignKey("run.id"), primary_key=True)
    number: Mapped[int] = mapped_column(primary_key=True)
    tool: Mapped[str | None]
    arguments: Mapped[Any] = mapped_column(JSON, nullable=True)
    status: Mapped[str]
    result: Mapped[dict[str, Any]] = mapped_column(JSON)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON)
    stated_reason: Mapped[str]
    ignored_calls: Mapped[int]
    prompt_tokens: Mapped[int]
    output_tokens: Mapped[int]
    model_seconds: Mapped[float]
    tool_seconds: Mapped[float]


class SentenceRow(Base):
    __tablename__ = "sentence"
    __table_args__ = (UniqueConstraint("run_id", "position"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("run.id"))
    position: Mapped[int]
    text: Mapped[str]
    kind: Mapped[str]
    starts_paragraph: Mapped[bool | None]
    evidence: Mapped[list[EvidenceRow]] = relationship(
        secondary=sentence_evidence, order_by=[EvidenceRow.source_id, EvidenceRow.position]
    )
    check: Mapped["VerificationRow | None"] = relationship(cascade="all, delete-orphan")
    decision: Mapped["DecisionRow | None"] = relationship(
        primaryjoin="and_(SentenceRow.id == foreign(DecisionRow.sentence_id), "
        "SentenceRow.text == DecisionRow.sentence_text, DecisionRow.applies)",
        viewonly=True,
    )


class VerificationRow(Base):
    """The result for one sentence. `sentence_text` is the exact wording that was checked."""

    __tablename__ = "verification"
    sentence_id: Mapped[int] = mapped_column(ForeignKey("sentence.id"), primary_key=True)
    sentence_text: Mapped[str]
    status: Mapped[str]
    result: Mapped[dict[str, Any]] = mapped_column(JSON)


class RevisionRow(Base):
    """One change to a sentence. `step_number` is empty when the author made it."""

    __tablename__ = "revision"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("run.id"))
    step_number: Mapped[int | None]
    editor: Mapped[str]
    sentence_number: Mapped[int]
    old_text: Mapped[str | None]
    new_text: Mapped[str | None]
    old_status: Mapped[str | None]
    check: Mapped[Any] = mapped_column("result", JSON(none_as_null=True), nullable=True)
    applied: Mapped[bool]


class DecisionRow(Base):
    """One decision by the author. Rows are only added, and outlive the sentence."""

    __tablename__ = "author_decision"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("run.id"))
    sentence_id: Mapped[int]
    sentence_text: Mapped[str]
    decision: Mapped[str]
    status: Mapped[str]
    decided_at: Mapped[datetime]
    applies: Mapped[bool]


class VoiceSampleRow(Base):
    """The author's own writing, to learn their voice from. Never evidence."""

    __tablename__ = "voice_sample"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    text: Mapped[str]
    sha256: Mapped[str] = mapped_column(unique=True)
    added_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC))


class VoiceProfileRow(Base):
    """The one voice profile of this computer's author."""

    __tablename__ = "voice_profile"
    id: Mapped[int] = mapped_column(primary_key=True)
    profile: Mapped[dict[str, Any]] = mapped_column(JSON)


class NicheProfileRow(Base):
    """The one niche profile of this computer's author (D-044). Never evidence."""

    __tablename__ = "niche_profile"
    id: Mapped[int] = mapped_column(primary_key=True)
    profile: Mapped[dict[str, Any]] = mapped_column(JSON)


class Conflict(Exception):
    """The request doesn't fit the current state. The message is written for the author."""


class DraftEdit(BaseModel):
    """One sentence of the author's version. Without an ID it is new."""

    id: int | None = None
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1_000)]
    kind: Literal["fact", "experience", "opinion", "other"] | None = None
    # A new paragraph, or a new post of a thread. Left out, it stays as it was.
    starts_paragraph: bool | None = None


class Database:
    """`folder` holds the database and the original files. None keeps everything in memory.

    `context` holds the contextual-chunk flags (D-035), from the environment if not given;
    `notes` writes section notes, with the configured local model if not given; `injection`
    switches on the injection classifier (D-040), from the environment if not given.
    """

    def __init__(
        self,
        folder: Path | None = None,
        context: ContextSettings | None = None,
        notes: SectionNotes | None = None,
        injection: InjectionSettings | None = None,
        facts: FactExtractor | None = None,
    ):
        self.context = context if context is not None else context_settings_from_env()
        self.fact_extractor = facts  # the fact graph (D-046); without it, sources have no facts
        self.notes = notes
        self.injection = injection if injection is not None else injection_settings_from_env()
        self._batch: Batch | None = None
        self.files = folder / "files" if folder else None
        self._adding = Lock()  # PDFium isn't thread-safe, and the same file may arrive twice
        options: dict[str, Any] = {"connect_args": {"check_same_thread": False}}
        if folder and self.files:
            self.files.mkdir(parents=True, exist_ok=True)
            url = f"sqlite:///{folder / 'groundwork.db'}"
        else:
            url, options["poolclass"] = "sqlite://", StaticPool
        self.engine = create_engine(url, **options)
        event.listen(self.engine, "connect", _configure_connection)
        with self.engine.begin() as connection:
            version = connection.scalar(text("PRAGMA user_version"))
            if version == 1:
                connection.execute(text("ALTER TABLE run ADD COLUMN word_limits JSON"))
            elif version not in (0, SCHEMA_VERSION):
                raise RuntimeError(f"The database has version {version}, not {SCHEMA_VERSION}.")
            Base.metadata.create_all(connection)
            # Optional, and earlier versions of the code ignore them, so they need no new version.
            for table, column, kind in (
                ("sentence", "starts_paragraph", "BOOLEAN"),
                ("run", "brief", "JSON"),
                ("evidence", "section", "INTEGER"),
                ("evidence", "heading", "VARCHAR"),
                ("evidence", "header", "VARCHAR"),
                ("evidence", "marked", "JSON"),
            ):
                columns = connection.execute(text(f"PRAGMA table_info({table})"))
                if column not in {c.name for c in columns}:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {kind}"))
            connection.execute(text(f"PRAGMA user_version = {SCHEMA_VERSION}"))

    def close(self) -> None:
        self.engine.dispose()

    # --- sources

    def add_file(
        self,
        data: bytes,
        file_name: str,
        ownership: Ownership,
        title: str | None = None,
        media: MediaReader | None = None,
        names: Sequence[str] = (),
    ) -> Source:
        """Read a file and store it with its passages. Raises IngestError, storing nothing.

        Images and recordings need `media`, which holds the models that read them. `names`, from
        the sources added with a recording, tell the speech model which names to expect.
        """
        name = re.split(r"[\\/]", file_name)[-1]
        with self._adding:
            digest = sha256(data)
            if media and media.reads(name):
                old = self._existing(digest, ownership)
                if old and (old.kind != "image" or old.details.get("reading") == IMAGE_READING):
                    return self._with_context(old, None)  # reading takes a while
                extracted = media.read(data, name, names) if names else media.read(data, name)
                if old:
                    return self._with_context(self._add_notes(old, extracted), None)
            else:
                extracted = extract(data, name)
            source = self._add(extracted, digest, ownership, title or Path(name).stem, name)
            if path := self.file_path(source):
                path.write_bytes(data)
            source = self._with_context(source, extracted)
        self.ensure_facts([source.id])
        return source

    @contextmanager
    def ingestion(self) -> Iterator[None]:
        """One ingestion batch: sources added inside it share one load of the injection
        classifier (D-040), which is released when the batch ends. Without a batch, each source
        is a batch of its own."""
        if self._batch is not None:
            yield
            return
        self._batch = Batch(self.injection)
        try:
            yield
        finally:
            batch, self._batch = self._batch, None
            batch.close()

    def _marked(self, texts: list[str]) -> list[list[str]]:
        """The segments of each passage that the injection classifier marks (D-040)."""
        if not self.injection.classifier:
            return [[] for _ in texts]
        try:
            if self._batch is not None:
                return self._batch.marked(texts)
            with Batch(self.injection) as batch:
                return batch.marked(texts)
        except InjectionError as error:
            raise IngestError(str(error)) from error

    def add_text(self, title: str, content: str, ownership: Ownership) -> Source:
        digest = sha256(content.encode("utf-8", errors="replace"))
        with self._adding:
            extracted = extract_text(content)
            source = self._with_context(
                self._add(extracted, digest, ownership, title, None), extracted
            )
        self.ensure_facts([source.id])
        return source

    def _with_context(self, source: Source, extracted: Extracted | None) -> Source:
        """Store sections, headings and headers (and section notes) when their flags are on. A
        source stored before gets them here, from a new reading of the same content; only rows
        whose position and text match it change, and IDs and text never do. Recordings and
        images have one section. Nothing is guessed for anything else."""
        if not self.context.active:
            return source
        by_position = {
            position: p for position, p in enumerate(extracted.passages, start=1)
        } if extracted else {}  # fmt: skip
        with Session(self.engine) as session, session.begin():
            row = session.get_one(SourceRow, _number(source.id))
            for unit in session.scalars(select(EvidenceRow).where(EvidenceRow.source_id == row.id)):
                found = by_position.get(unit.position)
                if row.kind in ("audio", "image"):
                    section, heading = 1, None
                elif found is not None and found.text == unit.text:
                    section, heading = found.section or 1, found.heading
                else:
                    section, heading = unit.section, unit.heading
                if section is None:
                    continue
                unit.section, unit.heading = section, heading
                if self.context.headers and (
                    row.kind == "pdf" or not self.context.headers_pdf_only
                ):
                    unit.header = location_header(
                        row.title,
                        row.kind,
                        page=unit.page,
                        paragraph=unit.paragraph,
                        start_seconds=unit.start_seconds,
                        end_seconds=unit.end_seconds,
                        heading=heading,
                        evidence_kind=unit.kind,
                    )
        if self.context.section_notes:
            try:
                return self._write_notes(source)
            except Exception:  # notes never stop a source from being stored
                return self.sources([source.id])[0]
        return source

    def _write_notes(self, source: Source) -> Source:
        """One note per section, kept or reused when the section's text, the model and the prompt
        are the same. AI image descriptions are not part of a section's text."""
        if self.notes is None:
            from groundwork.config import model_settings_from_env
            from groundwork.llm import OllamaModel
            from groundwork.notes import model_id

            model = OllamaModel(model_settings_from_env())
            self.notes = SectionNotes(model, model_id(model))
        sections: dict[int, list[str]] = {}
        for unit in self.evidence([source.id]):
            if unit.section is not None and unit.kind != "ai_description":
                sections.setdefault(unit.section, []).append(unit.text)
        counts = {"sections": len(sections), "notes": 0, "missing": 0}
        for section, texts in sections.items():
            body = " ".join(texts)
            digest = sha256(body.encode("utf-8"))
            same = (
                ContextNoteRow.section_sha256 == digest,
                ContextNoteRow.model == self.notes.model_id,
                ContextNoteRow.prompt_version == PROMPT_VERSION,
            )
            with Session(self.engine) as session:
                own = session.scalar(
                    select(ContextNoteRow).where(
                        ContextNoteRow.source_id == _number(source.id),
                        ContextNoteRow.section == section,
                    )
                )
                key = (digest, self.notes.model_id, PROMPT_VERSION)
                if own is not None and (own.section_sha256, own.model, own.prompt_version) == key:
                    counts["notes"] += 1
                    continue
                cached = session.scalar(select(ContextNoteRow.text).where(*same).limit(1))
            note = cached if cached is not None else self.notes.write(source.title, body)
            with Session(self.engine) as session, session.begin():
                if own is not None:
                    session.delete(session.get_one(ContextNoteRow, own.id))
                    session.flush()
                if note is None:
                    counts["missing"] += 1
                    continue
                session.add(
                    ContextNoteRow(
                        source_id=_number(source.id),
                        section=section,
                        text=note,
                        section_sha256=digest,
                        model=self.notes.model_id,
                        prompt_version=PROMPT_VERSION,
                    )
                )
                counts["notes"] += 1
        with Session(self.engine) as session, session.begin():
            row = session.get_one(SourceRow, _number(source.id))
            row.details = {**row.details, "section_notes": counts}
            return _source(row)

    def section_notes(self, source_ids: Iterable[str]) -> dict[tuple[str, int], str]:
        """(source ID, section) -> note. Context for the model, never evidence."""
        query = select(ContextNoteRow).where(
            ContextNoteRow.source_id.in_([_number(i) for i in source_ids])
        )
        with Session(self.engine) as session:
            return {(f"S{r.source_id}", r.section): r.text for r in session.scalars(query)}

    # --- the fact graph (D-046)

    def ensure_facts(self, source_ids: Iterable[str]) -> None:
        """Label the values of sources not yet labelled with this extractor's model and prompt.
        A failure leaves a source without facts and is tried again on its next use."""
        extractor = self.fact_extractor
        if extractor is None:
            return
        numbers = [_number(i) for i in source_ids]
        with Session(self.engine) as session:
            done = {
                r.source_id
                for r in session.scalars(
                    select(FactSourceRow).where(FactSourceRow.source_id.in_(numbers))
                )
                if r.key == extractor.key
            }
        for source in self.sources([f"S{n}" for n in numbers if n not in done]):
            try:
                found = extractor.extract(source, self.evidence([source.id]))
            except Exception:  # never stops a source or a run
                continue
            with Session(self.engine) as session, session.begin():
                number = _number(source.id)
                session.execute(delete(FactRow).where(FactRow.source_id == number))
                session.merge(FactSourceRow(source_id=number, key=extractor.key))
                session.add_all(
                    FactRow(
                        source_id=number,
                        evidence_id=f.evidence_id,
                        value=f.value,
                        said=f.said,
                        thing=f.thing,
                        occasion=f.occasion,
                    )
                    for f in found
                )

    def facts(self, source_ids: Iterable[str]) -> list[Fact]:
        query = (
            select(FactRow)
            .where(FactRow.source_id.in_([_number(i) for i in source_ids]))
            .order_by(FactRow.id)
        )
        with Session(self.engine) as session:
            return [
                Fact(
                    evidence_id=r.evidence_id,
                    source_id=f"S{r.source_id}",
                    value=r.value,
                    said=r.said,
                    thing=r.thing,
                    occasion=r.occasion,
                )
                for r in session.scalars(query)
            ]

    def file_path(self, source: Source) -> Path | None:
        """Where the original is kept. The name is generated, never taken from the upload."""
        if not self.files or not source.file_name:
            return None
        return self.files / f"{source.sha256}{Path(source.file_name).suffix.lower()}"

    def picture(self, source: Source) -> bytes | None:
        """The original image, in the size and format that the model reads."""
        path = self.file_path(source)
        if not path or path.suffix not in IMAGES or not path.is_file():
            return None
        return prepare_image(path.read_bytes(), IMAGES[path.suffix])[0]

    def _add_notes(self, source: Source, extracted: Extracted) -> Source:
        """Add the notes of a newer reading of an image. Existing passages keep their IDs."""
        known = {u.text for u in self.evidence([source.id])}
        with Session(self.engine) as session, session.begin():
            row = session.get_one(SourceRow, _number(source.id))
            last = session.scalar(
                select(func.max(EvidenceRow.position)).where(EvidenceRow.source_id == row.id)
            )
            notes = [
                p for p in extracted.passages if p.kind == "ai_description" and p.text not in known
            ]
            marked = self._marked([n.text for n in notes])
            mark_instructions(t for found in marked for t in found)
            for position, (note, found) in enumerate(
                zip(notes, marked, strict=True), start=(last or 0) + 1
            ):
                start = len(row.text)
                row.text += note.text + "\n\n"
                session.add(
                    EvidenceRow(
                        id=f"S{row.id}-{position}",
                        source_id=row.id,
                        position=position,
                        text=note.text,
                        kind=note.kind,
                        char_start=start,
                        char_end=start + len(note.text),
                        marked=found or None,
                    )
                )
            row.details = extracted.details
            return _source(row)

    def _existing(self, digest: str, ownership: Ownership) -> Source | None:
        with Session(self.engine) as session:
            old = session.scalar(select(SourceRow).where(SourceRow.sha256 == digest))
            if old and old.ownership != ownership:
                raise IngestError(f"Already added as {old.title!r} with other ownership.")
            return _source(old) if old else None

    def _add(
        self,
        extracted: Extracted,
        digest: str,
        ownership: Ownership,
        title: str,
        file_name: str | None,
    ) -> Source:
        """Adding the same content again returns the source that already exists."""
        if old := self._existing(digest, ownership):
            return old
        marked = self._marked([p.text for p in extracted.passages])
        with Session(self.engine) as session, session.begin():
            row = SourceRow(
                title=title,
                kind=extracted.kind,
                ownership=ownership,
                file_name=file_name,
                sha256=digest,
                text=extracted.text,
                details=extracted.details,
            )
            session.add(row)
            session.flush()
            session.add_all(
                EvidenceRow(
                    id=f"S{row.id}-{position}",
                    source_id=row.id,
                    position=position,
                    text=p.text,
                    kind=p.kind,
                    page=p.page,
                    paragraph=p.paragraph,
                    char_start=p.start,
                    char_end=p.end,
                    start_seconds=p.start_seconds,
                    end_seconds=p.end_seconds,
                    marked=found or None,
                )
                for position, (p, found) in enumerate(
                    zip(extracted.passages, marked, strict=True), start=1
                )
            )
            mark_instructions(t for found in marked for t in found)
            return _source(row)

    def sources(self, ids: Iterable[str] | None = None) -> list[Source]:
        query = select(SourceRow).order_by(SourceRow.id)
        if ids is not None:
            query = query.where(SourceRow.id.in_([_number(i) for i in ids]))
        with Session(self.engine) as session:
            return [_source(row) for row in session.scalars(query)]

    def source_text(self, source_id: str) -> str:
        with Session(self.engine) as session:
            return session.get_one(SourceRow, _number(source_id)).text

    def evidence(self, source_ids: Iterable[str]) -> list[EvidenceUnit]:
        query = (
            select(EvidenceRow)
            .where(EvidenceRow.source_id.in_([_number(i) for i in source_ids]))
            .order_by(EvidenceRow.source_id, EvidenceRow.position)
        )
        with Session(self.engine) as session:
            rows = list(session.scalars(query))
        mark_instructions(t for row in rows for t in row.marked or ())
        return [_unit(row) for row in rows]

    def search(self, query: str, source_ids: Iterable[str], limit: int) -> list[str]:
        """IDs of the passages that best match the words of the query."""
        words = [w for w in re.findall(r"\w+", query.lower()) if w not in _STOPWORDS]
        numbers = [_number(i) for i in source_ids]
        if not words or not numbers:
            return []
        # Quoting each word keeps FTS5 operators in the query from being interpreted.
        match = " OR ".join(f'"{w}"' for w in dict.fromkeys(words))
        statement = text(
            "SELECT evidence.id FROM evidence_fts JOIN evidence ON evidence.id = evidence_fts.id "
            f"WHERE evidence_fts MATCH :match AND source_id IN ({','.join(map(str, numbers))}) "
            "ORDER BY evidence_fts.rank, evidence_fts.rowid LIMIT :limit"
        )
        with self.engine.connect() as connection:
            return list(connection.scalars(statement, {"match": match, "limit": limit}))

    # --- runs

    def start_run(self, record: RunRecord) -> int:
        with Session(self.engine) as session, session.begin():
            row = RunRow(
                objective=record.objective,
                limits=record.limits.model_dump(),
                word_limits=record.word_limits.model_dump(),
                brief=record.brief.model_dump(mode="json"),
                model=record.model,
                started_at=record.started_at,
                sources=[session.get_one(SourceRow, _number(i)) for i in record.source_ids],
            )
            session.add(row)
            session.flush()
            return row.id

    def add_step(self, run_id: int, step: Step) -> None:
        """Store a step, and the revision it made, as soon as it happens."""
        with Session(self.engine) as session, session.begin():
            values = step.model_dump(mode="json", exclude={"revision", "repairs"})
            session.add(StepRow(run_id=run_id, **values))
            for revision in [*filter(None, [step.revision]), *step.repairs]:
                values = revision.model_dump(mode="json")
                session.add(RevisionRow(run_id=run_id, step_number=step.number, **values))

    def finish_run(self, run_id: int, record: RunRecord) -> None:
        """Store the outcome, the draft and its checks together."""
        with Session(self.engine) as session, session.begin():
            row = session.get_one(RunRow, run_id)
            for name in ("model", "started_at", "seconds", "stop_reason", "limit_hit", "error"):
                setattr(row, name, getattr(record, name))
            row.summary, row.open_issues = record.summary, record.open_issues
            row.verification = record.verification
            for index, sentence in enumerate(record.draft):
                cited = dict.fromkeys(sentence.evidence_ids)
                stored = SentenceRow(
                    position=index + 1,
                    text=sentence.text,
                    kind=sentence.kind,
                    starts_paragraph=sentence.starts_paragraph,
                    evidence=[session.get_one(EvidenceRow, i) for i in cited],
                )
                if record.checks:
                    stored.check = _check_row(sentence.text, record.checks[index])
                row.sentences.append(stored)

    # --- the author's voice

    def add_sample(self, title: str, content: str) -> Sample:
        """Raises NotEnough for text that can't show a voice, Conflict for a copy."""
        content = check_sample(content)
        with Session(self.engine) as session, session.begin():
            digest = sha256(content.encode())
            if session.scalar(select(VoiceSampleRow).where(VoiceSampleRow.sha256 == digest)):
                raise Conflict("This sample is already there.")
            row = VoiceSampleRow(title=title, text=content, sha256=digest)
            session.add(row)
            session.flush()
            return _sample(row)

    def samples(self) -> list[Sample]:
        with Session(self.engine) as session:
            rows = session.scalars(select(VoiceSampleRow).order_by(VoiceSampleRow.id))
            return [_sample(r) for r in rows]

    def remove_sample(self, sample_id: int) -> None:
        with Session(self.engine) as session, session.begin():
            session.delete(session.get_one(VoiceSampleRow, sample_id))

    def voice(self) -> VoiceProfile | None:
        with Session(self.engine) as session:
            row = session.get(VoiceProfileRow, 1)
            return VoiceProfile.model_validate(row.profile) if row else None

    def save_voice(self, profile: VoiceProfile) -> None:
        with Session(self.engine) as session, session.begin():
            session.merge(VoiceProfileRow(id=1, profile=profile.model_dump(mode="json")))

    def niche(self) -> NicheProfile | None:
        with Session(self.engine) as session:
            row = session.get(NicheProfileRow, 1)
            return NicheProfile.model_validate(row.profile) if row else None

    def save_niche(self, profile: NicheProfile) -> None:
        with Session(self.engine) as session, session.begin():
            session.merge(NicheProfileRow(id=1, profile=profile.model_dump(mode="json")))

    # --- drafts

    def draft(self, run_id: int) -> list[StoredSentence]:
        with Session(self.engine) as session:
            return [_sentence(s) for s in session.get_one(RunRow, run_id).sentences]

    def sentence(self, sentence_id: int) -> tuple[int, StoredSentence]:
        """The sentence, and the run it belongs to."""
        with Session(self.engine) as session:
            row = session.get_one(SentenceRow, sentence_id)
            return row.run_id, _sentence(row)

    def revisions(self, run_id: int) -> list[Revision]:
        """Every change by the agent and the author, oldest first."""
        with Session(self.engine) as session:
            rows = session.get_one(RunRow, run_id).revisions
            return [Revision(**{f: getattr(r, f) for f in Revision.model_fields}) for r in rows]

    def replace_draft(self, run_id: int, edits: list[DraftEdit]) -> bool:
        """Save the author's version. Return True if any sentence now needs a check.

        Unchanged sentences keep their checks and the author's decision, unless the check itself
        had failed. Sentences left out are removed.
        """
        with Session(self.engine) as session, session.begin():
            row = session.get_one(RunRow, run_id)
            if row.stop_reason is None:
                raise Conflict("The run hasn't finished.")
            old = {s.id: s for s in row.sentences}
            wanted = [e.id for e in edits if e.id is not None]
            if len(wanted) != len(set(wanted)) or not set(wanted) <= old.keys():
                raise Conflict("The draft has changed. Load it again before saving.")
            changes = []
            undecided = []  # decisions about these sentences no longer apply
            starts = False  # the sentence after a removed one starts its paragraph
            for s in old.values():
                s.position = -s.position  # frees the positions, which must stay unique
                starts = starts or bool(s.starts_paragraph)
                if s.id in wanted:
                    s.starts_paragraph, starts = starts, False
                else:
                    changes.append((s.position, s.text, None, s.check))
                    undecided.append(s.id)
                    session.delete(s)
            session.flush()
            for position, edit in enumerate(edits, start=1):
                s = old.get(edit.id) if edit.id is not None else None
                if s is None:
                    s = SentenceRow(run_id=run_id, text=edit.text, kind="fact", position=position)
                    session.add(s)
                    changes.append((position, None, edit.text, None))
                elif s.text != edit.text:
                    changes.append((position, s.text, edit.text, s.check))
                    s.text, s.check = edit.text, None
                    undecided.append(s.id)
                elif s.check and not s.check.result["checked"]:
                    s.check = None
                    undecided.append(s.id)
                s.kind = edit.kind or s.kind
                if edit.starts_paragraph is not None:
                    s.starts_paragraph = edit.starts_paragraph
                s.position = position
            _withdraw(session, undecided)
            for number, before, after, check in changes:
                row.revisions.append(
                    RevisionRow(
                        editor="author",
                        sentence_number=abs(number),
                        old_text=before,
                        new_text=after,
                        old_status=check and check.status,
                        applied=True,
                    )
                )
            session.flush()
            session.expire(row, ["sentences"])
            pending = any(s.check is None for s in row.sentences)
            if pending:
                row.verification = "pending"
            else:
                _settle(row)
            return pending

    def decide(
        self, sentence_id: int, decision: Literal["confirmed", "rejected"], text: str
    ) -> StoredSentence:
        """Record what the author says about a flagged sentence. The check itself never changes.

        `text` is the wording the author saw. Raises Conflict if it has changed since.
        """
        with Session(self.engine) as session, session.begin():
            row = session.get_one(SentenceRow, sentence_id)
            current = _sentence(row)
            if row.text != text:
                raise Conflict("The sentence has changed. Load the draft again.")
            if not current.check:
                raise Conflict("The sentence is still waiting for its check.")
            if not current.check.flagged:
                raise Conflict("The sentence isn't flagged, so there is nothing to decide.")
            if decision == "confirmed" and not current.check.checked:
                raise Conflict("The sentence couldn't be checked. Save the draft to try again.")
            if decision == "confirmed" and not current.confirmable:
                raise Conflict(
                    "Only a personal claim can be confirmed. Edit or delete this sentence, or "
                    "add a source that supports it."
                )
            if current.decision and current.decision.decision == decision:
                return current
            _withdraw(session, [sentence_id])
            session.add(
                DecisionRow(
                    run_id=row.run_id,
                    sentence_id=sentence_id,
                    sentence_text=text,
                    decision=decision,
                    status=current.check.status,
                    decided_at=datetime.now(UTC),
                    applies=True,
                )
            )
            session.flush()
            session.expire_all()
            run = session.get_one(RunRow, row.run_id)
            if all(s.check for s in run.sentences):
                _settle(run)
            return _sentence(row)

    def decisions(self, run_id: int) -> list[AuthorDecision]:
        """Every decision by the author, oldest first, including those that no longer apply."""
        with Session(self.engine) as session:
            return [_decision(r) for r in session.get_one(RunRow, run_id).decisions]

    def save_check(
        self, sentence_id: int, text: str, check: SentenceCheck, keep_evidence: bool = False
    ) -> None:
        """Store a check of an edited sentence, unless it was edited again in the meantime.

        `keep_evidence`: a sentence checked again only because the one before it changed keeps
        its cited evidence and has no revision of its own (Step 16)."""
        with Session(self.engine) as session, session.begin():
            row = session.get(SentenceRow, sentence_id)
            if row is None or row.text != text:
                return
            row.check = _check_row(text, check)
            if keep_evidence:
                return
            # After an edit, the evidence is what verification found, not what the agent cited.
            ids = [q.evidence_id for q in check.supporting]
            row.evidence = [session.get_one(EvidenceRow, i) for i in ids]
            revision = session.scalar(
                select(RevisionRow)
                .where(RevisionRow.run_id == row.run_id, RevisionRow.new_text == text)
                .where(RevisionRow.editor == "author")
                .order_by(RevisionRow.id.desc())
                .limit(1)
            )
            if revision:
                revision.check = check.model_dump(mode="json")

    def settle(self, run_id: int) -> None:
        """Update the run's outcome once no sentence is waiting for a check."""
        with Session(self.engine) as session, session.begin():
            row = session.get_one(RunRow, run_id)
            if all(s.check for s in row.sentences):
                _settle(row)

    def recent_runs(self, limit: int) -> list[tuple[int, datetime]]:
        """The newest runs first: id and start time."""
        with Session(self.engine) as session:
            statement = select(RunRow.id, RunRow.started_at).order_by(RunRow.id.desc()).limit(limit)
            return [(i, at.replace(tzinfo=UTC)) for i, at in session.execute(statement)]

    def pending_runs(self) -> list[int]:
        with Session(self.engine) as session:
            return list(session.scalars(select(RunRow.id).where(RunRow.verification == "pending")))

    def fail_unfinished_runs(self) -> int:
        """Call at start-up: a run without a stop reason was cut off by a crash or restart."""
        with Session(self.engine) as session, session.begin():
            rows = list(session.scalars(select(RunRow).where(RunRow.stop_reason.is_(None))))
            for row in rows:
                row.stop_reason, row.error = "failed", "The application stopped during the run."
            return len(rows)

    def run(self, run_id: int) -> RunRecord:
        with Session(self.engine) as session:
            row = session.get_one(RunRow, run_id)
            same = ("objective", "limits", "model", "seconds", "stop_reason", "limit_hit")
            same += ("error", "summary", "open_issues", "verification")
            return RunRecord(
                **{name: getattr(row, name) for name in same},
                word_limits=row.word_limits or {},
                brief=Brief.model_validate(row.brief or {}),
                started_at=row.started_at.replace(tzinfo=UTC),
                source_ids=[f"S{s.id}" for s in row.sources],
                steps=_steps(row),
                draft=[
                    Sentence(**_sentence(s).model_dump(include=set(Sentence.model_fields)))
                    for s in row.sentences
                ],
                checks=[SentenceCheck(**s.check.result) for s in row.sentences if s.check],
            )


def _configure_connection(connection: Any, _: Any) -> None:
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")  # the interface reads while a run writes


def _number(source_id: str) -> int:
    if not re.fullmatch(r"S[1-9]\d{0,17}", source_id):
        raise ValueError(f"not a source ID: {source_id!r}")
    return int(source_id[1:])


def _source(row: SourceRow) -> Source:
    fields = ("title", "kind", "ownership", "file_name", "sha256", "details")
    return Source(id=f"S{row.id}", **{f: getattr(row, f) for f in fields})


def _check_row(text: str, check: SentenceCheck) -> VerificationRow:
    result = check.model_dump(mode="json")
    if check._answers:  # read back as a SentenceCheck, the extra key is ignored (D-043)
        result["judge_answers"] = list(check._answers)
    return VerificationRow(sentence_text=text, status=check.status, result=result)


def _settle(row: RunRow) -> None:
    checks = [SentenceCheck(**s.check.result) for s in row.sentences if s.check]
    flagged = any(_sentence(s).unresolved for s in row.sentences)
    brief = Brief.model_validate(row.brief or {})
    limits, most = asked_limits(row.objective, WordLimits(**row.word_limits or {}))
    length = check_length(
        (s.text for s in row.sentences),
        limits,
        brief.shape,
        (bool(s.starts_paragraph) for s in row.sentences),
        most,
    )
    row.verification, row.stop_reason = outcome(checks, flagged, row.stop_reason, length)


def _withdraw(session: Session, sentence_ids: list[int]) -> None:
    applied = DecisionRow.sentence_id.in_(sentence_ids) & DecisionRow.applies
    session.execute(update(DecisionRow).where(applied).values(applies=False))


def _decision(row: DecisionRow) -> AuthorDecision:
    values = {f: getattr(row, f) for f in AuthorDecision.model_fields}
    return AuthorDecision(**values | {"decided_at": row.decided_at.replace(tzinfo=UTC)})


def _sentence(row: SentenceRow) -> StoredSentence:
    return StoredSentence(
        id=row.id,
        text=row.text,
        kind=row.kind,
        evidence_ids=[e.id for e in row.evidence],
        starts_paragraph=bool(row.starts_paragraph),
        check=SentenceCheck(**row.check.result) if row.check else None,
        decision=_decision(row.decision) if row.decision else None,
    )


def _steps(row: RunRow) -> list[Step]:
    fields = Step.model_fields.keys() - {"revision", "repairs"}
    steps = []
    for s in row.steps:
        step = Step(**{f: getattr(s, f) for f in fields})
        made = [
            Revision(**{f: getattr(r, f) for f in Revision.model_fields})
            for r in row.revisions
            if r.step_number == s.number
        ]
        if s.tool in ("write_draft", "repair_draft"):
            step.repairs = made
        elif made:
            step.revision = made[0]
        steps.append(step)
    return steps


def _sample(row: VoiceSampleRow) -> Sample:
    return Sample(
        id=row.id,
        title=row.title,
        text=row.text,
        words=count_words(row.text),
        added_at=row.added_at.replace(tzinfo=UTC),
    )


def _unit(row: EvidenceRow) -> EvidenceUnit:
    fields = [f for f in EvidenceUnit.model_fields if f not in ("source_id", "window")]
    return EvidenceUnit(source_id=f"S{row.source_id}", **{f: getattr(row, f) for f in fields})
