"""Runs the agent on stored sources, then always verifies and stores the result."""

import logging
import queue
import threading
from collections.abc import Callable, Iterable

from groundwork.agent.records import RunRecord, Step
from groundwork.agent.runner import run_agent
from groundwork.brief import Brief
from groundwork.config import Limits, WordLimits
from groundwork.db import Conflict, Database, DraftEdit
from groundwork.evidence import EvidenceStore
from groundwork.ingest import sentences
from groundwork.llm import ChatModel
from groundwork.verify import NOT_CHECKED, Judge, Verifier, verify_run
from groundwork.writer import Writer

log = logging.getLogger(__name__)


def create_run(
    db: Database,
    objective: str,
    source_ids: Iterable[str],
    limits: Limits | None = None,
    word_limits: WordLimits | None = None,
    brief: Brief | None = None,
) -> int:
    """Store a run that hasn't started. Raises ValueError for an unknown source."""
    store = EvidenceStore(db, dict.fromkeys(source_ids))
    record = RunRecord(
        objective=objective,
        source_ids=list(store.sources),
        limits=limits or Limits(),
        word_limits=word_limits or WordLimits(),
        brief=brief or Brief(),
    )
    return db.start_run(record)


def execute_run(
    db: Database,
    run_id: int,
    model: ChatModel,
    judge: Judge,
    cancelled: Callable[[], bool] = lambda: False,
    writer: Writer | None = None,
) -> None:
    """Steps are stored as they happen, so progress can be followed."""
    record = db.run(run_id)
    db.ensure_facts(record.source_ids)  # sources stored before the fact graph (D-046)
    store = EvidenceStore(db, record.source_ids)
    verifier = Verifier(store, judge)

    def save(step: Step) -> None:
        db.add_step(run_id, step)

    try:
        record = run_agent(
            record.objective,
            store,
            model,
            record.limits,
            word_limits=record.word_limits,
            brief=record.brief,
            verifier=verifier,
            writer=writer,
            on_step=save,
            cancelled=cancelled,
        )
        # After a cancellation only checks that already exist are used.
        verify_run(record, verifier, max_seconds=0 if record.stop_reason == "cancelled" else 180)
    except Exception as error:
        # An unexpected fault must not leave a run that looks unfinished or checked.
        failed = record.model_copy(
            update={"stop_reason": "failed", "error": f"{type(error).__name__}: {error}"}
        )
        failed.draft, failed.checks, failed.verification = [], [], "not_run"
        db.finish_run(run_id, failed)
        raise
    db.finish_run(run_id, record)


def run_task(
    db: Database,
    objective: str,
    source_ids: Iterable[str],
    model: ChatModel,
    judge: Judge,
    limits: Limits | None = None,
    word_limits: WordLimits | None = None,
    writer: Writer | None = None,
    brief: Brief | None = None,
) -> int:
    """Create and execute a run in one call."""
    run_id = create_run(db, objective, source_ids, limits, word_limits, brief)
    execute_run(db, run_id, model, judge, writer=writer)
    return run_id


NEIGHBOURS = 3  # sentences after an edited one that are checked again, in their new context


def check_edits(db: Database, run_id: int, judge: Judge, max_seconds: float = 180) -> None:
    """Verify the sentences the author changed, then the next three sentences after each, whose
    context changed with it (Step 16). The agent isn't involved.

    A following sentence keeps its text and its cited evidence and gets a new check of its own,
    which may be worse or better. One with an author decision keeps it and its check. One that
    can't be checked now shows "not checked", never its old result.
    """
    store = EvidenceStore(db, db.run(run_id).source_ids)
    verifier = Verifier(store, judge)
    draft = db.draft(run_id)
    edited = [i for i, s in enumerate(draft) if s.check is None]
    after = {j for i in edited for j in range(i + 1, min(i + 1 + NEIGHBOURS, len(draft)))}
    for index in sorted({*edited, *after}):
        sentence, before = draft[index], [s.text for s in draft[:index]]
        if index in edited:
            # The agent's citations belong to the old text, so none are passed on.
            fresh = sentence.model_copy(update={"evidence_ids": []})
            check = verifier.check(fresh, store.units, max_seconds, before=before)
            db.save_check(sentence.id, sentence.text, check or NOT_CHECKED)
        elif sentence.decision is None:
            check = verifier.check(sentence, store.units, max_seconds, before=before)
            db.save_check(sentence.id, sentence.text, check or NOT_CHECKED, keep_evidence=True)
    db.settle(run_id)


class Worker:
    """One background thread, because the laptop can run one model job at a time."""

    def __init__(self, db: Database, model: ChatModel, judge: Judge, writer: Writer | None = None):
        self._db = db
        self._model = model
        self._judge = judge
        self._writer = writer
        self._jobs: queue.Queue[Callable[[], None] | None] = queue.Queue()
        self._cancelled: dict[int, threading.Event] = {}
        self._thread = threading.Thread(target=self._work, name="groundwork", daemon=True)
        self.running: int | None = None  # the run the agent is working on now

    def start(self) -> None:
        """Clean up after the last shutdown, then accept work."""
        self._db.fail_unfinished_runs()
        for run_id in self._db.pending_runs():
            self._check_later(run_id)
        self._thread.start()

    def stop(self, timeout_s: float = 5) -> None:
        """Ask the current run to stop. If it can't in time, the next start marks it failed."""
        for event in self._cancelled.values():
            event.set()
        self._jobs.put(None)
        self._thread.join(timeout_s)

    def submit_run(
        self,
        objective: str,
        source_ids: Iterable[str],
        word_limits: WordLimits | None = None,
        brief: Brief | None = None,
    ) -> int:
        run_id = create_run(self._db, objective, source_ids, word_limits=word_limits, brief=brief)
        cancelled = self._cancelled[run_id] = threading.Event()

        def job() -> None:
            self.running = run_id
            try:
                execute_run(
                    self._db, run_id, self._model, self._judge, cancelled.is_set, self._writer
                )
            finally:
                self.running = None
                self._cancelled.pop(run_id, None)

        self._jobs.put(job)
        return run_id

    def cancel(self, run_id: int) -> None:
        """Takes effect before the agent's next step."""
        if event := self._cancelled.get(run_id):
            event.set()
        else:
            raise Conflict("The run has already finished.")

    def save_draft(self, run_id: int, edits: list[DraftEdit]) -> None:
        split = [
            DraftEdit(
                id=edit.id if index == 0 else None,
                text=text,
                kind=edit.kind,
                starts_paragraph=edit.starts_paragraph if index == 0 else None,
            )
            for edit in edits
            for index, text in enumerate(sentences(edit.text))
        ]
        if self._db.replace_draft(run_id, split):
            self._check_later(run_id)

    def _check_later(self, run_id: int) -> None:
        self._jobs.put(lambda: check_edits(self._db, run_id, self._judge))

    def _work(self) -> None:
        while (job := self._jobs.get()) is not None:
            try:
                job()
            except Exception:
                log.exception("A background job failed")
