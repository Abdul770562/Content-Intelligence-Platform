"""The fact graph (D-046): each value a source states, what it measures, and its occasion.

Built once per source, when it is stored (or on the first run that uses it), and kept in the
database. Code finds every value, so nothing is invented: each number of each passage. The local
model, with a fixed answer schema, only labels them: what the value counts or measures (the
thing) and the event it belongs to (the occasion, with a date if the text gives one). Code drops
a label whose words are not in the source.

Two checks use the graph, and both can only flag:

- **sources disagree**: two sources give different values for the same thing on the same
  occasion, and a sentence states one value without the other (nor did an earlier sentence).
- **lost context**: a sentence states a value whose occasion differs from the one the run's
  sources are mostly about, and neither it nor the sentence before names that occasion ("7 of 10
  correct" from a practice run, told as the workshop's result).

The writer is told the disagreements before it writes. Same thing and same occasion are decided
by the embedding model (`SAME_THING`, `SAME_OCCASION`) or by shared words.
"""

import re
from collections import Counter
from collections.abc import Sequence
from importlib.resources import files
from itertools import combinations

from pydantic import BaseModel, Field

from groundwork import lexicon as lx
from groundwork.embed import Embedder
from groundwork.llm import JsonModel, ModelError
from groundwork.sources import EvidenceUnit, Source
from groundwork.spotlight import mark
from groundwork.textcheck import amounts, is_instruction, numbers

PROMPT = files("groundwork").joinpath("prompts/facts.md").read_text(encoding="utf-8")
# Changes with the prompt or with the rules that keep labels, so stored facts are read again.
VERSION = "facts-v2"
TIMEOUT_S = 90
MAX_CANDIDATES = 60  # a longer source is labelled in part; the rest has no facts
# Not tuned: set before any measurement, as a strict "the same" for short labels.
SAME_THING = 0.85
SAME_OCCASION = 0.85


class Fact(BaseModel):
    evidence_id: str
    source_id: str
    value: str  # as digits, from `textcheck.numbers`
    said: str  # the value as written
    thing: str
    occasion: str = ""


class _Label(BaseModel):
    n: int
    thing: str = Field(max_length=120)
    occasion: str = Field(default="", max_length=120)


class _Labels(BaseModel):
    facts: list[_Label] = Field(max_length=MAX_CANDIDATES)


class Candidate(BaseModel):
    evidence_id: str
    value: str
    said: str
    text: str


_MONTH = (
    "January|February|March|April|May|June|July|August|September|October|November|December|"
    "Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
)
# Dates, years and clock times locate a value; they are not values that sources disagree on here.
_WHEN = re.compile(
    rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{_MONTH})\b|\b(?:{_MONTH})\s+\d{{1,2}}(?:st|nd|rd|th)?\b"
    r"|\b(?:19|20)\d\d\b|\b\d{1,2}:\d\d\b|\b\d{1,2}\s?[ap]\.?m\.?(?!\w)",
)


def candidates(units: Sequence[EvidenceUnit]) -> list[Candidate]:
    """Every number of every passage that is evidence, as digits and as written; dates, years and
    times of day excepted."""
    found: list[Candidate] = []
    for unit in units:
        if unit.kind == "ai_description" or is_instruction(unit.text):
            continue
        seen: set[str] = set()
        for amount in amounts(_WHEN.sub(" ; ", unit.text)):
            if not amount.number[:1].isdigit() or amount.number in seen:
                continue
            seen.add(amount.number)
            said = _as_written(amount.number, unit.text)
            found.append(
                Candidate(evidence_id=unit.id, value=amount.number, said=said, text=unit.text)
            )
    return found[:MAX_CANDIDATES]


def _as_written(value: str, text: str) -> str:
    for match in re.finditer(r"[\w.,:-]+(?:\s+(?:out\s+of|of)\s+[\w.,-]+)?", text):
        if value in numbers(match.group()):
            return match.group().strip(".,")
    return value


class FactExtractor:
    """Labels the values of one source with the local model. Failure leaves the source without
    facts; it never stops a source from being stored or a run from starting."""

    def __init__(self, model: JsonModel, model_id: str):
        self.model = model
        self.key = f"{model_id}|{VERSION}"

    def extract(self, source: Source, units: Sequence[EvidenceUnit]) -> list[Fact]:
        found = candidates(units)
        if not found:
            return []
        lines = [f"[{n}] value {c.said!r} in: {c.text}" for n, c in enumerate(found, start=1)]
        body = f"Source: {source.title}\n\n" + "\n".join(lines)
        messages = [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": mark(body)},
        ]
        try:
            answer = self.model.ask_json(messages, _Labels, TIMEOUT_S, max_tokens=2_048)
        except ModelError:
            return []
        written = " ".join(u.text for u in units)
        text = f"{source.title} {written}".lower()
        facts = []
        for label in answer.facts:
            if not 1 <= label.n <= len(found):
                continue
            c = found[label.n - 1]
            thing = _from_source(label.thing, text)
            if not thing or _names(thing, c.said, c.text):
                continue
            occasion = _from_source(label.occasion, text)
            # An occasion must be stated in the passages, not guessed from a title or a file
            # name, and must not merely repeat the value ("Room 305" for 305).
            if numbers(occasion) - numbers(written) or c.value in numbers(occasion):
                occasion = ""
            facts.append(
                Fact(
                    evidence_id=c.evidence_id,
                    source_id=source.id,
                    value=c.value,
                    said=c.said,
                    thing=thing,
                    occasion=occasion,
                )
            )
        return list({(f.evidence_id, f.value): f for f in facts}.values())


def _names(thing: str, said: str, text: str) -> bool:
    """True if the number is part of a name, not an amount: "Version 4", "Room 305". The label
    is one word and the passage writes it right before the number."""
    if len(thing.split()) != 1:
        return False
    return bool(re.search(rf"\b{re.escape(thing)}\s+{re.escape(said)}\b", text, re.I))


def _from_source(label: str, source: str) -> str:
    """The label if most of its content words are in the source, else ""."""
    label = " ".join(label.split()).strip(" .")
    words = [w for w in lx.words(label) if w not in lx.FUNCTION_WORDS]
    if not words:
        return ""
    present = [w for w in words if lx.lemma(w) in source or w in source]
    return label if len(present) * 2 >= len(words) else ""


# --- reading the graph


def _content(text: str) -> set[str]:
    return {lx.lemma(w) for w in lx.words(text) if w not in lx.FUNCTION_WORDS and len(w) > 2}


def _same(a: str, b: str, embedder: Embedder, threshold: float) -> bool:
    """The same label, labels that share two thirds of the shorter one's content words
    ("students who attended the full session", "students who attended the workshop"), or labels
    the embedding model finds close."""
    if not a or not b:
        return False
    if a.lower() == b.lower():
        return True
    ca, cb = _content(a), _content(b)
    if ca and cb and len(ca & cb) >= 2 and 3 * len(ca & cb) >= 2 * min(len(ca), len(cb)):
        return True
    return embedder.similarities([a], [b])[0][0] >= threshold


def _dates(text: str) -> set[str]:
    return {
        m.group().lower()
        for m in re.finditer(r"\d{1,2}\s+[A-Z][a-z]+|[A-Z][a-z]+\s+\d{1,2}\b", text)
    }


def same_occasion(a: str, b: str, embedder: Embedder) -> bool:
    """Two occasions are the same if either is unknown, their dates agree or they are close."""
    if not a or not b:
        return True
    da, db = _dates(a), _dates(b)
    if da and db:
        return bool(da & db)
    if _content(a) & _content(b) - {"day", "time", "event"}:  # "the workshop", "the GenAI workshop"
        return True
    return _same(a, b, embedder, SAME_OCCASION)


class Disagreement(BaseModel):
    thing: str
    occasion: str
    facts: list[Fact]


def disagreements(
    facts: Sequence[Fact], embedder: Embedder, ownership: dict[str, str] | None = None
) -> list[Disagreement]:
    """Values that different sources give for the same thing on the same occasion."""
    found: list[Disagreement] = []
    for a, b in combinations(facts, 2):
        if a.source_id == b.source_id or a.value == b.value:
            continue
        if not _same(a.thing, b.thing, embedder, SAME_THING):
            continue
        if not same_occasion(a.occasion, b.occasion, embedder):
            continue
        for known in found:
            if any(_same(a.thing, f.thing, embedder, SAME_THING) for f in known.facts):
                known.facts += [f for f in (a, b) if f not in known.facts]
                break
        else:
            found.append(
                Disagreement(thing=a.thing, occasion=a.occasion or b.occasion, facts=[a, b])
            )
    return found


def main_occasion(facts: Sequence[Fact], embedder: Embedder) -> str:
    """The occasion most of the run's values belong to, or "" if there is none."""
    occasions = [f.occasion for f in facts if f.occasion]
    if not occasions:
        return ""
    votes: Counter[str] = Counter()
    for o in occasions:
        votes[o] = sum(same_occasion(o, p, embedder) for p in occasions)
    return votes.most_common(1)[0][0]


def brief(found: Sequence[Disagreement], titles: dict[str, str]) -> str:
    """The disagreements, as the writer is told them before it writes."""
    lines = []
    for d in found:
        given = "; ".join(
            f"{f.said} ({titles.get(f.source_id, f.source_id)}, {f.evidence_id})" for f in d.facts
        )
        lines.append(f"- {d.thing}" + (f" ({d.occasion})" if d.occasion else "") + f": {given}")
    return "\n".join(lines)


# --- checking a sentence


class Finding(BaseModel):
    cause: str  # sources_disagree or context
    reason: str
    against: list[Fact] = Field(default_factory=list)


def _about(sentence: str, fact: Fact) -> bool:
    """The sentence states this fact's value about its thing."""
    if fact.value not in numbers(sentence):
        return False
    said = {lx.lemma(w) for w in lx.words(sentence)}
    thing = [lx.lemma(w) for w in lx.words(fact.thing) if w not in lx.FUNCTION_WORDS]
    return any(w in said for w in thing)


def check(
    sentence: str,
    before: Sequence[str],
    facts: Sequence[Fact],
    found: Sequence[Disagreement],
    main: str,
    embedder: Embedder,
    titles: dict[str, str],
) -> Finding | None:
    """What the graph finds wrong with a sentence, or None."""
    told = " ".join([*before, sentence])
    for d in found:
        stated = [f for f in d.facts if _about(sentence, f)]
        if not stated:
            continue
        values = {f.value for f in stated}
        others = [f for f in d.facts if f.value not in values and f.value not in numbers(told)]
        if others:
            other = others[0]
            where = titles.get(other.source_id, other.source_id)
            return Finding(
                cause="sources_disagree",
                reason=f"The sources disagree: {where} gives {other.said} for {d.thing}, and the "
                "sentence leaves it out.",
                against=others,
            )
    if not main:
        return None
    nearby = " ".join([*before[-1:], sentence]).lower()
    for fact in facts:
        if not fact.occasion or not _about(sentence, fact):
            continue
        if same_occasion(fact.occasion, main, embedder):
            continue
        named = [w for w in lx.words(fact.occasion) if w not in lx.FUNCTION_WORDS]
        if any(lx.lemma(w) in nearby for w in named) or _dates(fact.occasion) & _dates(
            nearby.title()
        ):
            continue
        return Finding(
            cause="context",
            reason=f"In the source, {fact.said} is about {fact.occasion}, not {main}.",
            against=[fact],
        )
    return None
