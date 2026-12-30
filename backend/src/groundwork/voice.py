"""The author's voice: how they write, learnt from samples of their own writing.

A profile is an instruction for the writer, never a source of facts. Code measures what can be
counted; the model describes the rest and has to quote the samples for each trait. Code keeps
a trait only if its quotes are really in the samples, and calls it observed only if it is seen
in more than one of them.
"""

import hashlib
import re
import statistics
from collections.abc import Sequence
from datetime import UTC, datetime
from importlib.resources import files
from typing import Literal

from pydantic import BaseModel, Field

from groundwork.ingest import sentences
from groundwork.llm import JsonModel
from groundwork.textcheck import (
    count_words,
    emojis,
    hashtags,
    is_hashtag_line,
    normalise,
    repeats,
)

SAMPLE_MIN_WORDS = 40
PROFILE_MIN_WORDS = 150
RELIABLE_SAMPLES = 3  # fewer give a profile that says it is limited
MAX_SAMPLES = 12
MAX_SAMPLE_CHARS = 20_000
_SHOWN_CHARS = 12_000  # of all samples together, for the model's context
_USUAL = 0.6  # a pattern in this share of samples or more is part of the voice

PROMPT = files("groundwork").joinpath("prompts/voice.md").read_text(encoding="utf-8")

# Read by the model. The others are measured by code.
ReadAspect = Literal[
    "formality", "vocabulary", "tone", "storytelling", "openings", "closings", "transitions"
]
Aspect = (
    ReadAspect
    | Literal[
        "sentences", "paragraphs", "questions", "emojis", "hashtags", "punctuation", "person",
        "contractions", "lists", "other",
    ]
)  # fmt: skip
Basis = Literal["measured", "observed", "tentative", "author"]
EmojiStyle = Literal["none", "few", "expressive"]
EXPRESSIVE_PER_100_WORDS = 2.0  # emojis per 100 words, in samples that use them


class Sample(BaseModel):
    id: int
    title: str
    text: str
    words: int
    added_at: datetime


class Trait(BaseModel):
    aspect: Aspect
    instruction: str = Field(min_length=1, max_length=300)
    # measured: counted by code; observed: quoted from two or more samples; tentative: seen in
    # one sample only, or not the same across samples; author: written or changed by the author.
    basis: Basis
    examples: list[str] = Field(default_factory=list, max_length=3)
    samples: int = 0  # in how many samples it was seen


class VoiceProfile(BaseModel):
    traits: list[Trait] = Field(max_length=40)
    samples: int
    words: int
    limited: bool  # too few samples to tell habit from chance
    sample_key: str  # which samples it was learnt from
    learnt_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    # How many emojis the samples use, measured by code (D-044); None if the samples can't
    # tell: fewer than two, or used in some but not most of them. Older profiles have none.
    emoji_style: EmojiStyle | None = None

    @property
    def emoji_habit(self) -> EmojiStyle | None:
        """The emoji habit that `match_voice` follows. The author's own instruction about
        emojis wins; otherwise what code measured, never a model's reading."""
        trait = next((t for t in self.traits if t.aspect == "emojis"), None)
        if trait and trait.basis == "author":
            return "none" if trait.instruction.lower().startswith("no emoji") else "few"
        if self.emoji_style:
            return self.emoji_style
        if trait and trait.basis == "measured":
            return "none" if trait.instruction.lower().startswith("no emoji") else "few"
        return None


class ReadTrait(BaseModel):
    aspect: ReadAspect
    instruction: str = Field(max_length=300)
    examples: list[str] = Field(max_length=3)


class VoiceReading(BaseModel):
    traits: list[ReadTrait] = Field(max_length=14)


class NotEnough(ValueError):
    """The samples can't support a profile. The message is written for the author."""


def check_sample(text: str) -> str:
    """The text, if it can be a sample. Raises NotEnough otherwise."""
    text = text.strip()
    if count_words(text) < SAMPLE_MIN_WORDS:
        raise NotEnough(
            f"A sample needs at least {SAMPLE_MIN_WORDS} words of your own writing, such as a "
            "post or an article."
        )
    if len(text) > MAX_SAMPLE_CHARS:
        raise NotEnough(f"A sample can have at most {MAX_SAMPLE_CHARS:,} characters.")
    lines = [line for line in text.splitlines() if line.strip()]
    listed = sum(bool(_LIST_OR_CODE.search(line)) for line in lines)
    if (len(lines) >= 4 and listed >= 0.6 * len(lines)) or len(sentences(text)) < 2:
        raise NotEnough("This looks like a list or code. A sample needs whole sentences.")
    return text


_LIST_OR_CODE = re.compile(
    r"^\s*(?:[-*•]|\d+[.)])\s|[{};=<>]{2,}|^\s*(?:def|class|import|function|return)\b"
)


def sample_key(samples: Sequence[Sample]) -> str:
    joined = "\n\0".join(sorted(s.text for s in samples))
    return hashlib.sha256(joined.encode()).hexdigest()


def learn(
    samples: Sequence[Sample],
    model: JsonModel,
    timeout_s: float = 120,
    earlier: VoiceProfile | None = None,
) -> VoiceProfile:
    """A profile from all samples. What the author wrote or changed in `earlier` is kept, and
    replaces what the samples say about the same aspect."""
    words = sum(s.words for s in samples)
    if not samples or words < PROFILE_MIN_WORDS:
        raise NotEnough(
            f"Add more of your writing first: at least {PROFILE_MIN_WORDS} words in all, "
            f"better {RELIABLE_SAMPLES} or more samples."
        )
    texts = [s.text for s in samples[:MAX_SAMPLES]]
    traits = measure(texts)
    reading = model.ask_json(_question(texts), VoiceReading, timeout_s, 2_048)
    traits += read_traits(reading, texts)
    own = [t for t in (earlier.traits if earlier else []) if t.basis == "author"]
    replaced = {t.aspect for t in own} - {"other"}
    return VoiceProfile(
        traits=[*own, *(t for t in traits if t.aspect not in replaced)][:40],
        samples=len(texts),
        words=words,
        limited=len(texts) < RELIABLE_SAMPLES,
        sample_key=sample_key(samples),
        emoji_style=emoji_style(texts),
    )


def emoji_style(texts: list[str]) -> EmojiStyle | None:
    """None from one sample, or when emojis are in some samples but not most (D-044)."""
    if len(texts) < 2:
        return None
    counts = [len(emojis(t)) for t in texts]
    having = sum(c > 0 for c in counts)
    if having == 0:
        return "none"
    if having / len(texts) < _USUAL:
        return None
    rate = 100 * sum(counts) / max(1, sum(count_words(t) for t in texts))
    return "expressive" if rate >= EXPRESSIVE_PER_100_WORDS else "few"


def edited(profile: VoiceProfile, traits: list[Trait]) -> VoiceProfile:
    """The profile with the author's version of its traits. A changed or new one is theirs."""
    known = {(t.aspect, t.instruction) for t in profile.traits}
    mine = [
        t if (t.aspect, t.instruction) in known else t.model_copy(update={"basis": "author"})
        for t in traits
    ]
    return profile.model_copy(update={"traits": mine})


def _question(texts: list[str]) -> list[dict[str, str]]:
    room = _SHOWN_CHARS // len(texts)
    shown = "\n\n".join(f"Sample {n}:\n{t[:room]}" for n, t in enumerate(texts, start=1))
    return [{"role": "system", "content": PROMPT}, {"role": "user", "content": shown}]


# --- what the model read


_ABOUT_THE_PERSON = re.compile(
    r"\b(?:personality|intelligen\w*|introvert\w*|extrovert\w*|confident person|gender|age[ds]?|"
    r"nationality|profession|educated|(?:the )?(?:author|writer)\s+(?:is|seems|appears|must|"
    r"probably|likely|has a|comes across)|(?:he|she|they)\s+(?:is|are|seems?))\b",
    re.IGNORECASE,
)
_EMPTY_LABELS = re.compile(
    r"^(?:be |write |sound |keep it )?(?:\w+ )?(?:professional|engaging|authentic|friendly|"
    r"clear|concise)(?: and (?:professional|engaging|authentic|friendly|clear|concise))?\.?$",
    re.IGNORECASE,
)


_QUOTE = re.compile(r"(?<!\w)['‘\"“].{1,80}?['’\"”](?!\w)")


def _without_quotes(instruction: str) -> str:
    """The instruction up to its first clause with a quote. Examples belong in `examples`.

    In live runs the model put the samples' words into instructions ("phrases like 'I'm a little
    embarrassed'"), and the writer used them about the author's sources.
    """
    if not (found := _QUOTE.search(instruction)):
        return instruction
    head = instruction[: found.start()]
    cut = max(head.rfind(mark) for mark in (",", ";", ":", " - ", " – ", "("))
    return (head[:cut] if cut > 0 else "").rstrip(" ,;:-–(") + "." if cut > 0 else ""


def read_traits(reading: VoiceReading, texts: list[str]) -> list[Trait]:
    """What the model read, without what the samples don't show.

    A trait must be about the writing, say what to do, and quote the samples. Quotes that
    aren't in a sample are dropped, and a trait without a real quote is dropped too.
    """
    found = []
    per_aspect: dict[str, int] = {}
    for trait in reading.traits:
        instruction = _without_quotes(" ".join(trait.instruction.split()))
        if (
            count_words(instruction) < 5
            or _ABOUT_THE_PERSON.search(instruction)
            or _EMPTY_LABELS.match(instruction)
            or per_aspect.get(trait.aspect, 0) >= 2
        ):
            continue
        quotes, seen_in = [], set()
        for quote in trait.examples:
            where = _found_in(quote, texts)
            if where and count_words(quote) <= 25:
                quotes.append(quote.strip())
                seen_in |= where
        if not quotes:
            continue
        several = len(texts) >= 2 and len(seen_in) >= 2
        found.append(
            Trait(
                aspect=trait.aspect,
                instruction=instruction,
                basis="observed" if several else "tentative",
                examples=quotes,
                samples=len(seen_in),
            )
        )
        per_aspect[trait.aspect] = per_aspect.get(trait.aspect, 0) + 1
    return found


def _found_in(quote: str, texts: list[str]) -> set[int]:
    """The samples that contain the quote, word for word or very nearly."""
    wanted = normalise(quote).strip(" .,!?\"'")
    if count_words(wanted) < 2:
        return set()
    return {
        n
        for n, text in enumerate(texts)
        if wanted in normalise(text)
        or any(repeats(quote, s) and count_words(quote) >= 4 for s in sentences(text))
    }


# --- what code measures


def measure(texts: list[str]) -> list[Trait]:
    """Traits counted in the samples. One that differs between samples is tentative."""
    stats = [_stats(t) for t in texts]
    traits = [_sentence_length(stats), _paragraphs(stats)]
    traits += [
        _habit(stats, "questions", "Ask the reader a question now and then, as the samples do.",
               "Make statements; the samples ask the reader no questions."),
        _habit(stats, "emojis", "Use an emoji now and then, at the end of a sentence.",
               "No emojis."),
        _habit(stats, "hashtags", "End with a few hashtags.", "No hashtags."),
        _habit(stats, "exclamations", "An exclamation mark now and then is part of the voice.",
               "No exclamation marks."),
        _habit(stats, "contractions", "Use contractions such as it's and don't.",
               "Write out it is and do not; the samples use no contractions."),
        _habit(stats, "lists", "Break steps or points into short lists.", ""),
        _person(stats),
    ]  # fmt: skip
    return [t for t in traits if t]


_CONTRACTION = re.compile(r"\b\w+(?:n't|'s|'re|'m|'ll|'ve|'d)\b")


class _Stats(BaseModel):
    sentence_words: list[int]
    paragraph_sentences: list[int]
    questions: int
    emojis: int
    hashtags: int
    exclamations: int
    contractions: int
    lists: int
    i: int
    we: int


def _stats(text: str) -> _Stats:
    paragraphs = [p for p in re.split(r"\n\s*\n|\n(?=\S)", text) if p.strip()]
    found = [s for p in paragraphs for s in sentences(p)]
    return _Stats(
        sentence_words=[count_words(s) for s in found if count_words(s)],
        paragraph_sentences=[len(sentences(p)) for p in paragraphs],
        questions=sum(s.rstrip("\"')").endswith("?") for s in found),
        emojis=len(emojis(text)),
        hashtags=len(hashtags(text)),
        exclamations=text.count("!"),
        contractions=len(_CONTRACTION.findall(text.replace("’", "'"))),
        lists=len(re.findall(r"^\s*(?:[-•*]|\d+[.)])\s", text, re.MULTILINE)),
        i=len(re.findall(r"\b(?:I|me|my|I'm|I've)\b", text)),
        we=len(re.findall(r"\b(?:we|our|us|we're|we've)\b", text, re.IGNORECASE)),
    )


def _basis(values: list[float], texts: int, spread: float) -> Basis:
    """Measured if the samples agree, tentative if they differ or there is only one."""
    if texts < 2 or not values:
        return "tentative"
    low, high = min(values), max(values)
    return "measured" if high <= max(low * spread, low + 1) else "tentative"


def _sentence_length(stats: list[_Stats]) -> Trait | None:
    means = [statistics.mean(s.sentence_words) for s in stats if s.sentence_words]
    if not means:
        return None
    every = [w for s in stats for w in s.sentence_words]
    mean = round(statistics.mean(every))
    varied = len(every) > 3 and statistics.pstdev(every) > 0.5 * mean
    size = "short" if mean <= 12 else "long" if mean >= 18 else "medium-length"
    mix = " Mix them with much shorter and longer ones." if varied else ""
    return Trait(
        aspect="sentences",
        instruction=f"Write {size} sentences, about {mean} words on average.{mix}",
        basis=_basis(means, len(stats), 1.6),
        samples=len(means),
    )


def _paragraphs(stats: list[_Stats]) -> Trait | None:
    # A sample pasted as one block shows nothing about paragraphs, only how it was pasted.
    means = [
        statistics.mean(s.paragraph_sentences) for s in stats if len(s.paragraph_sentences) > 1
    ]
    if not means:
        return None
    mean = statistics.mean(means)
    if mean <= 1.5:
        instruction = "Give almost every sentence its own paragraph."
    elif mean <= 3:
        instruction = "Keep paragraphs short, two or three sentences each."
    else:
        instruction = f"Write fuller paragraphs of about {round(mean)} sentences."
    return Trait(
        aspect="paragraphs",
        instruction=instruction,
        basis=_basis(means, len(stats), 1.8),
        samples=len(means),
    )


def _habit(stats: list[_Stats], name: str, used: str, unused: str) -> Trait | None:
    """A habit seen in most samples, or in none."""
    having = sum(getattr(s, name) > 0 for s in stats)
    share = having / len(stats)
    aspect = {"exclamations": "punctuation"}.get(name, name)
    if share >= _USUAL:
        text, basis = used, "measured" if len(stats) >= 2 else "tentative"
    elif having == 0 and unused:
        text, basis = unused, "measured" if len(stats) >= 2 else "tentative"
    elif having:
        text, basis = f"Only rarely: {used[0].lower()}{used[1:]}", "tentative"
    else:
        return None
    return Trait(aspect=aspect, instruction=text, basis=basis, samples=having)


def _person(stats: list[_Stats]) -> Trait | None:
    i, we = sum(s.i for s in stats), sum(s.we for s in stats)
    if i + we < 3:
        return None
    if i >= 2 * we:
        text = 'Speak as "I" where the passages are the author\'s own.'
    elif we >= 2 * i:
        text = 'Speak as "we" where the passages are about the author\'s team.'
    else:
        text = 'Use "I" for the author and "we" for their team, as the passages allow.'
    agree = sum((s.i >= s.we) == (i >= we) for s in stats) / len(stats)
    basis: Basis = "measured" if len(stats) >= 2 and agree >= _USUAL else "tentative"
    return Trait(aspect="person", instruction=text, basis=basis, samples=len(stats))


# --- style transfer and voice match (D-047)

EXAMPLES = 5  # sentences of the author's own shown to the restyling call
_EXAMPLE_WORDS = (6, 30)
_PLAIN = re.compile(r"[\d#@\"“”]|https?:|www\.")


def examples(samples: Sequence[Sample], count: int = EXAMPLES) -> list[str]:
    """Up to `count` of the author's sentences that show how they write, chosen by code: plain
    sentences (no figures, quotes, links or hashtags) of a usual length, taken in turn from each
    sample so no single text sets the voice. Each is closest to its sample's median length."""
    pools = []
    for sample in samples:
        found = [
            " ".join(s.split())
            for s in _lines(sample.text)
            if _EXAMPLE_WORDS[0] <= count_words(s) <= _EXAMPLE_WORDS[1]
            and not _PLAIN.search(s)
            and not emojis(s)
            and not s.rstrip().endswith(":")
        ]
        if found:
            middle = statistics.median(count_words(s) for s in found)
            pools.append(
                sorted(found, key=lambda s: (abs(count_words(s) - middle), found.index(s)))
            )
    chosen: list[str] = []
    for turn in range(max((len(p) for p in pools), default=0)):
        for pool in pools:
            if turn < len(pool) and len(chosen) < count:
                chosen.append(pool[turn])
    return chosen


class VoiceMatch(BaseModel):
    """How close a draft's measurable style is to the samples, 0 to 100. Counted by code."""

    score: int
    parts: dict[str, int]


_FUNCTION = (
    "the a an and but or so of in on at to for with from by as that this it is was were be "
    "i we you my our me us not just very really then also when if because".split()
)


def _lines(text: str) -> list[str]:
    """Sentences, also where a line ends one without a full stop, as in lists."""
    return [s for line in text.splitlines() for s in sentences(line) if count_words(s)]


def _profile(texts: list[str]) -> dict[str, float]:
    found = [emojis_out(s) for t in texts for s in _lines(t)]
    words = [w.lower() for t in texts for w in re.findall(r"[\w']+", t)]
    n, total = max(1, len(found)), max(1, len(words))
    lengths = [count_words(s) for s in found] or [0]
    joined = "\n".join(texts).replace("’", "'")
    return {
        "length": statistics.mean(lengths),
        "spread": statistics.pstdev(lengths),
        "contractions": len(_CONTRACTION.findall(joined)) / n,
        "person": len(re.findall(r"\b(?:I|me|my|we|our|us)\b", joined, re.I)) / n,
        "questions": sum(s.rstrip("\"')").endswith("?") for s in found) / n,
        "exclamations": joined.count("!") / n,
        **{f"w:{w}": words.count(w) / total for w in _FUNCTION},
    }


def _close(a: float, b: float) -> float:
    return 1.0 if a == b else 1 - abs(a - b) / max(abs(a), abs(b))


def match(draft: list[str], samples: Sequence[Sample]) -> VoiceMatch | None:
    """Stylometric match of draft sentences to the samples: sentence length and its spread,
    contractions, first person, questions and exclamations per sentence, and the profile of
    common function words (cosine). None without both."""
    texts = [emojis_out(t) for t in draft if t.strip() and not is_hashtag_line(t)]
    if not texts or not samples:
        return None
    mine, theirs = _profile(texts), _profile([s.text for s in samples])
    keys = [k for k in mine if k.startswith("w:")]
    dot = sum(mine[k] * theirs[k] for k in keys)
    norm = (sum(mine[k] ** 2 for k in keys) * sum(theirs[k] ** 2 for k in keys)) ** 0.5
    parts = {
        name: _close(mine[name], theirs[name])
        for name in ("length", "spread", "contractions", "person", "questions", "exclamations")
    }
    parts["function_words"] = dot / norm if norm else 0.0
    shown = {k: round(100 * v) for k, v in parts.items()}
    return VoiceMatch(score=round(100 * statistics.mean(parts.values())), parts=shown)


def emojis_out(text: str) -> str:
    for e in emojis(text):
        text = text.replace(e, "")
    return " ".join(text.split())
