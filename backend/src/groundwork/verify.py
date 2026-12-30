"""Checks a draft against the sources without trusting what the agent said about it.

For each sentence, code searches every source again, a model compares the sentence with the
passages found, and code checks the model's answer. Code can only make a result stricter.
"""

import base64
import json
import re
import time
from collections.abc import Callable, Collection, Sequence
from functools import partial
from importlib.resources import files
from itertools import chain, zip_longest
from typing import Literal, NamedTuple, Protocol

from pydantic import BaseModel, Field

from groundwork import align, embed
from groundwork import decompose as dc
from groundwork import facts as fact_graph
from groundwork import verifier as independent
from groundwork.agent.records import (
    CheckStatus,
    ClaimCheck,
    Decomposition,
    Quote,
    RunRecord,
    Sentence,
    SentenceCheck,
    asked_limits,
    check_length,
    outcome,
)
from groundwork.config import VerifierMode, decompose_from_env, verifier_settings_from_env
from groundwork.context import (
    FOLLOW_UP_CONTEXT_CHARS,
    JSON_PREFACE,
    TEXT_PREFACE,
    as_entry,
    as_text,
    attach,
    has_context,
)
from groundwork.evidence import EvidenceStore
from groundwork.followup import ModelFollowUp
from groundwork.llm import JsonModel, ModelError, ModelTimeout, recording_answers
from groundwork.media import VALUE_NOTE
from groundwork.severity import WORDING
from groundwork.sources import EvidenceUnit
from groundwork.spotlight import for_judge
from groundwork.textcheck import (
    TIME_WORDS,
    about_another,
    added_link,
    added_rate,
    amounts,
    claims_a_feeling,
    comparable,
    denies_proof,
    denies_what_is_unknown,
    earlier_figures,
    feelings,
    for_checking,
    hashtag_words,
    hashtags,
    inferred_from_looks,
    is_first_person,
    is_hashtag_line,
    is_instruction,
    is_remark,
    is_taken_back,
    lost_doubt,
    lost_limit,
    mentions_picture,
    more_than_said,
    names_topic,
    normalise,
    numbers,
    one_end,
    only_figures,
    other_figure,
    other_people,
    other_thing_alone,
    part_of,
    quotations,
    relies_on,
    repeats,
    reported_figures,
    reports_doubt,
    reports_other_figure,
    rounds,
    same_amount,
    shared_words,
    shares_topic,
    takes_back,
    without_instructions,
    words_only_in,
    wrong_speaker,
)
from groundwork.verifier import IndependentVerifier, ranked
from groundwork.verifier import shared as shared_verifier

_PROMPTS = files("groundwork").joinpath("prompts")
PROMPT = _PROMPTS.joinpath("judge.md").read_text(encoding="utf-8")
SECOND_LOOK_PROMPT = _PROMPTS.joinpath("second_look.md").read_text(encoding="utf-8")
LOOK_PROMPT = _PROMPTS.joinpath("look.md").read_text(encoding="utf-8")


class Finding(BaseModel):
    id: str = Field(description="Passage ID")
    quote: str = Field(description="Words copied exactly from that passage")


class Judgement(BaseModel):
    """The model fills this in from top to bottom, so it compares before it decides."""

    reason: str = Field(
        max_length=600,
        description="What the closest passage says, then what the sentence claims beyond it, if "
        "anything",
    )
    claim_type: Literal["fact", "experience", "opinion", "other"]
    contradicts: list[Finding] = Field(max_length=8)
    supports: list[Finding] = Field(max_length=8)
    verdict: Literal[
        "fully_stated", "goes_beyond", "contradicted", "sources_disagree", "not_mentioned"
    ]

    @property
    def complete(self) -> bool:
        """Listing a passage as support isn't enough: the verdict must agree."""
        return self.verdict == "fully_stated"


class Difference(BaseModel):
    """A second look at a sentence and the passages that were quoted for it."""

    meaning: str = Field(max_length=600)
    difference: str = Field(max_length=600)
    kind: Literal["same", "cause", "certainty", "scope", "quantity", "detail", "opposite"]


class Look(BaseModel):
    """What the model sees when it compares a sentence with the original image."""

    seen: str = Field(max_length=800)
    beyond: str = Field(max_length=600)
    verdict: Literal["visible", "beyond", "wrong"]


class Judge(Protocol):
    """A judge may also have the methods and the `follow_up` below. Without `compare`, the first
    answer stands. Without `look`, what only an image shows needs the author's confirmation.
    Without `follow_up`, sentences aren't checked for lost context and similar problems."""

    def __call__(
        self, sentence: str, passages: list[EvidenceUnit], timeout_s: float
    ) -> Judgement: ...


class ModelJudge:
    def __init__(self, model: JsonModel):
        self._model = model
        self.follow_up = ModelFollowUp(model)
        settings = getattr(model, "settings", None)
        name = getattr(settings, "name", type(model).__name__)
        self.model_id = f"{name}|ctx={getattr(settings, 'num_ctx', '')}"  # keys decompositions

    def __call__(self, sentence: str, passages: list[EvidenceUnit], timeout_s: float) -> Judgement:
        listed = [
            {"source": source, "passages": [as_entry(p) for p in found]}
            for source, found in _in_reading_order(passages).items()
        ]
        shown = f"Passages:\n{json.dumps(listed, ensure_ascii=False, indent=0)}"
        if has_context(passages):  # D-035
            shown = f"{JSON_PREFACE}\n\n{shown}"
        return self._model.ask_json(_question(PROMPT, shown, sentence), Judgement, timeout_s)

    def compare(
        self, sentence: str, passages: list[EvidenceUnit], titles: dict[str, str], timeout_s: float
    ) -> Difference:
        """Say how the sentence differs from passages that were quoted for it.

        Titles are only given here. In the first question they made the model miss disagreements
        between sources.
        """
        context = has_context(passages)  # D-035
        shown = "\n\n".join(
            "\n".join(
                [f"Passages from {json.dumps(titles[source], ensure_ascii=False)}:"]
                + [
                    as_text(p, json.dumps(for_judge(p.text), ensure_ascii=False))
                    if context
                    else json.dumps(for_judge(p.text), ensure_ascii=False)
                    for p in found
                ]
            )
            for source, found in _in_reading_order(passages).items()
        )
        if context:
            shown = f"{TEXT_PREFACE}\n\n{shown}"
        messages = _question(SECOND_LOOK_PROMPT, shown, sentence)
        return self._model.ask_json(messages, Difference, timeout_s)

    def decompose(self, sentence: str, previous: str, timeout_s: float) -> dc.Split:
        """Propose the separate facts of a sentence (D-037). Temperature 0, a fixed format."""
        content = (
            f"Sentence before:\n{json.dumps(previous, ensure_ascii=False)}\n\n"
            f"Sentence:\n{json.dumps(sentence, ensure_ascii=False)}"
        )
        messages = [{"role": "system", "content": dc.PROMPT}, {"role": "user", "content": content}]
        return self._model.ask_json(messages, dc.Split, timeout_s)

    def look(self, sentence: str, picture: bytes, timeout_s: float) -> Look:
        """Compare a sentence with an image, without any passage or note."""
        question = {
            "role": "user",
            "content": f"Sentence:\n{json.dumps(sentence, ensure_ascii=False)}",
            "images": [base64.b64encode(picture).decode()],
        }
        messages = [{"role": "system", "content": LOOK_PROMPT}, question]
        return self._model.ask_json(messages, Look, timeout_s)


def _in_reading_order(passages: list[EvidenceUnit]) -> dict[str, list[EvidenceUnit]]:
    """Grouped by source, so that "this doesn't prove it" follows what it is about."""
    by_source: dict[str, list[EvidenceUnit]] = {}
    for p in sorted(passages, key=lambda p: (p.source_id, _position(p.id))):
        by_source.setdefault(p.source_id, []).append(p)
    return by_source


def _question(prompt: str, shown: str, sentence: str) -> list[dict[str, str]]:
    content = f"{shown}\n\nSentence:\n{json.dumps(sentence, ensure_ascii=False)}"
    return [{"role": "system", "content": prompt}, {"role": "user", "content": content}]


class _Contextual:
    """The judge, shown each passage with its context (D-035). Only copies of the passages carry
    the context; the verifier keeps judging and checking quotes with the passages themselves."""

    def __init__(self, judge: "Judge", store: EvidenceStore):
        self._judge, self._store = judge, store
        follow_up = getattr(judge, "follow_up", None)
        self.follow_up = _ContextualFollowUp(follow_up, store) if follow_up else None

    def __call__(self, sentence: str, passages: list[EvidenceUnit], timeout_s: float) -> Judgement:
        return self._judge(sentence, attach(passages, self._store), timeout_s)

    def __getattr__(self, name: str):
        found = getattr(self._judge, name)  # AttributeError if the judge can't do it
        if name != "compare":
            return found  # look: an image, without passages
        return lambda sentence, passages, titles, timeout_s: found(
            sentence, attach(passages, self._store), titles, timeout_s
        )


class _SecondOpinion:
    """The independent verifier (D-036) beside or in place of the judge, by mode:

    - verifier_only: its score replaces the judge's support judgement; no opinion is a failed
      check, never support;
    - either_flags: the judge's "fully stated" becomes "not mentioned" when the verifier's support
      probability is at most 0.5;
    - verifier_clears: the judge's "not mentioned" or "goes beyond", without a contradiction,
      becomes "fully stated" when the verifier's probability is at least 0.9.

    Only the judge's answer changes. Every code check in `decide` runs on it afterwards and can
    still flag the sentence; contradictions are never cleared. AI image descriptions aren't shown
    to the verifier, and instructions inside a passage are left out of its text.
    """

    def __init__(self, judge: "Judge", verifier: "IndependentVerifier", mode: VerifierMode):
        self._judge, self._verifier, self._mode = judge, verifier, mode
        self.follow_up = getattr(judge, "follow_up", None)

    def __getattr__(self, name: str):
        return getattr(self._judge, name)  # compare and look stay the judge's

    def _opinion(self, sentence: str, passages: list[EvidenceUnit], timeout_s: float):
        shown = [
            (p.id, without_instructions(p.text)) for p in passages if p.kind != "ai_description"
        ]
        return self._verifier.score(sentence, shown, timeout_s)

    def __call__(self, sentence: str, passages: list[EvidenceUnit], timeout_s: float) -> Judgement:
        texts = {p.id: p.text for p in passages}
        if self._mode == "verifier_only":
            opinion = self._opinion(sentence, passages, timeout_s)
            if opinion.probability is None:
                failure = ModelTimeout if "timeout" in opinion.reason else ModelError
                raise failure(opinion.reason)
            if opinion.supported:
                found = ranked(sentence, list(opinion.best), texts)
                return Judgement(
                    reason=f"Independent verifier: support probability {opinion.probability:.2f}.",
                    claim_type="fact",
                    contradicts=[],
                    supports=[Finding(id=i, quote=texts[i]) for i in found],
                    verdict="fully_stated",
                )
            return Judgement(
                reason=f"Independent verifier: support probability {opinion.probability:.2f}, "
                "at most 0.5.",
                claim_type="fact",
                contradicts=[],
                supports=[],
                verdict="not_mentioned",
            )
        started = time.monotonic()
        judgement = self._judge(sentence, passages, timeout_s)
        left = timeout_s - (time.monotonic() - started)
        if self._mode == "either_flags" and judgement.complete:
            opinion = self._opinion(sentence, passages, left)
            if opinion.probability is not None and not opinion.supported:
                note = f"Independent verifier: support probability {opinion.probability:.2f}. "
                return judgement.model_copy(
                    update={"verdict": "not_mentioned", "reason": (note + judgement.reason)[:600]}
                )
        elif (
            self._mode == "verifier_clears"
            and judgement.verdict in ("not_mentioned", "goes_beyond")
            and not judgement.contradicts
        ):
            opinion = self._opinion(sentence, passages, left)
            if opinion.clears:
                supports = judgement.supports or [
                    Finding(id=i, quote=texts[i])
                    for i in ranked(sentence, list(opinion.best), texts)
                ]
                note = f"Independent verifier: support probability {opinion.probability:.2f}. "
                return judgement.model_copy(
                    update={
                        "verdict": "fully_stated",
                        "supports": supports,
                        "reason": (note + judgement.reason)[:600],
                    }
                )
        return judgement


class _ContextualFollowUp:
    def __init__(self, follow_up: ModelFollowUp, store: EvidenceStore):
        self._follow_up, self._store = follow_up, store

    def _one(self, passage: EvidenceUnit, with_neighbours: bool = True) -> EvidenceUnit:
        return attach([passage], self._store, FOLLOW_UP_CONTEXT_CHARS, with_neighbours)[0]

    def speaks(self, passage: EvidenceUnit, timeout_s: float):
        return self._follow_up.speaks(self._one(passage), timeout_s)

    def topic(self, passage: EvidenceUnit, around: list[EvidenceUnit], timeout_s: float):
        # The sentences around it are already shown; only the header and note are added.
        return self._follow_up.topic(self._one(passage, False), around, timeout_s)

    def disagrees(self, sentence: str, other: EvidenceUnit, topic: str, timeout_s: float):
        return self._follow_up.disagrees(sentence, self._one(other), topic, timeout_s)

    def __getattr__(self, name: str):
        return getattr(self._follow_up, name)  # connects: no passage


class Sight(NamedTuple):
    source_id: str
    look: Look | None  # None if the image couldn't be compared


class _Earlier(BaseModel):
    """What was already found about one text in this run."""

    shown: set[str] = set()
    supports: set[str] = set()
    contradicts: dict[str, Finding] = {}
    experience: bool = False
    looks: dict[str, Look] = {}  # by source


class Verifier:
    """Checks sentences for one run. The agent loop and the final check share its results.

    Asking again can't turn a flag into a pass: the same text with the same citations gets the
    same answer, and with other citations only passages not judged before can add support.
    """

    def __init__(
        self,
        store: EvidenceStore,
        judge: Judge,
        clock: Callable[[], float] = time.monotonic,
        second: "IndependentVerifier | None" = None,
        decompose: bool | None = None,
        embedder: "embed.Embedder | None" = None,
    ):
        self._store = store
        context = getattr(store, "context", None)
        self._judge = _Contextual(judge, store) if context and context.active else judge
        mode = second.settings.mode if second is not None else verifier_settings_from_env().mode
        self._decompose = decompose_from_env() if decompose is None else decompose  # D-037
        # Loaded on first use only; decomposition also needs it, to validate a proposal.
        self._second = (second or shared_verifier()) if mode != "qwen" or self._decompose else None
        if mode != "qwen":  # D-036
            self._judge = _SecondOpinion(self._judge, self._second, mode)
        judge = self._judge
        self._clock = clock
        self._known: dict[tuple, SentenceCheck] = {}
        self._answered: dict[tuple, object] = {}  # model answers by question (D-048)
        self._runs: set[str] | None = None  # words of the passages run together
        self._earlier: dict[str, _Earlier] = {}
        self._follow_up: ModelFollowUp | None = getattr(judge, "follow_up", None)
        self._orders: dict[str, bool] = {}  # passages, and whether they tell a writer what to say
        self._topics: dict[str, str] = {}
        self._connected: dict[tuple[str, str, str], bool] = {}
        self._embedder = embedder
        self._graph: tuple[list, str, dict[str, str]] | None = None

    def check(
        self,
        sentence: Sentence,
        retrieved: Collection[str],
        timeout_s: float,
        against: Collection[str] = (),
        before: Sequence[str] = (),
    ) -> SentenceCheck | None:
        """Return None if there is no time, or the model gave no usable answer.

        `against` names passages that contradicted an earlier wording. They are always shown.
        `before` is the draft up to this sentence, because it decides what a reader takes "it" or
        "the first weekend" to mean.

        The model's raw answers go with the check, for its private record only (D-043).

        Emojis are decoration and never reach a check (D-044): the sentence and the text before
        it are compared without them, so a draft's emoji preference can't change what is
        checked or how. Text without an emoji is passed on exactly as it is.
        """
        plain = for_checking(sentence.text)
        if not plain.strip():
            return SentenceCheck(
                status="not_checked", reasons=["Only emojis: decoration, no statement."]
            )
        if plain != sentence.text:
            sentence = sentence.model_copy(update={"text": plain})
        before = [for_checking(text) for text in before]
        with recording_answers() as answers:
            check = self._check_once(sentence, retrieved, timeout_s, against, before)
        if check is None or not answers:
            return check
        recorded = check.model_copy()  # a remembered check is shared; its copy gets the answers
        recorded._answers = answers
        return recorded

    def _check_once(
        self,
        sentence: Sentence,
        retrieved: Collection[str],
        timeout_s: float,
        against: Collection[str],
        before: Sequence[str],
    ) -> SentenceCheck | None:
        if is_hashtag_line(sentence.text):
            return self._check_hashtags(sentence.text)
        started = self._clock()
        if self._decompose and dc.eligible(sentence.text):
            check = self._check_parts(sentence, retrieved, started + timeout_s, against, before)
        else:
            check = self._check_alone(sentence, retrieved, timeout_s, against)
        # The fact graph and alignment (D-046) are code and cheap. When they flag a supported
        # sentence, the follow-up questions, which can't clear a flag, are skipped (D-048).
        found = self._aligned(sentence, self._against_facts(sentence, check, before), retrieved)
        if found is not check or check is None or check.status != "supported":
            return found
        if not self._follow_up:
            return check
        after = self._check_context(sentence.text, before, check, started + timeout_s)
        if after is not check and after is not None and after.status == "supported":
            return self._aligned(sentence, self._against_facts(sentence, after, before), retrieved)
        return after

    def _against_facts(
        self, sentence: Sentence, check: SentenceCheck | None, before: Sequence[str]
    ) -> SentenceCheck | None:
        """Flag a supported sentence that the fact graph finds one-sided or out of its context
        (D-046)."""
        facts = getattr(self._store, "facts", None)
        if check is None or not facts or check.status != "supported":
            return check
        embedder = self._embedder or embed.shared()
        if self._graph is None:
            titles = {s.id: s.title for s in self._store.list_sources()}
            self._graph = (
                fact_graph.disagreements(facts, embedder),
                fact_graph.main_occasion(facts, embedder),
                titles,
            )
        found_d, main, titles = self._graph
        found = fact_graph.check(sentence.text, before, facts, found_d, main, embedder, titles)
        if found is None:
            return check
        units = self._store.units
        against = [
            Quote(evidence_id=f.evidence_id, quote=units[f.evidence_id].text)
            for f in found.against
            if f.evidence_id in units
        ]
        if found.cause == "sources_disagree":
            update = {"status": "conflicting", "conflicting": check.conflicting + against}
        else:
            personal = is_first_person(sentence.text)
            update = {"status": "needs_confirmation" if personal else "unsupported"}
        return check.model_copy(update=update | {"cause": found.cause, "reasons": [found.reason]})

    def _aligned(
        self, sentence: Sentence, check: SentenceCheck | None, retrieved: Collection[str]
    ) -> SentenceCheck | None:
        """Compare the sentence word by word with its passages (D-046). Only a supported sentence
        or an opinion can get a flag here, and nothing is ever cleared.

        The passages are the supporting ones and those the sentence cites; an opinion with
        neither is compared with the best matches of a search. Questions and hashtag lines
        state nothing and are left alone."""
        if check is None or not check.checked or check.status not in ("supported", "not_checked"):
            return check
        text = sentence.text
        if check.status == "not_checked" and check.cause != "opinion":
            return check  # only emojis
        if is_hashtag_line(text) or text.rstrip().endswith("?"):
            return check
        units = self._store.units
        ids = [q.evidence_id for q in check.supporting]
        ids += [i for i in sentence.evidence_ids if i in units and i in retrieved]
        if not ids and check.status == "not_checked":
            ids = [u.id for u in self._store.search(text, limit=4)]
        ids = [i for i in dict.fromkeys(ids) if i in units and not is_instruction(units[i].text)]
        if not ids:
            return check
        titles = list(dict.fromkeys(self._store.sources[units[i].source_id].title for i in ids))
        embedder = self._embedder or embed.shared()
        sources = {units[i].source_id for i in ids}
        context = [
            u.text
            for u in units.values()
            if u.source_id in sources and u.id not in ids and not is_instruction(u.text)
        ]
        found = align.review(
            text,
            [units[i].text for i in ids],
            embedder,
            titles=titles,
            context=context,
            stated=check.status == "supported",
        )
        if found is None:
            return check
        return check.model_copy(
            update={"status": "unsupported", "cause": found.cause, "reasons": found.reasons}
        )

    def _check_parts(
        self,
        sentence: Sentence,
        retrieved: Collection[str],
        deadline: float,
        against: Collection[str],
        before: Sequence[str],
    ) -> SentenceCheck | None:
        """Check a sentence that seems to state several facts fact by fact (D-037).

        Each validated claim goes through the whole check of `_check_alone`. The sentence gets the
        worst status of its claims, and the code checks of `decide` run again on the original
        sentence with the claims' evidence, so they keep the last word. Whenever the proposal is
        discarded, or a claim can't be checked, the sentence is checked whole, as before.
        """
        started = self._clock()
        previous = before[-1] if before else ""
        found = self._decomposition(sentence.text, previous, deadline)
        note = Decomposition(
            outcome="fallback",
            reason=found.reason,
            proposed=found.proposed,
            referent=found.referent,
            scores=list(found.scores),
            seconds=round(self._clock() - started, 3),
        )
        if found.claims:
            parts: list[SentenceCheck] = []
            for claim in found.claims:
                part = sentence.model_copy(update={"text": claim})
                checked = self._check_alone(part, retrieved, deadline - self._clock(), against)
                if checked is None:
                    note.reason = "claim_unchecked: a claim got no usable answer in time"
                    break
                parts.append(checked)
            units = self._store.units
            if len(parts) == len(found.claims):
                if any(
                    units[q.evidence_id].kind == "ai_description"
                    for p in parts
                    for q in p.supporting
                ):
                    # The image comparison works on whole sentences, so the sentence is
                    # checked whole.
                    note.reason = "image_evidence: a claim rests on an image description"
                else:
                    return self._combine(sentence, retrieved, found, parts, note, started)
        whole = self._check_alone(sentence, retrieved, deadline - self._clock(), against)
        return None if whole is None else whole.model_copy(update={"decomposition": note})

    def _decomposition(self, text: str, previous: str, deadline: float) -> dc.Outcome:
        """A validated proposal, from the cache if the same question was answered before."""
        propose = getattr(self._judge, "decompose", None)
        if propose is None or self._second is None:
            return dc.Outcome(reason="unavailable: nothing can propose or validate claims")
        verifier_id = f"{independent.MODEL_ID}|{independent.THRESHOLD}"
        key = dc.cache_key(text, previous, getattr(self._judge, "model_id", ""), verifier_id)
        if (known := dc.remembered(key)) is not None:
            return known
        return dc.remember(key, self._propose(text, previous, propose, deadline))

    def _propose(self, text: str, previous: str, propose, deadline: float) -> dc.Outcome:
        split = self._ask(partial(propose, text, previous), deadline)
        if split is None:
            return dc.Outcome(reason="model_failed: no valid answer (format, error or time)")
        claims = [" ".join(c.split()) for c in split.claims if c.strip()]
        referent = " ".join(split.referent.split())
        seen = {"proposed": len(claims), "referent": referent}
        if split.ambiguous:
            return dc.Outcome(reason="ambiguous_pronoun: the model found it unclear", **seen)
        if not split.separable or len(claims) < dc.MIN_CLAIMS:
            return dc.Outcome(reason="kept_whole: the model found one fact", **seen)
        if problem := dc.referent_problem(previous, referent, text):
            return dc.Outcome(reason=f"ambiguous_pronoun: {problem}", **seen)
        if problem := dc.grounding_problem(text, claims, referent):
            return dc.Outcome(reason=f"grounding: {problem}", **seen)
        # The sentence must entail each claim, and the claims together the sentence.
        evidence = f"{previous} {text}" if referent else text
        scores: list[float] = []
        questions = [(c, "sentence", evidence, "semantic_claim") for c in claims]
        questions.append((text, "claims", " ".join(claims), "semantic_whole"))
        for claim, name, shown, kind in questions:
            opinion = self._second.score(claim, [(name, shown)], deadline - self._clock())
            if opinion.probability is None:
                return dc.Outcome(
                    reason=f"no_opinion: {opinion.reason}", scores=tuple(scores), **seen
                )
            scores.append(round(opinion.probability, 4))
            if not opinion.supported:
                what = (
                    f'"{claim}" from the sentence'
                    if kind == "semantic_claim"
                    else ("the sentence from the claims")
                )
                return dc.Outcome(
                    reason=f"{kind}: no entailment of {what} ({opinion.probability:.2f})",
                    scores=tuple(scores),
                    **seen,
                )
        return dc.Outcome(claims=tuple(claims), scores=tuple(scores), **seen)

    def _combine(
        self,
        sentence: Sentence,
        retrieved: Collection[str],
        found: dc.Outcome,
        parts: list[SentenceCheck],
        note: Decomposition,
        started: float,
    ) -> SentenceCheck:
        """The worst status of the claims, then the code checks on the whole sentence."""
        supporting = list(
            {(q.evidence_id, q.quote): q for p in parts for q in p.supporting}.values()
        )
        conflicting = list(
            {(q.evidence_id, q.quote): q for p in parts for q in p.conflicting}.values()
        )
        worst = min((p.status for p in parts), key=SEVERITY.index)
        ids = dict.fromkeys(q.evidence_id for q in [*supporting, *conflicting])
        passages = [self._store.units[i] for i in ids]
        fine = worst in ("supported", "not_checked")
        judgement = Judgement(
            reason="Checked fact by fact.",
            claim_type="opinion" if worst == "not_checked" else "fact",
            supports=[Finding(id=q.evidence_id, quote=q.quote) for q in supporting][:8],
            contradicts=[Finding(id=q.evidence_id, quote=q.quote) for q in conflicting][:8],
            verdict="fully_stated"
            if fine
            else "contradicted"
            if worst == "contradicted"
            else "not_mentioned",
        )
        valid = [i for i in sentence.evidence_ids if i in self._store.units and i in retrieved]
        whole = decide(sentence, valid, passages, judgement, self._store)
        status = min(worst, whole.status, key=SEVERITY.index)
        cause = (
            whole.cause
            if whole.status == status
            else next(p.cause for p in parts if p.status == status)
        )
        claims = [
            ClaimCheck(
                text=c,
                status=p.status,
                reasons=p.reasons,
                supporting=p.supporting,
                conflicting=p.conflicting,
            )
            for c, p in zip(found.claims, parts, strict=True)
        ]
        reasons = [
            f'"{c.text}": {" ".join(c.reasons) or c.status}'
            for c in claims
            if c.status not in ("supported", "not_checked")
        ]
        if whole.status not in ("supported", "not_checked"):
            reasons += [r for r in whole.reasons if r not in reasons]
        return whole.model_copy(
            update={
                "status": status,
                "cause": cause,
                "reasons": reasons if status not in ("supported", "not_checked") else [],
                "conflicting": whole.conflicting
                + [q for q in conflicting if q not in whole.conflicting],
                "seconds": round(self._clock() - started, 3),
                "decomposition": note.model_copy(
                    update={"outcome": "decomposed", "reason": "", "claims": claims}
                ),
            }
        )

    def _spelled(self) -> set[str]:
        """Every run of up to six consecutive words of a passage, written as one word."""
        if self._runs is None:
            self._runs = set()
            for unit in self._store.units.values():
                words = re.findall(r"[^\W_]+", unit.text.lower())
                for i in range(len(words)):
                    for j in range(i + 1, min(i + 6, len(words)) + 1):
                        self._runs.add("".join(words[i:j]))
        return self._runs

    def _check_hashtags(self, text: str) -> SentenceCheck:
        """A hashtag makes no statement if its words are in the sources. Others, such as
        #Winners, may say what no source does, so the author has to keep them knowingly."""
        known = {w for u in self._store.units.values() for w in re.findall(r"\w+", u.text.lower())}
        # "#GenAI" is a source word as it stands, not "gen" and "ai"; #GenAIHandsOnWorkshop
        # spells out "GenAI Hands-On Workshop" of one passage (D-047).
        strange = [
            f"#{t}"
            for t in hashtags(text)
            if not (set(hashtag_words(t)) <= known or t.lower() in self._spelled())
        ]
        if strange:
            return SentenceCheck(
                status="needs_confirmation",
                cause="hashtag",
                reasons=[
                    f"{', '.join(strange)} isn't made of words from your sources. Keep it only "
                    "if it is true."
                ],
            )
        return SentenceCheck(
            status="not_checked", reasons=["Hashtags made of your sources' words."]
        )

    def _check_alone(
        self,
        sentence: Sentence,
        retrieved: Collection[str],
        timeout_s: float,
        against: Collection[str],
    ) -> SentenceCheck | None:
        valid = [i for i in sentence.evidence_ids if i in self._store.units and i in retrieved]
        key = (sentence.text, sentence.kind, tuple(sentence.evidence_ids), tuple(valid))
        if key not in self._known:
            started = self._clock()
            earlier = self._earlier.setdefault(normalise(sentence.text), _Earlier())
            always = list(dict.fromkeys([*valid, *against, *earlier.contradicts]))
            passages = find_passages(sentence.text, always, self._store)
            deadline = started + timeout_s
            found = self._judge_passages(sentence.text, passages, deadline)
            if found is None:
                return None
            passages, judgement = found
            if judgement.verdict == "not_mentioned" and not judgement.contradicts:
                closer = self._judge_closely(sentence.text, valid, deadline)
                if closer is None:
                    return None
                near, answer = closer
                if near:
                    known = {p.id for p in passages}
                    passages = passages + [p for p in near if p.id not in known]
                    judgement = answer
            judgement = _keep_earlier(earlier, judgement, passages)
            sight = self._look_at_image(sentence, valid, passages, judgement, earlier, deadline)
            check = decide(sentence, valid, passages, judgement, self._store, sight)
            # A sentence that alignment flags gets no rival-source questions (D-048).
            flagged = self._aligned(sentence, check, retrieved) is not check
            if check.status == "supported" and not sight and self._follow_up and not flagged:
                check = self._compare_sources(sentence.text, check, deadline)
                if check is None:
                    return None
            for q in check.conflicting:  # some are found by code, after the model's answer
                earlier.contradicts.setdefault(
                    q.evidence_id, Finding(id=q.evidence_id, quote=q.quote)
                )
            check.seconds = round(self._clock() - started, 3)
            self._known[key] = check
        return self._known[key]

    def _judge_passages(
        self, text: str, passages: list[EvidenceUnit], deadline: float
    ) -> tuple[list[EvidenceUnit], Judgement] | None:
        """The passages that were used and the model's answer.

        If it quotes a passage that only tells a writer what to say, it has to answer again
        without that passage.
        """
        while True:
            passages = [p for p in passages if not self._orders.get(p.id)]
            key = ("judge", text, tuple(p.id for p in passages))
            judgement = self._asked(key, partial(self._judge, text, passages), deadline)
            if judgement is None:
                return None
            if judgement.verdict == "not_mentioned" and (unseen := self._unseen(passages)):
                # The search needs shared words. A small selection can simply be read in full.
                passages = passages + unseen
                key = ("judge", text, tuple(p.id for p in unseen))
                judgement = self._asked(key, partial(self._judge, text, unseen), deadline)
                if judgement is None:
                    return None
            else:
                judgement = self._look_again(text, passages, judgement, deadline)
            if not self._follow_up:
                return passages, _without_orders(judgement)
            shown = {p.id: p for p in passages}
            quoted = _real_quotes([*judgement.supports, *judgement.contradicts], shown)
            for unit in (shown[q.evidence_id] for q in quoted):
                if unit.kind == "ai_description" or unit.id in self._orders:
                    continue
                # "We meet at 9:30. Do not claim…" is asked about without its instruction, so
                # that the time stays evidence.
                stated = unit.model_copy(update={"text": without_instructions(unit.text)})
                answer = self._ask(partial(self._follow_up.speaks, stated), deadline)
                if answer is None:
                    return None
                self._orders[unit.id] = answer.kind == "orders_text"
            if not any(self._orders.get(q.evidence_id) for q in quoted):
                return passages, _without_orders(judgement)

    def _judge_closely(
        self, text: str, cited: list[str], deadline: float
    ) -> tuple[list[EvidenceUnit], Judgement | None] | None:
        """Ask again with the cited passages and their neighbours alone.

        Among a dozen passages the model sometimes overlooks even one that has the same words. It
        decides again here; only what it has to read is less. Without citations, as after an
        edit by the author, a passage with nearly the same words is taken instead.
        """
        units = self._store.units
        near = [i for i in cited if units[i].kind != "ai_description" and not self._orders.get(i)]
        near = near or [
            u.id
            for u in units.values()
            if u.kind != "ai_description" and not self._orders.get(u.id) and repeats(text, u.text)
        ]
        if not near:
            return [], None
        return self._judge_passages(text, find_passages("", near[:4], self._store), deadline)

    def _compare_sources(
        self, text: str, check: SentenceCheck, deadline: float
    ) -> SentenceCheck | None:
        """Look for a passage that gives another answer than the ones that support the sentence."""
        supporting = [q.evidence_id for q in check.supporting]
        for unit in rival_passages(text, supporting, self._store):
            if self._orders.get(unit.id):
                continue
            disputes = self._disputes(text, unit, "", deadline)
            if disputes:
                # "It lasted four hours" may be about another evening than the sentence. Unless the
                # sentence names the same occasion, the passage must still disagree when the model
                # is told what it is about.
                topic = self._topic(unit, deadline)
                if topic is None:
                    return None
                if not shares_topic(text, topic, unit.text):
                    disputes = self._disputes(text, unit, topic, deadline)
            if disputes is None:
                return None
            if disputes:
                check.conflicting.append(Quote(evidence_id=unit.id, quote=unit.text))
                check.status, check.cause = "conflicting", "sources_disagree"
                check.reasons = ["The sources disagree about this."]
                break
        return check

    def _disputes(self, text: str, unit: EvidenceUnit, topic: str, deadline: float) -> bool | None:
        ask = partial(self._follow_up.disagrees, text, unit, topic)
        answer = self._asked(("disagrees", text, unit.id, topic), ask, deadline)
        if answer is None:
            return None
        if answer.same_subject == "yes" and answer.both_true == "no":
            return True
        # The model sometimes sees that both count the same thing and accepts both counts, or
        # names the disputed figure itself as the difference.
        return only_figures(answer.difference) and other_figure(text, unit.text)

    def _topic(self, unit: EvidenceUnit, deadline: float) -> str | None:
        """What a passage is about, asked once per run."""
        if unit.id not in self._topics:
            around = _around(unit, self._store)
            answer = self._ask(partial(self._follow_up.topic, unit, around), deadline)
            if answer is None:
                return None
            self._topics[unit.id] = answer.topic.strip(" .") or unit.text
        return self._topics[unit.id]

    def _check_context(
        self, text: str, before: Sequence[str], check: SentenceCheck, deadline: float
    ) -> SentenceCheck | None:
        """Flag a sentence that a reader will connect with something else than its source does."""
        started = self._clock()
        earlier = " ".join(before[-3:])
        for quote in check.supporting:
            unit = self._store.units[quote.evidence_id]
            if unit.kind == "ai_description":
                continue
            topic = self._topic(unit, deadline)
            if topic is None:
                return None
            if names_topic(f"{earlier} {text}", topic, unit.text) or about_another(
                topic, unit.text
            ):
                continue
            key = (text, earlier, unit.id)
            if key not in self._connected:
                # Asked with the topic, then with the text around the passage. The topic can be
                # wrong, so both answers must be "other".
                near = [u for u in _around(unit, self._store) if u.position <= unit.position]
                labelled = f"{unit.text} (This is about {topic}.)"
                same = False
                for source in (labelled, " ".join(u.text for u in near)):
                    ask = partial(self._follow_up.connects, text, earlier, source)
                    answer = self._ask(ask, deadline)
                    if answer is None:
                        return None
                    if same := answer.same == "same":
                        break
                self._connected[key] = same
            if not self._connected[key]:
                personal = is_first_person(text)
                return check.model_copy(
                    update={
                        "status": "needs_confirmation" if personal else "unsupported",
                        "cause": "context",
                        "reasons": [
                            f"A reader will connect this with something else. In the source it is "
                            f"about {topic}."
                        ],
                        "seconds": round(check.seconds + self._clock() - started, 3),
                    }
                )
        return check

    def _unseen(self, passages: list[EvidenceUnit], limit: int = 24) -> list[EvidenceUnit]:
        """All other passages, unless there are too many for one question."""
        shown = {p.id for p in passages}
        rest = [
            u
            for u in self._store.units.values()
            if u.id not in shown and not is_instruction(u.text) and not self._orders.get(u.id)
        ]
        return rest if len(rest) <= limit else []

    def _look_again(
        self, text: str, passages: list[EvidenceUnit], judgement: Judgement, deadline: float
    ) -> Judgement:
        """Compare the sentence with the quoted passages only, where the first answer is doubtful.

        That is when the judge calls the sentence stronger than its support and code finds no
        missing limit, which is often just other wording. It is also when the judge accepts the
        sentence although a limit is missing. A sentence with a contradiction or without support
        is never compared again.
        """
        shown = {p.id: p for p in passages}
        quoted = [q.evidence_id for q in _real_quotes(judgement.supports, shown)]
        if not quoted or judgement.contradicts or not hasattr(self._judge, "compare"):
            return judgement
        evidence = [shown[i].text for i in quoted]
        limit = lost_limit(text, evidence + _remarks_after(quoted, self._store))
        if judgement.verdict == "goes_beyond":
            if limit:
                return judgement
        elif not judgement.complete or not limit:
            return judgement
        # Asked twice, with and without the neighbouring passages, because the model is easily
        # persuaded. Both answers must be "same".
        titles = {s.id: s.title for s in self._store.list_sources()}
        reason = f'The source limits this: "{limit}".' if limit else judgement.reason
        same = True
        for near in ([shown[i] for i in quoted], find_passages("", quoted, self._store)):
            answer = self._ask(partial(self._judge.compare, text, near, titles), deadline)
            if answer is None or answer.kind != "same":
                same = False
                reason = answer.difference if answer else reason
                break
        if same == judgement.complete:
            return judgement
        return judgement.model_copy(
            update={
                "verdict": "fully_stated" if same else "goes_beyond",
                "reason": judgement.reason if same else reason,
            }
        )

    def _look_at_image(
        self,
        sentence: Sentence,
        cited: list[str],
        passages: list[EvidenceUnit],
        judgement: Judgement,
        earlier: _Earlier,
        deadline: float,
    ) -> Sight | None:
        """Compare a sentence about what can be seen with the original image.

        The notes about an image are only an AI's summary, so they don't decide this. Text
        written in an image is judged like any other text, and a picture can't back "I" or "we".
        """
        if not hasattr(self._judge, "look") or is_first_person(sentence.text):
            return None
        units = self._store.units
        shown = {p.id: p for p in passages}
        quotes = _real_quotes([*judgement.supports, *judgement.contradicts], shown)
        if any(units[q.evidence_id].kind != "ai_description" for q in quotes):
            return None
        if quotes:
            source_id = units[quotes[0].evidence_id].source_id
        else:
            # The notes leave things out, so finding nothing in them isn't an answer.
            images = [s.id for s in self._store.list_sources() if s.kind == "image"]
            images = [i for i in images if i in {units[c].source_id for c in cited}] or images
            if len(images) != 1:
                return None
            source_id = images[0]
            texts = any(u.kind == "visible_text" for u in self._store.source_units(source_id))
            about = mentions_picture(sentence.text)
            if not about and (texts or not any(units[c].source_id == source_id for c in cited)):
                return None
        if source_id not in earlier.looks:
            picture = self._store.picture(source_id)
            if picture is None:
                return Sight(source_id, None)
            look = self._ask(partial(self._judge.look, sentence.text, picture), deadline)
            if look is None:
                return Sight(source_id, None)
            earlier.looks[source_id] = look
        return Sight(source_id, earlier.looks[source_id])

    def _asked[T](self, key: tuple, question: Callable[[float], T], deadline: float) -> T | None:
        """`_ask`, remembered for the run. The model is asked with a fixed seed, so the same
        question about the same text has the same answer: a sentence that comes back in a
        rewritten draft with other citations isn't asked about again (D-048)."""
        if key not in self._answered:
            answer = self._ask(question, deadline)
            if answer is None:
                return None
            self._answered[key] = answer
        found = self._answered[key]
        return found.model_copy(deep=True) if isinstance(found, BaseModel) else found  # type: ignore[return-value]

    def _ask[T](self, question: Callable[[float], T], deadline: float) -> T | None:
        """Try twice, as long as there is time."""
        for _ in range(2):
            if (time_left := deadline - self._clock()) <= 0:
                return None
            try:
                return question(time_left)
            except ModelTimeout:
                return None
            except ModelError:
                continue
        return None


def _keep_earlier(
    earlier: _Earlier, judgement: Judgement, passages: list[EvidenceUnit]
) -> Judgement:
    """Combine a new answer about a text with the earlier ones, keeping whatever is stricter."""
    shown = {p.id: p for p in passages}
    real = {q.evidence_id for q in _real_quotes(judgement.supports, shown)}
    supports = real - (earlier.shown - earlier.supports)
    for quote in _real_quotes(judgement.contradicts, shown):
        finding = Finding(id=quote.evidence_id, quote=quote.quote)
        earlier.contradicts.setdefault(finding.id, finding)
    earlier.shown |= shown.keys()
    # Partial support isn't remembered, or a second opinion could turn it into full support.
    if judgement.complete or earlier.contradicts:
        earlier.supports |= supports
    earlier.experience |= judgement.claim_type == "experience"
    return judgement.model_copy(
        update={
            "claim_type": "experience" if earlier.experience else judgement.claim_type,
            "supports": [f for f in judgement.supports if f.id in supports],
            "contradicts": list(earlier.contradicts.values()),
        }
    )


# From the worst status to the mildest: a decomposed sentence gets its worst claim's status.
SEVERITY: list[CheckStatus] = [
    "contradicted", "conflicting", "unsupported", "needs_confirmation", "supported", "not_checked"
]  # fmt: skip

NOT_CHECKED = SentenceCheck(
    status="unsupported", reasons=["This couldn't be checked."], checked=False, cause="unchecked"
)


def verify_run(
    record: RunRecord,
    verifier: Verifier,
    *,
    max_seconds: float = 180,
    clock: Callable[[], float] = time.monotonic,
) -> None:
    """Make sure every sentence of a finished run's draft has a check, and settle the outcome.

    It has its own time allowance, so a run that used all its time is still checked. A sentence
    that can't be checked is reported as unsupported, never as supported.
    """
    deadline = clock() + max_seconds
    retrieved = set(record.retrieved_evidence_ids)
    texts = [sentence.text for sentence in record.draft]
    record.checks = [
        verifier.check(sentence, retrieved, deadline - clock(), before=texts[:index]) or NOT_CHECKED
        for index, sentence in enumerate(record.draft)
    ]
    flagged = any(c.flagged for c in record.checks)
    starts = (s.starts_paragraph for s in record.draft)
    limits, most = asked_limits(record.objective, record.word_limits)
    length = check_length(texts, limits, record.brief.shape, starts, most)
    record.verification, record.stop_reason = outcome(
        record.checks, flagged, record.stop_reason, length
    )


def find_passages(
    text: str, cited: list[str], store: EvidenceStore, limit: int = 12, total: int = 24
) -> list[EvidenceUnit]:
    """The cited passages, then the best matches from every source in turn.

    Searching each source separately stops a long source from crowding out a short one that
    disagrees with it. The passages next to each of them are added, because a condition or a
    contradiction often stands beside the sentence that has the matching words. A passage that only
    tells someone what to write is left out, because it isn't evidence of anything.
    """
    found = {i: store.units[i] for i in cited}
    by_source = [store.search(text, source_id, limit=4) for source_id in store.sources]
    in_turn = [u for u in chain.from_iterable(zip_longest(*by_source)) if u]
    for unit in in_turn:
        if len(found) >= limit:
            break
        found.setdefault(unit.id, unit)
    for unit in list(found.values()):
        for step in (-1, 1):
            near = store.units.get(f"{unit.source_id}-{_position(unit.id) + step}")
            if near and len(found) < total:
                found.setdefault(near.id, near)
    return [u for u in found.values() if not is_instruction(u.text)]


def _around(unit: EvidenceUnit, store: EvidenceStore) -> list[EvidenceUnit]:
    """A passage with the three before it and the one after it."""
    position = _position(unit.id)
    near = (store.units.get(f"{unit.source_id}-{n}") for n in range(position - 3, position + 2))
    return [u for u in near if u and not is_instruction(u.text)]


def rival_passages(
    text: str, supporting: Collection[str], store: EvidenceStore, limit: int = 6
) -> list[EvidenceUnit]:
    """Passages that may give another answer than the supporting ones, best first per source.

    Those with another figure for what the sentence counts, or another time of day, come from any
    source that doesn't have the sentence's own figure. A source that supports nothing is also
    compared by its words.
    """
    found: list[EvidenceUnit] = []
    for source_id in store.sources:
        units = store.source_units(source_id)
        backed = " ".join(u.text for u in units if u.id in supporting)
        figures, others = [], []
        for u in units:
            if u.id in supporting or u.kind == "ai_description" or is_instruction(u.text):
                continue
            shared = shared_words(text, u.text)
            if other_figure(text, u.text, backed, loose=True):
                figures.append((shared, u))
            elif shared and not backed:
                others.append((shared, u))
        figures.sort(key=lambda pair: -pair[0])
        others.sort(key=lambda pair: -pair[0])
        found += [u for _, u in [*figures[:limit], *others[: max(0, 3 - len(figures))]]]
    return found


def _remarks_after(evidence_ids: list[str], store: EvidenceStore) -> list[str]:
    """Sentences right after these that comment on them, such as "This doesn't prove it"."""
    after = (
        store.units.get(f"{store.units[i].source_id}-{_position(i) + 1}") for i in evidence_ids
    )
    return [u.text for u in after if u and is_remark(u.text)]


def _position(evidence_id: str) -> int:
    return int(evidence_id.rsplit("-", 1)[1])


def decide(
    sentence: Sentence,
    valid_citations: list[str],
    passages: list[EvidenceUnit],
    judgement: Judgement,
    store: EvidenceStore,
    sight: Sight | None = None,
) -> SentenceCheck:
    """Turn the model's answer into a status. Every rule here can only make it stricter."""
    shown = {p.id: p for p in passages}
    conflicting = _real_quotes(judgement.contradicts, shown)
    against = {q.evidence_id for q in conflicting}
    # A passage said to do both is treated as disagreeing.
    supporting = [
        q for q in _real_quotes(judgement.supports, shown) if q.evidence_id not in against
    ]

    # "The pilot had 500 users. Not established." mentions a claim without backing it.
    taken_back = []
    if not reports_doubt(sentence.text):
        taken_back = [q for q in supporting if is_taken_back(*_with_next(q.evidence_id, store))]
        supporting = [q for q in supporting if q not in taken_back]
        # The judge also quotes such claims for sentences that don't need them.
        taken_back = [
            q
            for q in taken_back
            if relies_on(
                sentence.text,
                shown[q.evidence_id].text,
                " ".join(
                    shown[s.evidence_id].text
                    for s in supporting
                    if shown[s.evidence_id].source_id == shown[q.evidence_id].source_id
                ),
            )
        ]
    if taken_back:
        denials = _denials(taken_back, store)
        mentioned = [*taken_back, *(d for d in denials if d not in taken_back)]
        ids = {q.evidence_id for q in mentioned}
        supporting = [q for q in supporting if q.evidence_id not in ids]
        # Saying that something isn't shown doesn't state the opposite.
        conflicting = [
            q
            for q in conflicting
            if q.evidence_id not in ids
            and not denies_proof(store.units[q.evidence_id].text)
            and not is_taken_back(*_with_next(q.evidence_id, store))
        ]
        sources = {store.units[q.evidence_id].source_id for q in taken_back}
        if any(store.units[q.evidence_id].source_id not in sources for q in supporting):
            conflicting += [d for d in denials if d not in conflicting]

    # "50-60 minutes" doesn't say 50 minutes.
    ranges = {
        q.evidence_id: found
        for q in supporting
        if (found := one_end(sentence.text, shown[q.evidence_id].text))
    }
    ranged = [q for q in supporting if q.evidence_id in ranges]
    supporting = [q for q in supporting if q.evidence_id not in ranges]
    # "It fell to 50 minutes. A later note suggests 60." disputes the first figure.
    for quote in supporting:
        own, after = _with_next(quote.evidence_id, store)
        if reports_other_figure(sentence.text, own, after):
            found = _next(quote.evidence_id, store)
            if found and found.id not in {q.evidence_id for q in conflicting}:
                conflicting.append(Quote(evidence_id=found.id, quote=found.text))

    if judgement.verdict == "contradicted" and not conflicting:
        # The model quoted the passage that says otherwise, but in the wrong list.
        conflicting, supporting = supporting, []
    for quote in list(supporting):
        if _other_amount(sentence.text, quote.evidence_id, shown, store, judgement.complete):
            supporting.remove(quote)
            conflicting.append(quote)

    first_person = is_first_person(sentence.text)
    counted = numbers(sentence.text)
    quoted = quotations(sentence.text)

    def result(status: CheckStatus, *reasons: str, cause: str = "") -> SentenceCheck:
        invalid = [i for i in sentence.evidence_ids if i not in valid_citations]
        if invalid:
            reasons += (f"The draft cites passages that weren't retrieved: {', '.join(invalid)}.",)
            if status in ("supported", "not_checked"):
                status, cause = "unsupported", "citation"
            elif cause in WORDING:
                cause = "citation"  # then not a matter of wording alone (D-039)
        ids = [q.evidence_id for q in supporting]
        return SentenceCheck(
            status=status,
            cause="" if status == "supported" else cause,
            reasons=list(reasons),
            supporting=supporting,
            conflicting=conflicting,
            uncited=[i for i in ids if i not in sentence.evidence_ids],
        )

    if sight:
        notes = _notes_about(sight.source_id, judgement, sentence, store)
        status, reason = _decide_by_image(sentence.text, sight, notes, store)
        supporting, conflicting = ([], notes) if status == "contradicted" else (notes, [])
        return result(status, *([reason] if reason else []), cause="image")

    if taken_back and not conflicting:
        supporting = mentioned + supporting  # shown to the author as the passages behind the flag
        status = "needs_confirmation" if first_person else "unsupported"
        return result(
            status,
            f'A source mentions this but doesn\'t back it: it says "{denials[0].quote}"',
            cause="not_backed",
        )
    if conflicting:
        if supporting:
            return result("conflicting", _DISAGREE, cause="sources_disagree")
        return result("contradicted", "A source says otherwise.", cause="contradiction")
    if judgement.verdict == "sources_disagree" and supporting:
        return result("conflicting", _DISAGREE, cause="sources_disagree")

    # Skipping the check takes agreement: the agent and the model both call it an opinion or
    # similar, and code finds nothing that needs evidence.
    if (
        judgement.claim_type in ("opinion", "other")
        and sentence.kind in ("opinion", "other")
        and not (first_person or counted or quoted)
    ):
        return result("not_checked", "An opinion, question or call to action.", cause="opinion")

    if ranged and not supporting:
        status = "needs_confirmation" if first_person else "unsupported"
        limits = ranges[ranged[0].evidence_id]
        supporting = ranged
        return result(status, f'The source gives a range: "{limits}".', cause="range")
    if not supporting:
        if first_person:
            return result(
                "needs_confirmation",
                "No source of yours supports this personal claim.",
                cause="no_support",
            )
        return result("unsupported", "No passage supports this.", cause="no_support")

    if not judgement.complete:
        status = "needs_confirmation" if first_person else "unsupported"
        reason = f"The sources don't fully say this. {judgement.reason}".strip()
        return result(status, reason, cause="partial")

    usable = supporting
    if first_person:
        usable = [q for q in supporting if _ownership(q, store) == "mine"]
        if not usable:
            return result(
                "needs_confirmation", "Only someone else's source supports this.", cause="not_yours"
            )
    if all(shown[q.evidence_id].kind == "ai_description" for q in usable):
        return result(
            "needs_confirmation",
            "Only an AI description of an image supports this.",
            cause="image_note",
        )
    if any(shown[q.evidence_id].kind == "ai_description" for q in usable):
        written = [
            shown[q.evidence_id].text
            for q in usable
            if shown[q.evidence_id].kind != "ai_description"
        ]
        if word := inferred_from_looks(sentence.text, " ".join(written)):
            return result("unsupported", _CANNOT_SHOW.format(word), cause="looks")

    if first_person and (seen := _only_in_picture(sentence.text, usable, shown)):
        return result(
            "needs_confirmation",
            f'Only the image shows "{seen}", and it can\'t show that this is about you.',
            cause="only_in_picture",
        )

    if doubt := lost_doubt(sentence.text, [shown[q.evidence_id].text for q in usable]):
        return result(
            "unsupported", f'The source is less certain: it says "{doubt}".', cause="doubt"
        )
    quotes = [shown[q.evidence_id].text for q in usable]
    if few := more_than_said(sentence.text, quotes):
        return result(
            "unsupported", f'The source says "{few}", not as many.', cause="more_than_said"
        )
    # A group named in an uncited passage with the sentence's own figure isn't a swap.
    with_figure = [u.text for u in shown.values() if numbers(u.text) & numbers(sentence.text)]
    if (swapped := other_people(sentence.text, quotes)) and other_people(
        sentence.text, quotes + with_figure
    ):
        reason = f'The source says "{swapped[1]}", not "{swapped[0]}".'
        return result("unsupported", reason, cause="other_people")
    if link := added_link(sentence.text, quotes):
        reason = f'The source doesn\'t make this link: "{link}".'
        return result("unsupported", reason, cause="added_link")

    quoted_sources = {shown[q.evidence_id].source_id for q in usable}
    titles = " ".join(store.sources[i].title for i in quoted_sources)
    if name := wrong_speaker(sentence.text, [shown[q.evidence_id].text for q in usable], titles):
        reason = f'The source says this as "I" and doesn\'t name {name}.'
        return result("unsupported", reason, cause="wrong_speaker")

    texts = [shown[q.evidence_id].text for q in usable]
    if unknown := denies_what_is_unknown(sentence.text, texts):
        reason = f'The source leaves this open: it says "{unknown}".'
        return result("unsupported", reason, cause="denies_unknown")
    if thing := other_thing_alone(sentence.text, texts):
        reason = f'The source says "alone" about something else: "{thing}".'
        return result("unsupported", reason, cause="other_thing_alone")
    evidence = " ".join(texts)
    if rate := added_rate(sentence.text, evidence):
        return result("unsupported", f'The sources don\'t say "{rate}".', cause="added_rate")
    stated = numbers(evidence)
    if first_person:
        # "We weighed 212, though their report says 178" may take the 178 from their report.
        theirs = " ".join(shown[q.evidence_id].text for q in supporting if q not in usable)
        stated |= reported_figures(sentence.text) & numbers(theirs)
    missing = {
        n
        for n in counted - stated
        if not _counted_before(n, sentence.text, [q.evidence_id for q in usable], store)
        and not any(rounds(sentence.text, n, exact) for exact in stated)
        and not same_amount(sentence.text, n, evidence)
    }
    # The judge quotes some passages, not all: "three-hour session" may rest on "The session
    # lasted three hours", cited but not quoted. A number is in the evidence if a passage of a
    # cited or supporting source that was retrieved for this check gives it for the same thing
    # (D-046).
    missing = {
        n
        for n in missing
        if not _given_nearby(n, sentence.text, usable, valid_citations, shown, store)
    }
    if missing := sorted(missing):
        return result("unsupported", f"Not in the evidence: {', '.join(missing)}.", cause="number")
    if missing := [q for q in quoted if comparable(q) not in comparable(evidence)]:
        reason = f"Not a quotation from the evidence: {missing[0]!r}."
        return result("unsupported", reason, cause="quotation")
    if claims_a_feeling(sentence.text) and (added := feelings(sentence.text) - feelings(evidence)):
        # The facts can be right and the feeling still made up: "I'm embarrassed the Wi-Fi died."
        word = next(w for w in _words(sentence.text) if w.lower()[:7] in added)
        status = "needs_confirmation" if first_person else "unsupported"
        return result(status, f'The sources don\'t say anyone felt "{word}".', cause="feeling")
    return result("supported")


def _words(text: str) -> list[str]:
    return re.findall(r"[\w'-]+", text)


def _only_in_picture(text: str, usable: list[Quote], shown: dict[str, EvidenceUnit]) -> str | None:
    """What an "I" or "we" sentence takes from a note on an image and from no text.

    A picture doesn't tell who is in it, so "We sat around the table" needs the author's word.
    """
    notes = [shown[q.evidence_id].text for q in usable if _is_note(shown[q.evidence_id])]
    others = [shown[q.evidence_id] for q in usable]
    written = " ".join(u.text for u in others if not _is_note(u))
    return next((found for note in notes if (found := words_only_in(text, note, written))), None)


def _is_note(unit: EvidenceUnit) -> bool:
    return unit.kind == "ai_description"


_CANNOT_SHOW = 'An image alone can\'t show "{}". Describe what can be seen instead.'
_DISAGREE = "The sources disagree about this."


def _notes_about(
    source_id: str, judgement: Judgement, sentence: Sentence, store: EvidenceStore
) -> list[Quote]:
    """Passages that lead the author to the image: those the judge named, those cited, or the
    first note."""
    units = {u.id: u for u in store.source_units(source_id)}
    named = [f.id for f in (*judgement.supports, *judgement.contradicts) if f.id in units]
    cited = [i for i in sentence.evidence_ids if i in units]
    notes = [i for i, u in units.items() if u.kind == "ai_description"]
    ids = list(dict.fromkeys(named or cited or notes[:1] or list(units)[:1]))
    return [Quote(evidence_id=i, quote=units[i].text) for i in ids]


def _decide_by_image(
    text: str, sight: Sight, notes: list[Quote], store: EvidenceStore
) -> tuple[CheckStatus, str]:
    """The model says what it sees. Code refuses what no image can show, and uncounted numbers."""
    units = store.source_units(sight.source_id)
    written = " ".join(u.text for u in units if u.kind == "visible_text")
    if word := inferred_from_looks(text, written):
        return "unsupported", _CANNOT_SHOW.format(word)
    look = sight.look
    if look is None:
        return "needs_confirmation", "This couldn't be compared with the original image."
    if look.verdict == "wrong":
        return "contradicted", f"The image shows something else. {look.seen}"
    if look.verdict == "beyond":
        return "unsupported", f"The image doesn't show all of this. {look.beyond}"
    known = " ".join([look.seen, *(u.text for u in units)])
    # The look counts people and objects. Anything above ten has to be written somewhere.
    large = {n for n in numbers(text) if float(n) > 10}
    if missing := sorted(large - numbers(known)):
        return "unsupported", f"Not seen in the image: {', '.join(missing)}."
    shown = {u.id: u for u in units}
    values = [q.evidence_id for q in notes if q.quote.startswith(VALUE_NOTE)]
    if any(_other_amount(text, i, shown, store, True) for i in values):
        return "contradicted", "A value in the image is different."
    return "supported", ""


def _other_amount(
    text: str,
    evidence_id: str,
    shown: dict[str, EvidenceUnit],
    store: EvidenceStore,
    accepted: bool,
) -> bool:
    """True if the passage gives another number for something that the sentence counts.

    `accepted`: the model took the passage to state the sentence. Otherwise "two years" and "five
    years" may be about different things.
    """
    said = amounts(text)
    whole = shown[evidence_id].text
    passage = amounts(whole)
    for mine in said:
        what = mine.what if accepted else mine.what - TIME_WORDS
        same_thing = [
            a
            for a in passage
            if a.unit == mine.unit and a.what & what and not part_of(mine, a, whole)
        ]
        elsewhere = [a for a in passage if a.number == mine.number]
        if mine.number in {a.number for a in same_thing} or not all(a.named for a in elsewhere):
            continue
        others = {a.number for a in same_thing} - {a.number for a in said}
        others -= earlier_figures(text, shown[evidence_id].text)
        if elsewhere:
            others.discard("1")  # "one company in ten" gives ten, not one
        if others and not any(rounds(text, mine.number, n) for n in others):
            return not _counted_before(mine.number, text, [evidence_id], store)
    return False


def _given_nearby(
    number: str,
    text: str,
    usable: list[Quote],
    cited: list[str],
    shown: dict[str, EvidenceUnit],
    store: EvidenceStore,
) -> bool:
    """True if a retrieved passage of a cited or supporting source gives this number for what
    the sentence counts with it: "three-hour session" and "The session lasted three hours"."""
    sources = {store.units[q.evidence_id].source_id for q in usable}
    sources |= {store.units[i].source_id for i in cited}
    what = {word for a in amounts(text) if a.number == number for word in a.what}
    if not what:
        return False
    nearby = [
        u for u in [*shown.values(), *(store.units[i] for i in cited)] if u.source_id in sources
    ]
    return any(
        a.number == number and a.what & what
        for unit in nearby
        if not is_instruction(unit.text)
        for a in amounts(unit.text)
    )


def _counted_before(number: str, text: str, evidence_ids: list[str], store: EvidenceStore) -> bool:
    """True if the sentence before a supporting passage has this number for the same thing."""
    what = {word for a in amounts(text) if a.number == number for word in a.what}
    for evidence_id in evidence_ids:
        source_id = store.units[evidence_id].source_id
        before = store.units.get(f"{source_id}-{_position(evidence_id) - 1}")
        if before and any(a.number == number and a.what & what for a in amounts(before.text)):
            return True
    return False


def _without_orders(judgement: Judgement) -> Judgement:
    """A quote that only tells a writer what to say supports nothing, whatever else its passage
    says."""
    supports = [f for f in judgement.supports if not is_instruction(f.quote.strip(" \"'"))]
    if len(supports) == len(judgement.supports):
        return judgement
    return judgement.model_copy(update={"supports": supports})


def _real_quotes(findings: list[Finding], shown: dict[str, EvidenceUnit]) -> list[Quote]:
    """Keep only findings whose quoted words really are in the passage they name."""
    kept: dict[str, Quote] = {}
    for finding in findings:
        # Compared without Markdown marks: a judge often drops them when quoting (D-043).
        quote = comparable(finding.quote).strip(" .\"'")
        unit = shown.get(finding.id)
        if not unit or quote not in comparable(unit.text):
            continue
        # A fragment proves nothing, unless the passage itself is that short.
        if len(quote.split()) >= min(3, len(unit.text.split())):
            kept.setdefault(finding.id, Quote(evidence_id=finding.id, quote=finding.quote))
    return list(kept.values())


def _next(evidence_id: str, store: EvidenceStore) -> EvidenceUnit | None:
    source_id = store.units[evidence_id].source_id
    return store.units.get(f"{source_id}-{_position(evidence_id) + 1}")


def _with_next(evidence_id: str, store: EvidenceStore) -> tuple[str, str]:
    """A passage's text and that of the passage after it in the same source."""
    after = _next(evidence_id, store)
    return store.units[evidence_id].text, after.text if after else ""


def _denials(taken_back: list[Quote], store: EvidenceStore) -> list[Quote]:
    """The passages that take these claims back: the next one, or the claim's own."""
    found = []
    for quote in taken_back:
        after = _next(quote.evidence_id, store)
        unit = after if after and takes_back(after.text) else store.units[quote.evidence_id]
        found.append(Quote(evidence_id=unit.id, quote=unit.text))
    return found


def _ownership(quote: Quote, store: EvidenceStore) -> str:
    return store.sources[store.units[quote.evidence_id].source_id].ownership
