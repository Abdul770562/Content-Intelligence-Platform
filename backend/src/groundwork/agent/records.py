"""What a run produces and what it did to get there."""

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, computed_field

from groundwork.config import Limits, WordLimits
from groundwork.textcheck import count_words, is_first_person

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

    @property
    def flagged(self) -> bool:
        return self.status not in ("supported", "not_checked")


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
    words: int
    status: Literal["within_limits", "too_short", "too_long"]


def check_length(texts: Iterable[str], limits: WordLimits) -> LengthCheck:
    words = sum(map(count_words, texts))
    status = "within_limits"
    if limits.min_words and words < limits.min_words:
        status = "too_short"
    elif limits.max_words and words > limits.max_words:
        status = "too_long"
    return LengthCheck(**limits.model_dump(), words=words, status=status)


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
