"""What a run produces and what it did to get there."""

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, PrivateAttr, computed_field

from groundwork.brief import Brief
from groundwork.config import Limits, Shape, WordLimits
from groundwork.severity import Flag, flag_for
from groundwork.textcheck import count_words, is_first_person, is_hashtag_line, requested_length

StopReason = Literal[
    "completed",
    "completed_with_flags",  # set by verification, never by the agent
    "incomplete",  # the agent finished, but the draft doesn't have the length that was asked for
    "insufficient_evidence",
    "limit_reached",
    "cancelled",
    "failed",
]

# Set only by verification, never by the agent.
VerificationState = Literal[
    "not_run",
    "pending",  # the author changed the draft, and the new text is waiting for its check
    "complete",
    "incomplete",  # some sentences couldn't be checked
]

StepStatus = Literal[
    "ok",
    "invalid",  # no tool call, unknown tool or arguments that don't match the schema
    "refused",  # well-formed, but breaks a rule such as citing unretrieved evidence
    "limit",  # a per-tool limit is used up
    "duplicate",  # identical to an earlier successful call
    "error",  # the tool itself failed
]


class Sentence(BaseModel):
    text: str
    kind: str
    evidence_ids: list[str]
    starts_paragraph: bool = False


class Quote(BaseModel):
    evidence_id: str
    quote: str


CheckStatus = Literal[
    "supported",
    "needs_confirmation",
    "unsupported",
    "contradicted",  # evidence says otherwise, and none supports it
    "conflicting",  # some evidence supports it and some says otherwise
    "not_checked",  # an opinion, question or call to action
]


class ClaimCheck(BaseModel):
    """The check of one fact of a decomposed sentence (D-037), with its own evidence."""

    text: str
    status: CheckStatus
    reasons: list[str] = Field(default_factory=list)
    supporting: list[Quote] = Field(default_factory=list)
    conflicting: list[Quote] = Field(default_factory=list)


class Decomposition(BaseModel):
    """How a sentence that seemed to state several facts was checked (D-037).

    `decomposed`: fact by fact, in `claims`. `fallback`: as a whole, because the proposal was
    discarded; `reason` says why ("kind: detail"). `scores` are the independent verifier's
    support probabilities: each claim from the sentence, then the sentence from all claims.
    `seconds` is the time to propose and validate, without checking the claims."""

    outcome: Literal["decomposed", "fallback"]
    reason: str = ""
    proposed: int = 0
    referent: str = ""
    claims: list[ClaimCheck] = Field(default_factory=list)
    scores: list[float] = Field(default_factory=list)
    seconds: float = 0


class SentenceCheck(BaseModel):
    """What verification found, independently of what the agent claimed."""

    status: CheckStatus
    reasons: list[str] = Field(default_factory=list)
    supporting: list[Quote] = Field(default_factory=list)
    conflicting: list[Quote] = Field(default_factory=list)
    # Passages that support the sentence although the agent didn't cite them.
    uncited: list[str] = Field(default_factory=list)
    seconds: float = 0
    # False if the model gave no usable answer. Such a sentence is never shown as supported.
    checked: bool = True
    # Only when decomposition is on and the sentence seemed to state several facts (D-037).
    decomposition: Decomposition | None = None
    # The check that set the status, one of `severity.CAUSES`; empty when supported (D-039).
    cause: str = ""
    # The model's raw fixed-format answers behind this check (D-043). Private: stored with the
    # check record only, never in an API response, a tool result or a dump of the check.
    _answers: list[dict[str, Any]] = PrivateAttr(default_factory=list)

    @property
    def flagged(self) -> bool:
        return self.status not in ("supported", "not_checked")

    @computed_field
    @property
    def warning(self) -> Flag | None:
        """How the author is shown this check (D-039); None when it isn't flagged."""
        return flag_for(
            self.status, self.cause, self.checked, bool(self.supporting), bool(self.conflicting)
        )


class AuthorDecision(BaseModel):
    """What the author said about one flagged sentence. It is never evidence."""

    sentence_id: int
    sentence_text: str  # the exact wording the author decided on
    decision: Literal["confirmed", "rejected"]
    status: CheckStatus  # what verification had found
    decided_at: datetime
    applies: bool  # False once the sentence changed or the author decided again


class StoredSentence(Sentence):
    """A sentence of a stored draft. `check` is None while an edited text waits for its check."""

    id: int
    check: SentenceCheck | None = None
    decision: AuthorDecision | None = None

    @computed_field
    @property
    def confirmable(self) -> bool:
        """The author can vouch for their own experience, not for facts about the world."""
        if not self.check or not self.check.checked or not self.check.flagged:
            return False
        return self.check.status == "needs_confirmation" or is_first_person(self.text)

    @computed_field
    @property
    def unresolved(self) -> bool:
        """True until sources support the sentence or the author confirmed it.

        A confirmation doesn't settle a sentence that a source contradicts.
        """
        if not self.check:
            return True
        confirmed = self.decision is not None and self.decision.decision == "confirmed"
        disputed = self.check.status in ("contradicted", "conflicting")
        return self.check.flagged and (disputed or not confirmed)


class LengthCheck(WordLimits):
    words: int  # without a line of hashtags
    max_sentences: int | None = None  # the most the objective asked for ("two to three")
    sentences: int = 0  # without a line of hashtags
    status: Literal["within_limits", "too_short", "too_long", "wrong_parts"]
    chars: int = 0
    parts: int = 1
    long_parts: list[int] = Field(default_factory=list)  # numbered from 1
    shape: Shape | None = None


def asked_limits(objective: str, given: WordLimits | None) -> tuple[WordLimits, int | None]:
    """The run's word limits tightened by the objective's own, and the most sentences the
    objective asks for (Step 15b). If the two disagree on words, the run's win."""
    asked = requested_length(objective)
    given = given or WordLimits()
    low = max(filter(None, (given.min_words, asked.min_words)), default=None)
    high = min(filter(None, (given.max_words, asked.max_words)), default=None)
    if low and high and low > high:
        low, high = given.min_words, given.max_words
    return WordLimits(min_words=low, max_words=high), asked.max_sentences


def check_length(
    texts: Iterable[str],
    limits: WordLimits,
    shape: Shape | None = None,
    starts: Iterable[bool] | None = None,
    max_sentences: int | None = None,
) -> LengthCheck:
    """Words, and with a shape also characters and parts. `starts`: which sentence starts a
    paragraph, which is a part of a thread or a carousel. `max_sentences`: the most the
    objective asked for; more is too long, whichever stage wrote them (v1)."""
    texts = list(texts)
    words = sum(count_words(t) for t in texts if not is_hashtag_line(t))
    sentences = sum(1 for t in texts if not is_hashtag_line(t))
    status = "within_limits"
    if limits.min_words and words < limits.min_words:
        status = "too_short"
    elif (limits.max_words and words > limits.max_words) or (
        max_sentences and sentences > max_sentences
    ):
        status = "too_long"
    chars = len(" ".join(texts))
    parts = split_parts(texts, starts) if shape and shape.max_parts else [" ".join(texts)]
    long_parts = []
    if shape:
        long_parts = [
            n
            for n, part in enumerate(parts, start=1)
            if (shape.part_max_chars and len(part) > shape.part_max_chars)
            or (shape.part_max_words and count_words(part) > shape.part_max_words)
        ]
        few = shape.min_parts and len(parts) < shape.min_parts
        many = shape.max_parts and len(parts) > shape.max_parts
        if status == "within_limits" and shape.max_chars and chars > shape.max_chars:
            status = "too_long"
        elif status == "within_limits" and (long_parts or few or many):
            status = "wrong_parts"
    return LengthCheck(
        **limits.model_dump(),
        words=words,
        max_sentences=max_sentences,
        sentences=sentences,
        status=status,
        chars=chars,
        parts=len(parts),
        long_parts=long_parts,
        shape=shape,
    )


def split_parts(texts: list[str], starts: Iterable[bool] | None) -> list[str]:
    """The paragraphs as texts. A line of hashtags belongs to the paragraph before it."""
    parts: list[list[str]] = []
    starts = [True] * len(texts) if starts is None else starts
    for text, start in zip(texts, starts, strict=True):
        if not parts or (start and not is_hashtag_line(text)):
            parts.append([])
        parts[-1].append(text)
    return [" ".join(p) for p in parts] or [""]


DraftProblem = Literal[
    "no_draft", "checks_pending", "checks_incomplete", "unresolved_sentences", "length"
]


class Revision(BaseModel):
    """One change to a sentence, with what verification said about the new text."""

    editor: Literal["agent", "author"] = "agent"
    sentence_number: int
    old_text: str | None  # None for a sentence the author added
    new_text: str | None  # None if it was removed
    old_status: CheckStatus | None = None
    check: SentenceCheck | None = None
    applied: bool = True  # False if a supported sentence would have become a flagged one


class Step(BaseModel):
    number: int
    tool: str | None
    arguments: Any = None
    status: StepStatus
    result: dict[str, Any]
    evidence_ids: list[str] = Field(default_factory=list)
    stated_reason: str = ""
    ignored_calls: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0
    model_seconds: float = 0
    tool_seconds: float = 0
    revision: Revision | None = None
    repairs: list[Revision] = Field(default_factory=list)  # several sentences in one step


class RunRecord(BaseModel):
    objective: str
    source_ids: list[str]
    limits: Limits
    word_limits: WordLimits = Field(default_factory=WordLimits)
    model: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    seconds: float = 0
    steps: list[Step] = Field(default_factory=list)
    stop_reason: StopReason | None = None
    limit_hit: str | None = None
    error: str | None = None
    draft: list[Sentence] = Field(default_factory=list)
    # What the agent says about its own work. Not evidence of anything.
    summary: str = ""
    open_issues: list[str] = Field(default_factory=list)
    verification: VerificationState = "not_run"
    checks: list[SentenceCheck] = Field(default_factory=list)
    brief: Brief = Field(default_factory=Brief)  # platform, voice and the author's wishes

    @property
    def retrieved_evidence_ids(self) -> list[str]:
        """Read from the trace, so it can't disagree with what the model was shown."""
        return list(dict.fromkeys(i for step in self.steps for i in step.evidence_ids))


def draft_problems(
    sentences: list[StoredSentence], verification: VerificationState, length: LengthCheck
) -> list[DraftProblem]:
    """Everything that keeps a draft from being ready to publish."""
    if not sentences:
        return ["no_draft"]
    problems: list[DraftProblem] = []
    if verification == "pending":
        problems.append("checks_pending")
    elif verification != "complete":
        problems.append("checks_incomplete")
    if any(s.check and s.unresolved for s in sentences):
        problems.append("unresolved_sentences")
    if length.status != "within_limits":
        problems.append("length")
    return problems


def outcome(
    checks: list[SentenceCheck],
    flagged: bool,
    stop_reason: StopReason | None,
    length: LengthCheck | None = None,
) -> tuple[VerificationState, StopReason | None]:
    """The run's verification state and stop reason. `flagged`: something is left to resolve.

    A draft without the length that the author asked for is never called finished.
    """
    state: VerificationState = "complete" if all(c.checked for c in checks) else "incomplete"
    if stop_reason in ("completed", "completed_with_flags", "incomplete"):
        stop_reason = "completed_with_flags" if flagged else "completed"
        if length and length.status != "within_limits":
            stop_reason = "incomplete"
    return state, stop_reason
