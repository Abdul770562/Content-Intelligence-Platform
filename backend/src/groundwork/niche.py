"""The author's niche: what they usually write about, and the words they use for it.

Separate from the voice (how they write) and never evidence (D-044). It is learnt only from the
author's writing samples, never from a run's sources. The model proposes a label and terms;
code keeps a term only if it is in the samples, and a label only with real quotes, and gives
every item a quote from the samples so the author can see why it is there. Nothing is forced:
with too little support the profile stays incomplete and asks the author to confirm.
"""

import re
from collections.abc import Sequence
from datetime import UTC, datetime
from importlib.resources import files
from typing import Literal

from pydantic import BaseModel, Field

from groundwork.ingest import sentences
from groundwork.llm import JsonModel
from groundwork.textcheck import count_words, normalise
from groundwork.voice import MAX_SAMPLES, PROFILE_MIN_WORDS, NotEnough, Sample, sample_key

MIN_TERMS = 5
MAX_TERMS = 10
_SHOWN_CHARS = 12_000
PROMPT = files("groundwork").joinpath("prompts/niche.md").read_text(encoding="utf-8")

NicheBasis = Literal["observed", "tentative", "author"]


class NicheItem(BaseModel):
    text: str = Field(min_length=1, max_length=60)
    # observed: in two or more samples; tentative: in one; author: written by the author.
    basis: NicheBasis
    examples: list[str] = Field(default_factory=list, max_length=3)  # from the samples
    samples: int = 0


class NicheProfile(BaseModel):
    label: NicheItem | None = None
    terms: list[NicheItem] = Field(default_factory=list, max_length=MAX_TERMS)
    samples: int = 0
    sample_key: str = ""
    learnt_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @property
    def complete(self) -> bool:
        """A label seen in more than one sample (or the author's) and at least five terms."""
        return (
            self.label is not None
            and self.label.basis != "tentative"
            and len(self.terms) >= MIN_TERMS
        )

    @property
    def to_confirm(self) -> list[str]:
        """What the author should look at before relying on the profile."""
        notes = []
        if self.label is None:
            notes.append(
                "Your samples don't show one clear subject. Name it yourself, or leave it."
            )
        elif self.label.basis == "tentative":
            notes.append("The subject was seen in one sample only. Confirm or change it.")
        if len(self.terms) < MIN_TERMS:
            notes.append(
                f"Only {len(self.terms)} of the at least {MIN_TERMS} terms are backed by your "
                "samples. Add your own, or leave it."
            )
        return notes


class ReadTerm(BaseModel):
    term: str = Field(max_length=80)
    examples: list[str] = Field(default_factory=list, max_length=3)


class NicheReading(BaseModel):
    label: str = Field(default="", max_length=80)
    label_examples: list[str] = Field(default_factory=list, max_length=3)
    terms: list[ReadTerm] = Field(default_factory=list, max_length=14)


# A niche is a subject. Words about the person, their job or their standing are not.
_ABOUT_THE_PERSON = re.compile(
    r"\b(?:i|me|my|we|our|expert\w*|specialist\w*|professional\w*|consultant\w*|coach\w*|"
    r"founder\w*|ceo|leader\w*|guru\w*|veteran\w*|enthusiast\w*|lover\w*|author\w*|writer\w*|"
    r"engineer\w*|developer\w*|manager\w*|teacher\w*|doctor\w*|personality|identity|career)\b",
    re.IGNORECASE,
)
_GENERIC = frozenset(
    "people time thing things work way day days year years week today team world life lot "
    "good great new part place post posts story stories idea ideas".split()
)
_TERM_SHAPE = re.compile(r"[A-Za-z][A-Za-z'&+./ -]{1,58}[A-Za-z+]")


def learn(
    samples: Sequence[Sample],
    model: JsonModel,
    timeout_s: float = 120,
    earlier: NicheProfile | None = None,
) -> NicheProfile:
    """A profile from the samples only. What the author wrote in `earlier` is kept."""
    words = sum(s.words for s in samples)
    if not samples or words < PROFILE_MIN_WORDS:
        raise NotEnough(
            f"Add more of your writing first: at least {PROFILE_MIN_WORDS} words in all."
        )
    texts = [s.text for s in samples[:MAX_SAMPLES]]
    reading = model.ask_json(_question(texts), NicheReading, timeout_s, 2_048)
    profile = read_profile(reading, texts)
    if earlier:
        profile = _keep_authors(profile, earlier)
    return profile.model_copy(update={"sample_key": sample_key(samples)})


def _question(texts: list[str]) -> list[dict[str, str]]:
    room = _SHOWN_CHARS // len(texts)
    shown = "\n\n".join(f"Sample {n}:\n{t[:room]}" for n, t in enumerate(texts, start=1))
    return [{"role": "system", "content": PROMPT}, {"role": "user", "content": shown}]


def read_profile(reading: NicheReading, texts: list[str]) -> NicheProfile:
    """What the model read, without what the samples don't show."""
    terms: list[NicheItem] = []
    seen: set[str] = set()
    for proposed in reading.terms:
        item = _term(proposed.term, proposed.examples, texts)
        if item and (key := normalise(item.text)) not in seen:
            seen.add(key)
            terms.append(item)
    # The terms seen in the most samples first; at most ten.
    terms = sorted(terms, key=lambda t: -t.samples)[:MAX_TERMS]
    return NicheProfile(
        label=_label(reading.label, reading.label_examples, texts, terms),
        terms=terms,
        samples=len(texts),
    )


def _fits(text: str, most_words: int = 4) -> bool:
    text = " ".join(text.split())
    return (
        bool(_TERM_SHAPE.fullmatch(text))
        and 1 <= count_words(text) <= most_words
        and not re.search(r"\d", text)
        and not _ABOUT_THE_PERSON.search(text)
        and text.lower() not in _GENERIC
    )


def _label_words(label: str) -> set[str]:
    """The words that make a quote about the label: longer ones, and acronyms such as AI."""
    return {
        w.lower()
        for w in re.findall(r"[A-Za-z]+", label)
        if len(w) > 3 or (w.isupper() and len(w) > 1)
    }


def _in(term: str, text: str) -> bool:
    """The words appear in the text as whole words (case, quotes and spacing aside)."""
    wanted = normalise(term).strip(" .,;:!?\"'")
    return bool(wanted) and bool(re.search(rf"(?<!\w){re.escape(wanted)}(?!\w)", normalise(text)))


def _quotes(item: str, proposed: list[str], texts: list[str]) -> list[str]:
    """The model's quotes that are in a sample and contain the item; if there are none, the
    first sample sentence that contains it, found by code."""
    real = [
        " ".join(q.split())
        for q in proposed
        if count_words(q) <= 30 and _in(item, q) and any(_in(q, t) for t in texts)
    ]
    if real:
        return real[:2]
    for text in texts:
        for sentence in sentences(text):
            if _in(item, sentence) and count_words(sentence) <= 40:
                return [sentence.strip()]
    return []


def _term(term: str, proposed: list[str], texts: list[str]) -> NicheItem | None:
    term = " ".join(term.strip(" .,;:!?\"'").split())
    if not _fits(term):
        return None
    where = sum(_in(term, t) for t in texts)
    quotes = _quotes(term, proposed, texts)
    if not where or not quotes:
        return None
    basis: NicheBasis = "observed" if where >= 2 else "tentative"
    return NicheItem(text=term, basis=basis, examples=quotes, samples=where)


def _label(
    label: str, proposed: list[str], texts: list[str], terms: list[NicheItem]
) -> NicheItem | None:
    """A label needs real quotes from the samples that use it or one of the kept terms."""
    label = " ".join(label.strip(" .,;:!?\"'").split())
    if not label or not _fits(label, most_words=6):
        return None
    words = _label_words(label)
    real: list[str] = []
    seen_in: set[int] = set()
    for quote in proposed:
        quote = " ".join(quote.split())
        where = {n for n, t in enumerate(texts) if count_words(quote) >= 3 and _in(quote, t)}
        about = words & set(re.findall(r"[a-z]+", quote.lower())) or any(
            _in(t.text, quote) for t in terms
        )
        if where and about:
            real.append(quote)
            seen_in |= where
    if not real:
        return None
    basis: NicheBasis = "observed" if len(seen_in) >= 2 else "tentative"
    return NicheItem(text=label, basis=basis, examples=real[:3], samples=len(seen_in))


def _keep_authors(profile: NicheProfile, earlier: NicheProfile) -> NicheProfile:
    label = earlier.label if earlier.label and earlier.label.basis == "author" else profile.label
    own = [t for t in earlier.terms if t.basis == "author"]
    known = {normalise(t.text) for t in own}
    terms = own + [t for t in profile.terms if normalise(t.text) not in known]
    return profile.model_copy(update={"label": label, "terms": terms[:MAX_TERMS]})


def edited(
    profile: NicheProfile, label: str | None, terms: list[str], texts: Sequence[str]
) -> NicheProfile:
    """The author's version. An unchanged item keeps its quotes; a new or changed one is the
    author's, with a quote from the samples where one contains it."""
    texts = list(texts)

    def own(text: str, known: list[NicheItem]) -> NicheItem:
        text = " ".join(text.split())[:60]
        for item in known:
            if normalise(item.text) == normalise(text):
                return item
        return NicheItem(
            text=text,
            basis="author",
            examples=_quotes(text, [], texts),
            samples=sum(_in(text, t) for t in texts),
        )

    new_label = own(label, [profile.label] if profile.label else []) if label else None
    kept: list[NicheItem] = []
    for term in terms:
        if term.strip() and all(normalise(t.text) != normalise(term) for t in kept):
            kept.append(own(term, profile.terms))
    if len(kept) > MAX_TERMS:
        raise ValueError(f"Keep at most {MAX_TERMS} terms.")
    return profile.model_copy(update={"label": new_label, "terms": kept})


def for_writer(profile: NicheProfile) -> str:
    """What the writer is told. The quotes stay with the author: shown to the writer, samples
    lent it their situations (D-034)."""
    lines = [
        "The author's subject area, learnt from their own writing. It is not a source and not "
        "evidence: use it only for word choice, terminology and framing, and only where the "
        "passages are about the same thing. Never state a fact because of it: never use one of "
        "these words to say what was used, learnt, built, won or attended, never say or imply "
        "that the author has experience, a job or expertise, and never add a number."
    ]
    if profile.label:
        lines.append(f"Subject: {profile.label.text}")
    if profile.terms:
        lines.append("Words the author uses for it: " + ", ".join(t.text for t in profile.terms))
    return "\n".join(lines)


def borrowed(text: str, sources: str, profile: NicheProfile) -> list[str]:
    """The niche's label or terms in the text that the sources don't use (D-044).

    The niche is vocabulary, never evidence: a sentence may use a term the passages use too, but
    one that brings in a term only the niche has (an activity, a tool, a project, a field) is
    rejected by the writer's code, whatever the checker would say. Meaning can't be compared in
    code, so this is strict: a term the sources don't contain is never used in a sentence.
    """
    items = ([profile.label] if profile.label else []) + profile.terms
    return [i.text for i in items if _in(i.text, text) and not _in(i.text, sources)]


def hashtag_words(profile: NicheProfile) -> set[str]:
    """Words of the author's terms, which hashtags may use besides the passages'. The checker
    can't see them, so such a hashtag goes to the author for confirmation."""
    return {w for t in profile.terms for w in re.findall(r"\w+", t.text.lower())}
