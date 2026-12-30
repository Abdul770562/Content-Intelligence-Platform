"""The tool allowlist. Arguments are validated, and results contain only this run's sources."""

import itertools
import json
import re
from collections.abc import Callable, Collection, Sequence
from contextlib import suppress
from itertools import combinations
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from groundwork import emoji
from groundwork.agent.records import (
    LengthCheck,
    Revision,
    Sentence,
    SentenceCheck,
    asked_limits,
    check_length,
)
from groundwork.brief import Brief
from groundwork.config import Limits, WordLimits
from groundwork.context import attach
from groundwork.evidence import EvidenceStore
from groundwork.ingest import sentences
from groundwork.llm import ModelError, inline_refs
from groundwork.sources import EvidenceUnit
from groundwork.spotlight import mark
from groundwork.textcheck import (
    adds_little,
    adds_nothing,
    asks_readers,
    claims_a_feeling,
    copies,
    count_words,
    is_first_person,
    is_hashtag_line,
    is_instruction,
    mentions_picture,
    named_things,
    normalise,
    numbers,
    qualifiers,
    quotations,
    repeats,
    requested_length,
    same_point,
    same_time,
    says_again,
    shared_words,
    stock_phrase,
    tells_the_story,
    times_of_day,
    to_readers,
    without_instructions,
    without_times,
)
from groundwork.topics import repeats_meaning
from groundwork.verify import Verifier
from groundwork.writer import Writer, describe_length, gather

WRITER_SECONDS = 120
WORDS_PER_SENTENCE = 25  # the most words planned per sentence the author asked for (Step 15b)
_KEEP = ("supported", "conflicting")  # what a shortened draft must not lose
# After this many automatic repairs that left a sentence flagged, it is the author's (D-041).
MAX_FAILED_REPAIRS = 2
SHORT = 80  # words. Below this, the author asked for a sentence or two
_DESCRIBES = (
    "It describes a photo, which readers can see for themselves. Say instead, without mentioning "
    "any photo, something from the author's own passages that the post doesn't say yet, or leave "
    "the text empty."
)
_STOCK = (
    'It uses the stock phrase "{}", which says nothing. Say the same plainly, in the author\'s '
    "voice. Add nothing."
)
_COPIED = (
    "It is copied from a passage. Say the same in fresh words that lead on from the sentence "
    "before it. Add nothing."
)

# Added to passages that a model read from an image or a recording.
_NOTES = {
    "visible_text": "Written in an image.",
    "speech": "Spoken in a recording.",
    "ai_description": "A note on what can be seen in the image. The checker compares your sentence "
    "with the image itself. Write what it shows, with the main subjects first. Never add who "
    "people are, their jobs, relationships, feelings or past.",
}


class Refused(Exception):
    """A well-formed call that breaks a rule. The message is shown to the model."""


class LimitUsedUp(Exception):
    """A per-tool limit is used up. The message is shown to the model."""


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @model_validator(mode="before")
    @classmethod
    def _decode_lists(cls, data: Any) -> Any:
        """The model sometimes sends a list as JSON text, with stray brackets after it."""
        if not isinstance(data, dict):
            return data
        decoded = dict(data)
        for name in ("sentences", "evidence_ids", "open_issues"):
            value = decoded.get(name)
            if isinstance(value, str) and value.strip().startswith("["):
                try:
                    items, end = json.JSONDecoder().raw_decode(value.strip())
                except ValueError:
                    continue
                if not value.strip()[end:].strip("]} \n"):
                    decoded[name] = items
        return decoded


class ListSources(_Args):
    """List the available sources with their titles, ownership and number of passages."""


class SearchEvidence(_Args):
    """Find passages that contain the given keywords. It matches words, not meaning, so try
    synonyms or read the source when a search finds nothing useful."""

    query: str = Field(min_length=1, max_length=200, description="Keywords to look for")
    source_id: str | None = Field(default=None, description="Search only this source, e.g. S1")


class ReadSource(_Args):
    """Read a source's passages in order, starting at a position."""

    source_id: str = Field(description="For example S1")
    start: int = Field(default=1, ge=1, description="Position of the first passage to read")


# The model sometimes escapes quotation marks twice.
SentenceText = Annotated[str, AfterValidator(lambda text: text.replace('\\"', '"'))]


class DraftSentence(_Args):
    text: SentenceText = Field(min_length=1, max_length=400)
    kind: Literal["fact", "experience", "opinion", "other"] = Field(
        description="fact: states something checkable. experience: what I or we did or felt. "
        "opinion: a view. other: a question or call to action"
    )
    evidence_ids: list[str] = Field(
        max_length=10,
        description="Passages that support it, e.g. S1-3. Empty only for opinion or other",
    )


class SaveDraft(_Args):
    """Save the whole draft, replacing any earlier one. Keep to one fact per sentence. Every
    sentence is checked, and the result says which ones are flagged and why."""

    sentences: list[DraftSentence] = Field(min_length=1, max_length=25)


class WriteDraft(_Args):
    """Have the post written from the passages you choose, replacing any earlier draft. You decide
    what it is about and what it rests on; a writer composes the text, and every sentence is
    checked. Read all sources that belong to the objective first."""

    idea: str = Field(
        min_length=1,
        max_length=2_000,
        description="The one point of the post, and how the facts from the different sources "
        "belong together to make it",
    )
    evidence_ids: list[str] = Field(
        min_length=1,
        max_length=40,
        description="Every passage that the post needs, e.g. S1-3: what it was, where and with "
        "what it was done, what happened, what it taught. Of an image only what matters here",
    )
    words: int = Field(
        ge=20,
        le=1_000,
        description="Length that the material deserves, inside the author's limits. A post that "
        "tells a story and reflects on it has usually 120 to 250 words",
    )
    notes: str = Field(
        default="",
        max_length=2_000,
        description="What else the writer must know: wishes of the author, what sources disagree "
        "about, what to do differently than in the last draft",
    )


class RepairDraft(_Args):
    """Have all flagged sentences of the draft rewritten at once, using what the checker said. If
    the draft is shorter than the author asked for, sentences are added too."""

    notes: str = Field(default="", max_length=2_000, description="Anything the writer must know")


class ReviseSentence(_Args):
    """Replace or remove one sentence of the saved draft. The new text is checked again."""

    number: int = Field(ge=1, description="The sentence's number in the draft")
    action: Literal["replace", "remove"]
    text: SentenceText | None = Field(
        default=None, max_length=1_200, description="The complete new sentence"
    )
    kind: Literal["fact", "experience", "opinion", "other"] | None = None
    evidence_ids: list[str] | None = Field(
        default=None,
        max_length=10,
        description="Every passage that supports the new text. Leave out to keep the current ones",
    )


class Finish(_Args):
    """End the run."""

    outcome: Literal["completed", "insufficient_evidence"] = Field(
        description="completed: the saved draft meets the objective. insufficient_evidence: the "
        "sources don't support what was asked"
    )
    summary: str = Field(min_length=1, max_length=1_000, description="What was done")
    open_issues: list[str] = Field(
        max_length=10,
        description="Information that is missing, and disagreements between sources. Empty if none",
    )


RESTYLE_SECONDS = 120  # the one rewrite in the author's voice, within the run's time


def same_form(old: str, new: str) -> bool:
    """True if a rewording keeps what code can compare (D-047): one sentence, the same figures
    and quotations, the same person, a question only where there was one, and a length within
    half to one and a half times the old one."""
    words = count_words(old)
    return (
        len(sentences(new)) == 1
        and numbers(new) == numbers(old)
        and quotations(new) == quotations(old)
        and is_first_person(new) == is_first_person(old)
        and new.rstrip().endswith("?") == old.rstrip().endswith("?")
        and 0.5 * words <= count_words(new) <= 1.5 * words + 2
        and not is_hashtag_line(new)
    )


class Toolbox:
    """Runs tools for one agent run and holds the state they change."""

    def __init__(
        self,
        store: EvidenceStore,
        limits: Limits,
        verifier: Verifier | None = None,
        time_left: Callable[[], float] = lambda: 90,
        word_limits: WordLimits | None = None,
        writer: Writer | None = None,
        objective: str = "",
        brief: Brief | None = None,
    ):
        self._store = store
        self._brief = brief or Brief()
        self._writer = writer
        self._objective = objective
        # The objective's own length (Step 15b, Step 16): "one or two sentences" is at most 2.
        asked = requested_length(objective)
        self._word_limits, self._max_sentences = asked_limits(objective, word_limits)
        self._chosen: list[str] = []  # the passages that the agent picked for the draft
        self._limits = limits
        self.retrieved: dict[str, EvidenceUnit] = {}
        self._verifier = verifier
        self._time_left = time_left
        # Word limits from the objective tighten the run's own; if they disagree, the run's win.
        low, high = self._word_limits.min_words, self._word_limits.max_words
        self._wanted = asked._replace(min_words=low, max_words=high)
        self._sentences: dict[int, Sentence] = {}  # numbers stay the same when one is removed
        self._checks: dict[int, SentenceCheck | None] = {}
        self._emojis_removed: list[str] = []  # by code since the last step (D-044)
        self._attempts: dict[int, int] = {}
        # Failed automatic repairs (D-041), by sentence object, so that the count follows a
        # sentence when a repair numbers the draft again. Only this run's drafts are in it.
        self._failed: dict[int, tuple[Sentence, int]] = {}
        self._claims: set[str] = set()
        # New text -> passages that contradicted the old one, which must be compared with it too.
        self._disputed: dict[str, list[str]] = {}
        self.revision: Revision | None = None  # what the last call changed
        self.repaired: list[Revision] = []  # the same, if it changed several sentences
        self._unshortened: set[tuple[str, ...]] = set()  # drafts that shortening had to keep
        self._warned = False
        self._lengthened = False  # one whole-draft lengthening per draft (D-043)
        self.finished: Finish | None = None
        self.searches = 0
        self.draft_saves = 0
        self.revisions = 0
        self.repairs = 0
        self._tools: dict[str, tuple[type[_Args], Callable[[Any], dict[str, Any]]]] = {
            "list_sources": (ListSources, self._list_sources),
            "search_evidence": (SearchEvidence, self._search_evidence),
            "read_source": (ReadSource, self._read_source),
            # Without a writer, the agent writes the sentences itself.
            **(
                {
                    "write_draft": (WriteDraft, self._write_draft),
                    "repair_draft": (RepairDraft, self._repair_draft),
                }
                if writer
                else {"save_draft": (SaveDraft, self._save_draft)}
            ),
            "revise_sentence": (ReviseSentence, self._revise_and_lengthen),
            "finish": (Finish, self._finish),
        }

    @property
    def draft(self) -> list[Sentence]:
        return list(self._sentences.values())

    @property
    def names(self) -> list[str]:
        return list(self._tools)

    def definitions(self) -> list[dict[str, Any]]:
        """The tools that can do something now. One that is used up only invites a loop."""
        limits, draft = self._limits, self._sentences
        usable = {
            "search_evidence": self.searches < limits.max_searches,
            "save_draft": self.draft_saves < limits.max_draft_saves,
            "write_draft": self.draft_saves < limits.max_draft_saves and self.retrieved,
            "repair_draft": self._can_repair() and (self._repairable() or self._missing_words()),
            # Removing stays possible for a flagged sentence after its replacements are used up.
            "revise_sentence": draft
            and self.revisions < limits.max_revisions
            and bool(self._replaceable() or self._flagged()),
        }
        found = []
        for name, (args, _) in self._tools.items():
            if not usable.get(name, True):
                continue
            description = " ".join((args.__doc__ or "").split())
            parameters = inline_refs(args.model_json_schema())
            if name == "revise_sentence" and not self._replaceable():
                # Every sentence used up its replacements (D-043): offer only what still works.
                description = (
                    "Remove one flagged sentence of the saved draft. No sentence can be replaced "
                    "any more; the others go to the author as they are."
                )
                parameters["properties"]["action"] = {"type": "string", "enum": ["remove"]}
            function = {"name": name, "description": description, "parameters": parameters}
            found.append({"type": "function", "function": function})
        return found

    def _replaceable(self) -> list[int]:
        """Sentences that a replacement could still change: under the per-sentence cap and, if
        flagged, not yet left to the author after MAX_FAILED_REPAIRS failed repairs."""
        cap = self._limits.max_revisions_per_sentence
        return [
            n
            for n in self._sentences
            if self._attempts.get(n, 0) < cap
            and not (self._is_flagged(n) and self._failures(n) >= MAX_FAILED_REPAIRS)
        ]

    def _can_repair(self) -> bool:
        return bool(self._writer and self._sentences and self.repairs < self._limits.max_repairs)

    def _flagged(self) -> list[int]:
        return [n for n, check in self._checks.items() if check and check.flagged]

    def _failures(self, number: int) -> int:
        """How many automatic repairs left this sentence flagged."""
        sentence = self._sentences[number]
        found = self._failed.get(id(sentence))
        return found[1] if found and found[0] is sentence else 0

    def _count_repair(self, sentences: list[Sentence], before: int, flagged: bool) -> None:
        """After an automatic repair: one more failure if it is still flagged, else none."""
        for s in sentences:
            if flagged:
                self._failed[id(s)] = (s, before + 1)
            else:
                self._failed.pop(id(s), None)

    def _capped(self) -> list[int]:
        """Flagged sentences that failed MAX_FAILED_REPAIRS automatic repairs: the author's."""
        return [n for n in self._flagged() if self._failures(n) >= MAX_FAILED_REPAIRS]

    def _repairable(self) -> list[int]:
        capped = self._capped()
        return [n for n in self._flagged() if n not in capped]

    def _require_repairable(self, number: int) -> None:
        if self._is_flagged(number) and self._failures(number) >= MAX_FAILED_REPAIRS:
            raise LimitUsedUp(
                f"Sentence {number} failed {MAX_FAILED_REPAIRS} repairs and stays flagged for "
                "the author. Leave it, remove it if the post is as good without it, or work on "
                "another sentence."
            )

    def _missing_words(self) -> int:
        length = check_length((s.text for s in self._sentences.values()), self._word_limits)
        return (length.min_words or 0) - length.words if length.status == "too_short" else 0

    def parse(self, name: str, arguments: Any) -> _Args:
        """Raises KeyError for an unknown tool and ValidationError for bad arguments."""
        return self._tools[name][0].model_validate(arguments)

    def run(self, name: str, args: _Args) -> dict[str, Any]:
        self.revision, self.repaired = None, []
        result = self._tools[name][1](args)
        self._enforce_emojis()
        if self._emojis_removed:
            result = {**result, "emojis_removed": self._emojis_removed}
            self._emojis_removed = []
        return result

    def _enforce_emojis(self) -> None:
        """No emojis while the agent works (D-044): code places them after it has finished, so
        the agent never learns the author's preference. Checks stay valid; they never see them."""
        numbers = list(self._sentences)
        removed = emoji.enforce(
            [self._sentences[n] for n in numbers],
            [self._checks.get(n) for n in numbers],
            lambda _: "",
            "none",
            self._brief.format_spec.emoji_limits,
            in_parts=False,
        )
        self._emojis_removed += [
            f"{numbers[i]}: {e} (emojis are placed by code after the draft is finished)"
            for i, e, _ in removed
        ]

    def _list_sources(self, _: ListSources) -> dict[str, Any]:
        return {
            "sources": [
                {
                    **s.model_dump(include={"id", "title", "kind", "ownership"}),
                    "passages": len(self._store.source_units(s.id)),
                }
                for s in self._store.list_sources()
            ]
        }

    def _search_evidence(self, args: SearchEvidence) -> dict[str, Any]:
        if self.searches >= self._limits.max_searches:
            raise LimitUsedUp("No searches left. Read a source, save a draft or finish.")
        if args.source_id:
            self._require_source(args.source_id)
        units = self._store.search(args.query, args.source_id)
        self.searches += 1
        if not units:
            return {"passages": [], "note": "No passage contains these words."}
        shown, _ = self._show(units)
        return {"passages": shown}

    def _read_source(self, args: ReadSource) -> dict[str, Any]:
        self._require_source(args.source_id)
        units = self._store.source_units(args.source_id)
        if args.start > len(units):
            raise Refused(f"{args.source_id} has only {len(units)} passages.")
        shown, count = self._show(units[args.start - 1 :][:20])
        following = args.start + count
        result: dict[str, Any] = {"passages": shown}
        if following <= len(units):
            result["note"] = f"{len(units) - following + 1} more passages, from start={following}."
        return result

    def _save_draft(self, args: SaveDraft) -> dict[str, Any]:
        if self.draft_saves >= self._limits.max_draft_saves:
            raise LimitUsedUp("No draft saves left. Revise a sentence or finish.")
        new = [
            Sentence(text=text, kind=s.kind, evidence_ids=s.evidence_ids)
            for s in args.sentences
            for text in sentences(s.text)
        ]
        for s in new:
            # Calling a claim an opinion the second time is not a way around its check.
            if normalise(s.text) in self._claims:
                s.kind = "fact"
            self._require_valid(s)
        self.draft_saves += 1
        self._sentences = dict(enumerate(new, start=1))
        self._checks = {}
        self._check_all()
        self._attempts, self._failed = {}, {}
        self._lengthened = False
        return self._draft_result()

    def _write_draft(self, args: WriteDraft) -> dict[str, Any]:
        if self.draft_saves >= self._limits.max_draft_saves:
            raise LimitUsedUp("No more drafts can be written. Repair, revise or finish.")
        if unknown := sorted(set(args.evidence_ids) - self.retrieved.keys()):
            raise Refused(f"Not retrieved in this run: {', '.join(unknown)}. Read them first.")
        words = args.words
        if low := self._word_limits.min_words:
            words = max(words, round(low * 1.1))
        if high := self._word_limits.max_words:
            words = min(words, round(high * 0.9))
        shape = self._brief.shape
        if shape.max_chars:  # about seven characters a word
            words = min(words, shape.max_chars // 7)
        if shape.max_parts:
            per_part = shape.part_max_words or (shape.part_max_chars or 280) // 7
            words = min(words, shape.max_parts * per_part)
        if self._max_sentences:
            words = min(words, self._max_sentences * WORDS_PER_SENTENCE)
        # With longer posts the writer stays under what it is told, but it is never told more
        # than the author's maximum (Step 16).
        told = words if words < SHORT else round(words * 1.15)
        if high:
            told = min(told, high)
        written = self._writer.write(
            self._objective,
            args.idea,
            args.notes,
            told,
            gather(self._store, self.retrieved.values(), args.evidence_ids),
            min(self._time_left(), WRITER_SECONDS),
            self._brief,
            self._wanted,
        )
        if not written:
            raise Refused("The writer gave no text. Choose other passages or another idea.")
        self.draft_saves += 1
        self._chosen = args.evidence_ids
        self._failed = {}  # a new draft
        self._lengthened = False
        self._replace_all([[s] for s in written])
        self._polish()
        # Even so, a draft often has half of the length that the agent planned.
        have = check_length((s.text for s in self._sentences.values()), WordLimits()).words
        if words >= SHORT and have < 0.8 * words and not self._max_sentences:
            with suppress(ModelError):  # the draft is usable as it is
                self._extend(words - have)
        return self._draft_result(self._shorten())

    def _over_limit(self, draft: Collection[Sentence]) -> bool:
        text = [s.text for s in draft if not is_hashtag_line(s.text)]
        most = self._word_limits.max_words
        return bool(self._max_sentences and len(text) > self._max_sentences) or bool(
            most and sum(map(count_words, text)) > most
        )

    def _shorten(self) -> str:
        """Once per written draft: if it is longer than the author asked, the whole draft is
        written again within the limits, in one call (Step 15b). Every new sentence is checked.

        The shorter draft is taken only if it keeps the figures and the words that limit a claim
        from every supported or conflicting sentence, still shows a disagreement, and adds no
        flagged claim that the old draft didn't have. Otherwise the old draft stays, flags and
        all, for the agent and the author to decide.
        """
        if not self._verifier or not self._over_limit(self._sentences.values()):
            return ""
        old, checks, revisions = dict(self._sentences), dict(self._checks), len(self.repaired)
        try:
            new = self._writer.shorten(
                self._objective,
                old,
                self._wanted,
                gather(self._store, self.retrieved.values(), self._chosen, looks=False),
                min(self._time_left(), WRITER_SECONDS),
                self._brief,
            )
        except ModelError:
            new = []
        for s in new:
            # Calling a claim an opinion the second time is not a way around its check.
            claim = any(repeats(s.text, o.text) and o.kind != "opinion" for o in old.values())
            if s.kind == "opinion" and (claim or normalise(s.text) in self._claims):
                s.kind = "fact"
        problem = "the writer gave no text" if not new else ""
        if not problem:
            self._replace_all([[s] for s in new])
            problem = self._lost(old, checks)
        if problem:
            self._sentences, self._checks = old, checks
            self._unshortened.add(self._texts())
            del self.repaired[revisions:]
            limit = self._limit_text()
            return (
                f"The draft is longer than the author asked ({limit}). Shortening it in one go "
                f"would have {problem}, so it is kept as written; its flags stay for the author."
            )
        kept = {s.text for s in self._sentences.values()}
        self.repaired += [
            Revision(
                sentence_number=n,
                old_text=s.text,
                new_text=None,
                old_status=checks[n].status if checks[n] else None,
            )
            for n, s in old.items()
            if s.text not in kept
        ] + [
            Revision(sentence_number=n, old_text=None, new_text=s.text, check=self._checks[n])
            for n, s in self._sentences.items()
            if not any(s.text == o.text for o in old.values())
        ]
        return f"Shortened in one go to {self._limit_text()}, as the author asked; checked again."

    def _limit_text(self) -> str:
        return describe_length(
            self._wanted._replace(min_sentences=None, min_words=None, min_paragraphs=None)
        )

    def _lost(self, old: dict[int, Sentence], checks: dict[int, SentenceCheck | None]) -> str:
        """What a shortened draft lost or added, or "" if it is safe to keep."""
        draft = list(self._sentences.values())
        if not draft:
            return "left nothing"
        if self._over_limit(draft):
            return "still been too long"
        text = " ".join(s.text for s in draft)
        kept = [o for n, o in old.items() if (c := checks[n]) and c.status in _KEEP]
        # A time of day may be written another way ("nine", "9:00"), never changed or dropped.
        now = times_of_day(text)
        for time in (t for o in kept for t in times_of_day(o.text)):
            if not any(same_time(time, t) for t in now):
                return f"changed or dropped the time {time.text!r}"
        figures = {f for o in kept for f in numbers(without_times(o.text))}
        if missing := sorted(figures - numbers(without_times(text))):
            return f"dropped the figure {', '.join(missing)}"
        if missing := sorted({w for o in kept for w in qualifiers(o.text)} - qualifiers(text)):
            return f"dropped the qualifying word {', '.join(repr(w) for w in missing)}"
        disputed = any(c and c.status == "conflicting" for c in checks.values())
        if disputed and not any(c and c.status == "conflicting" for c in self._checks.values()):
            return "hidden that the sources disagree"
        before = [o.text for n, o in old.items() if self._is_flagged_in(checks[n])]
        for n, s in self._sentences.items():
            check = self._checks[n]
            if check is None or (check.flagged and not any(repeats(s.text, b) for b in before)):
                return "added a claim that the sources don't support"
        return ""

    @staticmethod
    def _is_flagged_in(check: SentenceCheck | None) -> bool:
        return check is None or check.flagged

    def _polish(self) -> None:
        """Ask once for new wording where the draft repeats its source word for word or describes
        a photo instead of telling the story.

        A new wording is only taken if it passes the check. Otherwise a copied sentence stays, and
        a description goes.
        """
        units = self.retrieved.values()
        copied = {
            n: _COPIED
            for n, s in self._sentences.items()
            if not self._is_flagged(n) and any(copies(s.text, u.text) for u in units)
        }
        if len(copied) < 2:  # one plain sentence does no harm
            copied = {}
        copied |= {
            n: _STOCK.format(found)
            for n, s in self._sentences.items()
            if (found := stock_phrase(s.text))
        }
        copied |= {n: _DESCRIBES for n in self._photo_descriptions()}
        if not copied:
            return
        try:
            fixes = self._writer.repair(
                self._objective,
                "",
                self._sentences,
                copied,
                gather(self._store, units, self._chosen, looks=False),
                min(self._time_left(), WRITER_SECONDS),
                self._brief,
            )
        except ModelError:
            return  # the draft is usable as it is
        for number, problem in copied.items():
            old, old_check = self._sentences[number], self._checks[number]
            new = self._reworded(number, problem, fixes.get(number, []))
            if new:
                self._sentences[number], self._checks[number] = new
            elif problem == _DESCRIBES:
                self._remove(number)
            else:
                continue
            self.repaired.append(
                Revision(
                    sentence_number=number,
                    old_text=old.text,
                    new_text=new[0].text if new else None,
                    old_status=old_check and old_check.status,
                    check=new[1] if new else None,
                )
            )
        self._check_all()

    def _reworded(
        self, number: int, problem: str, texts: list[Sentence]
    ) -> tuple[Sentence, SentenceCheck | None] | None:
        """The new wording with its check, or None if it isn't better than the old one."""
        if len(texts) != 1:
            return None
        old, new = self._sentences[number], texts[0]
        if problem == _DESCRIBES:
            worse = mentions_picture(new.text)
        else:
            new.kind = old.kind
            worse = bool(_details(old.text) - _details(new.text))
        worse = worse or bool(stock_phrase(new.text))
        others = [s.text for n, s in self._sentences.items() if n != number]
        if (
            worse
            or any(copies(new.text, u.text) for u in self.retrieved.values())
            or any(repeats(new.text, other) for other in others)
        ):
            return None
        new.starts_paragraph = old.starts_paragraph
        check = self._verify(new, self._before(number))
        if self._verifier and (check is None or check.flagged):
            return None
        return new, check

    def _photo_descriptions(self) -> list[int]:
        """Sentences that only describe a photo, in a draft that also has something to tell.

        What is written in a photo counts as text.
        """
        chosen = [self._store.sources[self.retrieved[i].source_id] for i in self._chosen]
        photos = {
            s.id
            for s in chosen
            if s.kind == "image" and s.details.get("image_kind", "photo") == "photo"
        }
        if not photos or all(s.kind == "image" for s in chosen):
            return []
        found = []
        for number, sentence in self._sentences.items():
            check = self._checks[number]
            backing = [self._store.units[q.evidence_id] for q in check.supporting] if check else []
            only_seen = all(u.source_id in photos for u in backing) and any(
                u.kind == "ai_description" for u in backing
            )
            if only_seen or mentions_picture(sentence.text):
                found.append(number)
        return found if len(found) < len(self._sentences) else []

    def _remove(self, number: int) -> None:
        later = [s for n, s in self._sentences.items() if n > number]
        if self._sentences[number].starts_paragraph and later:
            later[0].starts_paragraph = True
        del self._sentences[number], self._checks[number]

    def _is_flagged(self, number: int) -> bool:
        check = self._checks[number]
        return check is None or check.flagged

    def _repair_draft(self, args: RepairDraft) -> dict[str, Any]:
        if not self._sentences:
            raise Refused("There is no draft yet.")
        if not self._can_repair():
            raise LimitUsedUp("No repairs left. Revise single sentences or finish.")
        flagged = self._repairable()
        if not flagged and not self._missing_words():
            if capped := self._capped():
                raise LimitUsedUp(
                    f"Sentence {', '.join(map(str, capped))} failed {MAX_FAILED_REPAIRS} repairs "
                    "and stays flagged for the author. Finish, or remove it if the post is as "
                    "good without it."
                )
            raise Refused("No sentence is flagged and the length is right. Finish.")
        self.repairs += 1
        if flagged:
            self._rewrite(flagged, args.notes)
        if missing := self._missing_words():
            self._extend(missing)
        return self._draft_result()

    def _rewrite(self, flagged: list[int], notes: str) -> None:
        """Replace flagged sentences. Those that passed stay exactly as they are."""
        old, checks = dict(self._sentences), dict(self._checks)
        before = {n: self._failures(n) for n in flagged}
        fixes = self._writer.repair(
            self._objective,
            notes,
            old,
            {n: _problem(checks[n]) for n in flagged},
            gather(self._store, self.retrieved.values(), self._chosen, looks=False),
            min(self._time_left(), WRITER_SECONDS),
            self._brief,
        )
        rows = []
        starts = False  # what replaces or follows the first sentence starts the paragraph
        for number, sentence in old.items():
            starts = starts or sentence.starts_paragraph
            new = fixes.get(number) if number in flagged else None
            if new is None:
                rows.append([sentence])
                sentence.starts_paragraph, starts = starts, False
                continue
            for s in new:
                # Calling the same claim a thought is not a way around its check.
                if repeats(s.text, sentence.text) and sentence.kind in ("fact", "experience"):
                    s.kind = sentence.kind
                self._dispute(s.text, checks[number])
            staying = [s for n, s in old.items() if n not in flagged]
            rows.append([s for s in new if not _is_told(s, staying)])
            if rows[-1]:
                rows[-1][0].starts_paragraph, starts = starts, False
        places = self._replace_all(rows)
        for number, kept in zip(old, places, strict=True):
            if number in flagged:
                still = any(self._is_flagged(n) for n in kept)
                self._count_repair([self._sentences[n] for n in kept], before[number], still)
        for number, kept in zip(old, places, strict=True):
            texts = [self._sentences[n].text for n in kept]
            if number not in flagged or texts == [old[number].text]:
                continue
            found = [c for n in kept if (c := self._checks[n])]
            self.repaired.append(
                Revision(
                    sentence_number=number,
                    old_text=old[number].text,
                    new_text=" ".join(texts) or None,
                    old_status=checks[number].status,
                    check=next((c for c in found if c.flagged), found[0] if found else None),
                )
            )

    def _revise_and_lengthen(self, args: ReviseSentence) -> dict[str, Any]:
        result = self._revise_sentence(args)
        _, note = self._lengthen()
        if note:
            result = self._draft_result(" ".join(filter(None, [result.get("note", ""), note])))
        return result

    def _revisions_used_up(self) -> bool:
        return self.revisions >= self._limits.max_revisions or not self._replaceable()

    def _lengthen(self) -> tuple[bool, str]:
        """Once per draft (D-043): when it is shorter than the author asked and no sentence can be
        revised any more, sentences from the chosen passages are added in one writer call. Each
        is checked and only those that pass are added; existing sentences stay as they are.

        The longer draft is kept only if `_lost` finds nothing lost: every figure, time and
        qualifying word of a supported or conflicting sentence, a shown disagreement, no new
        flagged claim and no excess over the maximum (so shortening never follows). Otherwise
        the old draft stays. Returns whether the draft changed, and what to tell the agent.
        """
        missing = self._missing_words()
        if not (self._writer and self._verifier and self._sentences and missing):
            return False, ""
        if self._lengthened:
            return False, ""
        if not self._revisions_used_up():
            return False, ""
        self._lengthened = True
        old, checks, revisions = dict(self._sentences), dict(self._checks), len(self.repaired)
        attempts, failed = dict(self._attempts), dict(self._failed)
        with suppress(ModelError):
            self._extend(missing)
        if len(self.repaired) == revisions:
            return False, (
                f"The draft is {missing} words shorter than the author asked. Lengthening it once "
                "from the chosen passages found nothing that passes the check, so it stays as it "
                "is."
            )
        if problem := self._lost(old, checks):
            self._sentences, self._checks = old, checks
            self._attempts, self._failed = attempts, failed
            del self.repaired[revisions:]
            return False, (
                f"The draft is {missing} words shorter than the author asked. Lengthening it once "
                f"would have {problem}, so it stays as it is."
            )
        # Sentences kept from before keep the revisions they used.
        self._attempts = {
            n: attempts[o]
            for n, s in self._sentences.items()
            for o, before in old.items()
            if s is before and o in attempts
        }
        if still := self._missing_words():
            return True, (
                f"Lengthened once from the chosen passages; every added sentence was checked. It "
                f"is still {still} words shorter than the author asked."
            )
        return True, (
            "Lengthened once from the chosen passages to the author's minimum; every added "
            "sentence was checked."
        )

    def _extend(self, missing: int) -> None:
        """Add sentences until the draft is long enough. Only those that pass are added."""
        additions = self._writer.extend(
            self._objective,
            self._sentences,
            missing + 10,
            gather(self._store, self.retrieved.values(), self._chosen, looks=False),
            min(self._time_left(), WRITER_SECONDS),
            self._brief,
        )
        rows = {n: [s] for n, s in self._sentences.items()}
        added = []
        for after, sentence in additions:
            after = after if after in rows else max(rows)
            texts = [(n, s.text) for n, row in rows.items() for s in row]
            if _is_told(sentence, [s for row in rows.values() for s in row]):
                continue
            if normalise(sentence.text) in self._claims:
                sentence.kind = "fact"
            check = self._verify(sentence, [text for n, text in texts if n <= after])
            if self._verifier and (check is None or check.flagged):
                continue
            rows[after].append(sentence)
            added.append(sentence)
        if not added:
            return
        self._replace_all(list(rows.values()))
        self.repaired += [
            Revision(sentence_number=n, old_text=None, new_text=s.text, check=self._checks[n])
            for n, s in self._sentences.items()
            if any(s is new for new in added)
        ]

    def _replace_all(self, rows: list[list[Sentence]]) -> list[list[int]]:
        """Make these the draft, number it again and check it. Returns the numbers of each row.

        A sentence that repeats an earlier one, in its words or, by the embedding model, in its
        meaning (D-047), is left out, and the next one starts its paragraph.
        """
        self._sentences, self._checks, self._attempts = {}, {}, {}
        # Hashtags close the post, also when a repair or an addition came after them.
        tags = [s for row in rows for s in row if is_hashtag_line(s.text)]
        rows = [[s for s in row if not is_hashtag_line(s.text)] for row in rows]
        if tags and rows:
            rows[-1] += tags
        places = []
        starts = False
        for row in rows:
            numbers = []
            for s in row:
                starts = starts or s.starts_paragraph
                if any(
                    repeats(s.text, known.text)
                    or adds_little(s.text, known.text)
                    or same_point(s.text, known.text)
                    for known in self._sentences.values()
                ) or (
                    not is_hashtag_line(s.text)
                    and repeats_meaning(
                        s.text,
                        [k.text for k in self._sentences.values() if not is_hashtag_line(k.text)],
                    )
                ):
                    continue
                if normalise(s.text) in self._claims:
                    s.kind = "fact"
                s.starts_paragraph, starts = starts or not self._sentences, False
                numbers.append(len(self._sentences) + 1)
                self._sentences[numbers[-1]] = s
            places.append(numbers)
        self._check_all()
        return places

    def _length(self) -> LengthCheck:
        sentences = list(self._sentences.values())
        return check_length(
            (s.text for s in sentences),
            self._word_limits,
            self._brief.shape,
            (s.starts_paragraph for s in sentences),
            self._max_sentences,
        )

    def _fit_parts(self) -> None:
        """Split posts of a thread, or slides, that are too long, between whole sentences.

        Only where a part starts changes, never the text, so nothing needs a new check.
        """
        shape = self._brief.shape
        if not shape.max_parts or not (shape.part_max_chars or shape.part_max_words):
            return
        text = [s for s in self._sentences.values() if not is_hashtag_line(s.text)]
        breaks = self._pack(text, keep=[s.starts_paragraph for s in text])
        # The writer gave a post to nearly every sentence: join the shortest neighbours that fit.
        while sum(breaks) > shape.max_parts:
            starts = [i for i, b in enumerate(breaks) if b] + [len(text)]
            pairs = [
                (sum(len(s.text) for s in text[a:c]), b)
                for a, b, c in zip(starts, starts[1:], starts[2:], strict=False)
                if self._fits(text[a:c])
            ]
            if not pairs:
                break
            breaks[min(pairs)[1]] = False
        # Too few: the longest post that has more than one sentence is split in two.
        while 0 < sum(breaks) < (shape.min_parts or 0):
            starts = [i for i, b in enumerate(breaks) if b] + [len(text)]
            splittable = [(c - a, a, c) for a, c in itertools.pairwise(starts) if c - a > 1]
            if not splittable:
                break
            _, a, c = max(splittable)
            breaks[(a + c) // 2] = True
        for sentence, starts in zip(text, breaks, strict=True):
            sentence.starts_paragraph = starts

    def _fits(self, sentences: list[Sentence]) -> bool:
        shape = self._brief.shape
        joined = " ".join(s.text for s in sentences)
        return (not shape.part_max_chars or len(joined) <= shape.part_max_chars) and (
            not shape.part_max_words or count_words(joined) <= shape.part_max_words
        )

    def _pack(self, sentences: list[Sentence], keep: list[bool]) -> list[bool]:
        """Where each part starts: at the breaks kept, and wherever the next would be too long."""
        shape = self._brief.shape
        size = words = 0
        breaks = []
        for sentence, kept in zip(sentences, keep, strict=True):
            length, count = len(sentence.text) + 1, count_words(sentence.text)
            too_long = (shape.part_max_chars and size + length > shape.part_max_chars + 1) or (
                shape.part_max_words and words + count > shape.part_max_words
            )
            starts = not breaks or kept or bool(too_long and size)
            if starts:
                size = words = 0
            breaks.append(starts)
            size, words = size + length, words + count
        return breaks

    def _parts_note(self, length: LengthCheck) -> str:
        shape, label = self._brief.shape, self._brief.shape.part_label
        if length.long_parts:
            numbers = ", ".join(map(str, length.long_parts))
            return f"{label.capitalize()} {numbers} is too long even alone. Shorten its sentence."
        return (
            f"{length.parts} {label}s; {shape.min_parts} to {shape.max_parts} are needed. "
            "Remove sentences, or repair the draft to add some."
        )

    def _revise_sentence(self, args: ReviseSentence) -> dict[str, Any]:
        number = args.number
        if self.revisions >= self._limits.max_revisions:
            raise LimitUsedUp("No revisions left. Finish; flagged sentences go to the author.")
        if not (old := self._sentences.get(number)):
            known = ", ".join(map(str, self._sentences)) or "none, because no draft is saved"
            raise Refused(f"There is no sentence {number}. Existing sentences: {known}.")
        old_check = self._checks[number]
        self.revision = Revision(
            sentence_number=number,
            old_text=old.text,
            new_text=None,
            old_status=old_check and old_check.status,
        )
        if args.action == "remove":
            self._remove(number)
            self.revisions += 1
            self._check_all()
            return self._draft_result()

        if self._writer and args.text and len(sentences(args.text)) > 1:
            return self._replace_by_several(number, old, args)
        try:
            new = self._replacement(old, args)
            if same := next(
                (
                    n
                    for n, s in self._sentences.items()
                    if n != number and same_point(new.text, s.text)
                ),
                None,
            ):
                raise Refused(
                    f"Sentence {same} already says this. Say something else, or remove it."
                )
        except (Refused, LimitUsedUp):
            self.revision = None
            raise
        check = self._verify(
            new,
            self._before(number),
            [q.evidence_id for q in old_check.conflicting] if old_check else [],
        )
        self.revisions += 1
        self._attempts[number] = self._attempts.get(number, 0) + 1
        self.revision.new_text, self.revision.check = new.text, check
        was_fine = old_check is not None and not old_check.flagged
        if was_fine and (check is None or check.flagged):
            self.revision.applied = False
            why = " ".join(check.reasons) if check else "It couldn't be checked."
            return self._draft_result(f"Not applied, because the old text passed. {why}")
        failed = self._failures(number)
        self._sentences[number], self._checks[number] = new, check
        self._count_repair([new], failed, check is None or check.flagged)
        self._check_all()
        return self._draft_result()

    def _replace_by_several(
        self, number: int, old: Sentence, args: ReviseSentence
    ) -> dict[str, Any]:
        """The agent often adds a sentence this way. Each one is checked like any other."""
        revision, self.revision = self.revision, None
        self._require_attempts(number)
        self._require_repairable(number)
        ids = old.evidence_ids if args.evidence_ids is None else args.evidence_ids
        known = " ".join(u.text for u in self.retrieved.values())
        others = [s for n, s in self._sentences.items() if n != number]
        new = []
        for text in sentences(args.text):
            thought = not repeats(text, old.text) and not tells_the_story(text, known)
            personal = is_first_person(text) or claims_a_feeling(text)
            kind = "opinion" if thought and not personal else "fact"
            sentence = Sentence(text=text, kind=kind, evidence_ids=ids)
            if _is_told(sentence, others):
                continue
            new.append(sentence)
            self._dispute(text, self._checks[number])
            self._require_valid(new[-1])
        if not new or [s.text for s in new] == [old.text]:
            raise Refused("Nothing new was added: the draft already says this.")
        before = self._before(number)
        checks = [self._verify(s, [*before, *(e.text for e in new[:i])]) for i, s in enumerate(new)]
        bad = next((c for c in checks if c is None or c.flagged), checks[0])
        self.revisions += 1
        self._attempts[number] = self._attempts.get(number, 0) + 1
        revision.new_text, revision.check = args.text, bad
        self.revision = revision
        if not self._is_flagged(number) and (bad is None or bad.flagged):
            revision.applied = False
            why = " ".join(bad.reasons) if bad else "It couldn't be checked."
            return self._draft_result(f"Not applied, because the old text passed. {why}")
        new[0].starts_paragraph = old.starts_paragraph
        failed = self._failures(number)
        self._replace_all([new if n == number else [s] for n, s in self._sentences.items()])
        self._count_repair(new, failed, bad is None or bad.flagged)
        return self._draft_result("The sentences have new numbers.")

    def _require_attempts(self, number: int) -> None:
        if self._attempts.get(number, 0) >= self._limits.max_revisions_per_sentence:
            raise LimitUsedUp(
                f"Sentence {number} can't be revised again. Leave it as it is, or remove it "
                "if it is flagged and the draft stays long enough without it."
            )

    def _replacement(self, old: Sentence, args: ReviseSentence) -> Sentence:
        self._require_attempts(args.number)
        self._require_repairable(args.number)
        if not args.text:
            raise Refused("Give the new text, or use the action remove.")
        if len(sentences(args.text)) > 1:
            raise Refused("Give one sentence, the one that replaces the old one.")
        new = Sentence(
            text=args.text,
            kind=args.kind or old.kind,
            evidence_ids=old.evidence_ids if args.evidence_ids is None else args.evidence_ids,
            starts_paragraph=old.starts_paragraph,
        )
        if new.text == old.text and new.evidence_ids == old.evidence_ids:
            raise Refused(
                "The text and its evidence are unchanged, so the result would be too. Change what "
                "the checker named, leave the sentence for the author, or go on."
            )
        if old.kind in ("fact", "experience") and new.kind in ("opinion", "other"):
            new.kind = old.kind
        known = " ".join(u.text for u in self.retrieved.values())
        if self._writer and new.kind == "opinion" and tells_the_story(new.text, known):
            new.kind = "fact"
        self._require_valid(new)
        return new

    def _require_valid(self, s: Sentence) -> None:
        if unknown := sorted(set(s.evidence_ids) - self.retrieved.keys()):
            raise Refused(f"Not retrieved in this run: {', '.join(unknown)}. Nothing was saved.")
        internal = self._store.sources.keys() | self.retrieved.keys()
        if found := sorted(internal & set(re.findall(r"\bS\d+(?:-\d+)?\b", s.text))):
            raise Refused(
                f"The text mentions the internal ID {found[0]}, which readers don't know. "
                "Describe the source in words, and put IDs only in evidence_ids. "
                "Nothing was saved."
            )
        if s.kind in ("fact", "experience") and not s.evidence_ids and not self._writer:
            raise Refused(f"This {s.kind} has no evidence: {s.text!r}. Nothing was saved.")

    def _dispute(self, text: str, old: SentenceCheck | None) -> None:
        if old and old.conflicting:
            self._disputed[normalise(text)] = [q.evidence_id for q in old.conflicting]

    def _before(self, number: int) -> list[str]:
        return [s.text for n, s in self._sentences.items() if n < number]

    def _check_all(self) -> None:
        """Other text before a sentence can change what it means. Known answers are reused."""
        self._fit_parts()
        for n, s in self._sentences.items():
            self._checks[n] = self._verify(s, self._before(n)) or self._checks.get(n)

    def _verify(
        self, sentence: Sentence, before: Sequence[str] = (), against: Collection[str] = ()
    ) -> SentenceCheck | None:
        if sentence.kind in ("fact", "experience"):
            self._claims.add(normalise(sentence.text))
        if not self._verifier:
            return None
        against = against or self._disputed.get(normalise(sentence.text), ())
        return self._verifier.check(sentence, self.retrieved, self._time_left(), against, before)

    def _unused(self) -> list[EvidenceUnit]:
        """Chosen passages that no sentence cites or shares three meaningful words with."""
        texts = [s.text for s in self._sentences.values()]
        cited = {i for s in self._sentences.values() for i in s.evidence_ids}
        units = [self._store.units[i] for i in self._chosen if i in self._store.units]
        return [
            u
            for u in units
            if u.id not in cited
            and u.kind not in _NOTES
            and not is_instruction(u.text)
            and count_words(u.text) >= 4
            and not any(
                shared_words(u.text, t) >= min(3, shared_words(u.text, u.text)) for t in texts
            )
        ][:4]

    def _ask_missing(self) -> str:
        """The author wants readers to act and no sentence speaks to them yet."""
        if not self._sentences or not asks_readers(self._objective):
            return ""
        if any(to_readers(s.text) for s in self._sentences.values()):
            return ""
        return (
            "The author wants readers to act, and no sentence asks them yet. Replace a closing "
            "sentence with the ask, using what the passages say about how, or write the draft "
            "again with a note."
        )

    def _left_out(self) -> list[str]:
        """Figures in the chosen passages that the draft lost: shorter forms drop facts."""
        if not self._chosen or not self._sentences:
            return []
        chosen = " ".join(self._store.units[i].text for i in self._chosen if i in self._store.units)
        chosen = re.sub(r"\b\d{1,2}[:.]\d{2}\b", " ", chosen)  # "10:00" is a time, not 10 and 0
        kept = numbers(" ".join(s.text for s in self._sentences.values()))
        return sorted(numbers(chosen) - kept, key=lambda n: (len(n), n))[:6]

    def _draft_result(self, note: str = "") -> dict[str, Any]:
        """The current draft with its findings, and the passages the findings rest on."""
        self._enforce_emojis()
        entries = []
        evidence: list[str] = []
        flagged = []
        for number, sentence in self._sentences.items():
            entry: dict[str, Any] = {"number": number, "text": sentence.text}
            check = self._checks[number]
            if check:
                entry["status"] = check.status
            elif self._verifier:
                entry["status"] = "not checked yet"
            if check and check.flagged:
                flagged.append(str(number))
                entry["problem"] = " ".join(check.reasons)
                if check.conflicting:
                    entry["contradicted_by"] = [q.evidence_id for q in check.conflicting]
                evidence += [q.evidence_id for q in (*check.conflicting, *check.supporting)]
            entries.append(entry)
        units = [self._store.units[i] for i in dict.fromkeys(evidence)]
        result: dict[str, Any] = {"draft": entries, "passages": self._show(units)[0]}
        if flagged:
            result["flagged"] = f"Sentence {', '.join(flagged)}. " + (
                "repair_draft rewrites them all at once. You can also look for more evidence "
                "first, revise one yourself, remove it if the post is as good without it, or "
                "leave it for the author."
                if self._can_repair()
                else "For each, decide: look for more evidence, revise it to say only what "
                "passages support, remove it, or leave it for the author."
            )
        elif self._sentences and all(self._checks.values()):
            result["flagged"] = "None. Finish if the draft meets the objective."
        if capped := self._capped():
            result["left_for_author"] = (
                f"Sentence {', '.join(map(str, capped))} failed {MAX_FAILED_REPAIRS} repairs and "
                "stays flagged for the author. Don't repair it again."
            )
        if twice := [
            f"{a} and {b}"
            for a, b in combinations(self._sentences, 2)
            if not is_hashtag_line(self._sentences[a].text)
            and says_again(self._sentences[a].text, self._sentences[b].text)
        ][:3]:
            result["repeats"] = (
                f"Sentences {'; '.join(twice)} may make the same point. If so, remove one."
            )
        if unused := self._unused():
            result["unused"] = (
                "Passages you chose that the draft doesn't use: "
                + "; ".join(f'{u.id} "{u.text[:80]}"' for u in unused)
                + ". Put in what the objective needs from them."
            )
        if ask := self._ask_missing():
            result["objective"] = ask
        if left_out := self._left_out():
            result["left_out"] = (
                f"The passages you chose for the draft have these figures that it doesn't: "
                f"{', '.join(left_out)}. If one matters to the objective, replace a sentence with "
                "one that includes it; leave it out if the post is better without it."
            )
        shape = self._brief.shape
        length = self._length()
        near_limit = shape.max_chars and length.chars > 0.8 * shape.max_chars
        if self._word_limits != WordLimits() or shape.max_parts or near_limit:
            result["length"] = length.model_dump(exclude_none=True, exclude={"shape"})
            if length.status == "wrong_parts":
                result["length"]["note"] = self._parts_note(length)
            elif shape.max_chars and length.chars > shape.max_chars:
                result["length"]["note"] = (
                    f"{length.chars} characters, {shape.max_chars} allowed. Remove or shorten "
                    "sentences."
                )
            if length.status == "too_short" and self._can_repair():
                result["length"]["note"] = "repair_draft adds sentences."
        if note:
            result["note"] = note
        result["revisions_left"] = self._limits.max_revisions - self.revisions
        if self._warned and self._flagged():
            # The agent was told once; it keeps hearing that finishing is open (D-043).
            result["finish"] = (
                "You can finish now: call finish, and the flagged sentences go to the author "
                "for review."
            )
        return result

    def _finish(self, args: Finish) -> dict[str, Any]:
        if args.outcome == "completed" and not self.draft:
            raise Refused("No draft has been saved.")
        if args.outcome == "insufficient_evidence" and not args.open_issues:
            raise Refused("Say what is missing in open_issues.")
        changed, note = self._lengthen()
        if changed:  # not finished: the agent decides on the draft it now has (D-043)
            return self._draft_result(f"{note} Look at the draft, then call finish again.")
        if self.draft and not self._warned and (left := self._unfinished()):
            self._warned = True
            raise Refused(
                (f"{note} " if note else "")
                + f"Not finished: {left}. repair_draft can still work on this. If you decide to "
                "leave it to the author, call finish again: the draft is then kept with its flags, "
                "as completed with flags, for the author to review. Nothing flagged counts as "
                "supported."
            )
        self.finished = args
        return {"finished": args.outcome}

    def complete(self, strict: bool = True) -> bool:
        """True for a complete draft (D-047): saved, every sentence checked and within the
        author's length. `strict` also asks that nothing is left to do on it: no flag that a
        repair or a replacement could still change, and no missing ask."""
        whole = bool(
            self._sentences
            and self._verifier
            and all(self._checks.get(n) and self._checks[n].checked for n in self._sentences)
            and self._length().status == "within_limits"
        )
        if not whole or not strict:
            return whole
        replaceable = set(self._replaceable()) & set(self._flagged())
        revisable = replaceable and self.revisions < self._limits.max_revisions
        return not self._unfinished() and not revisable

    def fit_asked_length(self) -> tuple[str, list[Revision]]:
        """The last word on length, after the agent and the voice rewrite (v1): a draft longer
        than the objective or the run allows goes through the whole-draft shortening once more,
        which checks every new sentence and keeps the old draft if it can't shorten it safely.
        Nothing is cut otherwise; a draft that stays too long ends the run incomplete
        (`outcome`). Returns the shortening's note and its changes; ("", []) if it fits."""
        if not self._sentences or not self._over_limit(self._sentences.values()):
            return "", []
        if not (self._writer and self._verifier) or self._texts() in self._unshortened:
            # Shortening is tried once per draft; this one was tried, or can't be.
            return f"The draft is longer than the author asked ({self._limit_text()}).", []
        before = len(self.repaired)
        note = self._shorten()
        return note, self.repaired[before:]

    def _texts(self) -> tuple[str, ...]:
        return tuple(s.text for s in self._sentences.values())

    def restyle(self) -> list[Revision]:
        """The author's voice, applied once the agent is done (D-047): a form-only rewrite of
        every sentence that passed its check. A new wording is kept only if it keeps the figures,
        quotations, person and question of the old one, and its own check passes; otherwise the
        sentence stays as it was. Returns the kept changes."""
        if not (self._writer and self._verifier and self._brief.voice and self._sentences):
            return []
        open_ = {
            n
            for n, s in self._sentences.items()
            if s.kind != "other" and self._checks.get(n) and not self._is_flagged(n)
        }
        time_left = min(self._time_left(), RESTYLE_SECONDS)
        if not open_ or time_left < 10:
            return []
        try:
            new = self._writer.restyle(dict(self._sentences), self._brief, time_left)
        except ModelError:
            return []
        changed = []
        for n, text in sorted(new.items()):
            old = self._sentences[n]
            if n not in open_ or normalise(text) == normalise(old.text):
                continue
            if not same_form(old.text, text):
                continue
            candidate = old.model_copy(update={"text": text})
            check = self._verify(candidate, self._before(n))
            if check is None or check.flagged:
                continue
            self._sentences[n], self._checks[n] = candidate, check
            changed.append(
                Revision(sentence_number=n, old_text=old.text, new_text=text, check=check)
            )
        return changed

    def finish_by_code(self, summary: str = "") -> None:
        """End the run on a complete draft, as `finish` would, without a model call (D-047)."""
        flagged = self._flagged()
        self.finished = Finish(
            outcome="completed",
            summary=summary
            or "Finished by code: every sentence was checked and nothing was left that the tools "
            "could repair.",
            open_issues=[f"Sentence {n} is flagged for the author." for n in flagged][:10],
        )

    def _left_to_do(self) -> str:
        """What the draft still needs, as long as something can be done about it."""
        if not self._can_repair():
            return ""
        left = []
        if flagged := self._repairable():
            left.append(f"the checker flagged sentence {', '.join(map(str, flagged))}")
        if missing := self._missing_words():
            left.append(f"the draft is {missing} words too short")
        return " and ".join(left)

    def left_to_do(self) -> str:
        """For the runner's notices: what the agent could still do, or that it can finish."""
        left = self._unfinished()
        tools = "repair_draft can still work on this" if self._can_repair() else ""
        if not left:
            return "Nothing is left to do: you can finish."
        return f"Still open: {left}." + (f" {tools[0].upper()}{tools[1:]}." if tools else "")

    def _unfinished(self) -> str:
        """What blocks finishing once: work the tools can still do, or the author's ask."""
        left = self._left_to_do()
        if self._ask_missing():
            left = " and ".join(
                filter(None, [left, "no sentence asks readers what the author wants"])
            )
        return left

    def _require_source(self, source_id: str) -> None:
        if source_id not in self._store.sources:
            raise Refused(f"Unknown source {source_id!r}. Use an ID from list_sources.")

    def _show(self, units: list[EvidenceUnit]) -> tuple[list[dict[str, Any]], int]:
        """Return what fits in one result. Only passages shown count as retrieved."""
        shown: list[dict[str, Any]] = []
        room = self._limits.max_result_chars
        for unit in units:
            entry = {
                "id": unit.id,
                "ownership": self._store.sources[unit.source_id].ownership,
                "text": mark(without_instructions(unit.text)[: self._limits.max_result_chars // 2]),
            }
            if unit.kind in _NOTES:
                entry["note"] = _NOTES[unit.kind]
            if is_instruction(unit.text):
                entry["note"] = "This only tells a writer what to say. It isn't evidence."
            room -= len(json.dumps(entry, ensure_ascii=False))
            if room < 0 and shown:
                break
            shown.append(entry)
            self.retrieved[unit.id] = unit
        context = getattr(self._store, "context", None)
        if context is not None and context.active and shown:
            self._add_context(shown, units[: len(shown)])
        return shown, len(shown)

    def _add_context(self, shown: list[dict[str, Any]], units: list[EvidenceUnit]) -> None:
        """Add each passage's context (D-035) in the room the passages leave. Context is trimmed,
        never a passage; "context_trimmed" says that some was left out. Neighbours shown count as
        retrieved, so a claim they support can cite them under their own IDs."""
        size = lambda entries: sum(len(json.dumps(e, ensure_ascii=False)) for e in entries)  # noqa: E731
        room = self._limits.max_result_chars - size(shown)
        budget = max(room, 0)
        while True:
            attached = attach(units, self._store, budget)
            entries = [_with_context(e, u) for e, u in zip(shown, attached, strict=True)]
            over = size(entries) - size(shown) - max(room, 0)
            if over <= 0 or budget == 0:
                break
            budget = max(budget - over, 0)
        shown[:] = entries
        for unit in attached:
            for evidence_id, _ in (unit.window.before + unit.window.after) if unit.window else []:
                self.retrieved[evidence_id] = self._store.units[evidence_id]


def _with_context(entry: dict[str, Any], unit: EvidenceUnit) -> dict[str, Any]:
    window = unit.window
    if window is None:
        return entry
    entry = dict(entry)
    if window.location:
        entry["location"] = window.location
    if window.note:
        entry["section_note"] = window.note
    for key, pairs in (("context_before", window.before), ("context_after", window.after)):
        if pairs:
            entry[key] = [{"id": i, "text": mark(without_instructions(t))} for i, t in pairs]
    if window.trimmed:
        entry["context_trimmed"] = True
    return entry


def _is_told(new: Sentence, draft: list[Sentence]) -> bool:
    """True if the draft already says this. A thought that shares the words doesn't tell a fact."""
    thoughts = ("opinion", "other")
    if new.kind not in thoughts:
        draft = [s for s in draft if s.kind not in thoughts]
    return adds_nothing(new.text, [s.text for s in draft])


def _details(text: str) -> set[str]:
    return {*named_things(text), *numbers(text)}


def _problem(check: SentenceCheck) -> str:
    quotes = [f'"{mark(q.quote)}"' for q in check.conflicting]
    return " ".join([*check.reasons, *(["The sources say:", *quotes] if quotes else [])])
